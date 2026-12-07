"""Подключение SQLite, транзакции и результаты SQL-редактора."""
from contextlib import contextmanager, closing
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


def connect_file(path, mode):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Файл базы не найден: {path.name}")
    with path.open("rb") as source:
        if source.read(16) != b"SQLite format 3\x00":
            raise ValueError(f"{path.name} — не файл базы данных SQLite.")
    db = sqlite3.connect(path.as_uri() + f"?mode={mode}", uri=True, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("SELECT COUNT(*) FROM main.sqlite_master").fetchone()
        if db.execute("PRAGMA foreign_keys").fetchone() != (1,):
            raise sqlite3.DatabaseError("Не удалось включить внешние ключи.")
    except (sqlite3.Error, ValueError):
        db.close()
        raise
    return db


def working_copy(seed, target):
    """Публикует полностью созданную копию, даже если приложение запустили дважды."""
    target = Path(target)
    if target.exists():
        return target
    with closing(connect_file(seed, "ro")) as source:
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, suffix=".sqlite", delete=False) as handle:
            temp = Path(handle.name)
        try:
            with closing(sqlite3.connect(temp)) as destination:
                source.backup(destination)
            try:
                os.link(temp, target)
            except FileExistsError:
                pass
        finally:
            temp.unlink(missing_ok=True)
    return target


@dataclass
class Result:
    columns: tuple
    rows: list
    affected: int


LEADING = re.compile(r"\A(?:\s+|;|--[^\n]*(?:\n|$)|/\*[\s\S]*?(?:\*/|$))*")
STANDALONE_PRAGMAS = {"journal_mode", "wal_checkpoint", "synchronous", "locking_mode", "optimize",
                      "auto_vacuum", "page_size", "incremental_vacuum"}
READ_PRAGMA = re.compile(
    r"PRAGMA\s+(?:(?:main|temp)\s*\.\s*)?"
    r"(?:foreign_keys|foreign_key_check|integrity_check|quick_check|table_info|table_xinfo|"
    r"foreign_key_list|index_list|index_info|database_list|user_version|journal_mode)"
    r"(?:\s*\(\s*(?:'[^']*'|\"[^\"]*\"|\w+)\s*\))?\s*;?\s*$", re.I
)


def sql_body(statement):
    return LEADING.sub("", statement, count=1)


def split_sql(script):
    """SQLite распознаёт конец оператора, включая кавычки и тело CREATE TRIGGER."""
    start = 0
    statements = []
    for end, char in enumerate(script):
        if char == ";" and sqlite3.complete_statement(script[start:end + 1]):
            statement = sql_body(script[start:end + 1])
            if statement:
                statements.append(statement)
            start = end + 1
    tail = sql_body(script[start:])
    if tail:
        statements.append(tail)
    return statements


def command(statement):
    return re.match(r"[A-Za-z]*", sql_body(statement)).group().upper()


def needs_confirmation(statements):
    for statement in statements:
        kind = command(statement)
        if kind in {"SELECT", "EXPLAIN", "VALUES"}:
            continue
        if kind == "PRAGMA" and READ_PRAGMA.fullmatch(statement) and not re.search(
            r"\b(?:foreign_keys|user_version|journal_mode)\s*\(", statement, re.I
        ):
            continue
        return True
    return False


def transaction_command(statement):
    kind = command(statement)
    after = sql_body(statement[len(kind):]).lstrip()
    if kind == "ROLLBACK" and re.match(r"(?i)(?:TRANSACTION\s+)?TO\b", after):
        return "ROLLBACK TO"
    return kind


def authorize(action, first, second, _schema, _trigger):
    if action in {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH}:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA and second is not None and first.lower() in {
        "foreign_keys", "ignore_check_constraints", "writable_schema", "defer_foreign_keys"
    }:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


class Database:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.connection = connect_file(self.path, "rw")
        self.connection.set_authorizer(authorize)

    def close(self):
        self.connection.close()

    def table_names(self):
        return [row[0] for row in self.connection.execute(
            "SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*' ORDER BY name"
        )]

    def schema(self, table):
        if table not in self.table_names():
            raise ValueError(f"Таблица {table} отсутствует в базе.")
        return self.connection.execute(f"PRAGMA main.table_info({identifier(table)})").fetchall()

    def foreign_keys(self, table):
        return self.connection.execute(f"PRAGMA main.foreign_key_list({identifier(table)})").fetchall()

    def check_foreign_keys(self):
        violations = self.connection.execute("PRAGMA main.foreign_key_check").fetchall()
        if violations:
            table, rowid, parent, _ = violations[0]
            raise sqlite3.IntegrityError(
                f"Нарушена ссылочная целостность: {table}, rowid {rowid}, ссылка на {parent}."
            )

    def read_table(self, table):
        schema = self.schema(table)
        keys = [identifier(item[1]) for item in sorted(schema, key=lambda row: row[5]) if item[5]]
        order = f" ORDER BY {', '.join(keys)}" if keys else ""
        return self.result(f"SELECT * FROM main.{identifier(table)}{order}")

    def result(self, query, values=()):
        with closing(self.connection.execute(query, values)) as cursor:
            columns = tuple(column[0] for column in (cursor.description or ()))
            rows = cursor.fetchall() if columns else []
            return Result(columns, rows, max(cursor.rowcount, 0))

    @contextmanager
    def transaction(self, check=True):
        self.connection.execute("BEGIN")
        try:
            yield
            if check:
                self.check_foreign_keys()
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise

    def execute_sql(self, statements, *, allow_changes=False):
        if not statements:
            raise ValueError("Введите SQL-запрос.")
        changes = needs_confirmation(statements)
        if changes and not allow_changes:
            raise ValueError("Подтвердите выполнение SQL с возможными изменениями.")

        kinds = [transaction_command(statement) for statement in statements]
        boundaries = {"BEGIN", "COMMIT", "END", "ROLLBACK"}
        explicit = any(kind in boundaries for kind in kinds)
        if explicit and (
            kinds[0] != "BEGIN" or kinds[-1] not in {"COMMIT", "END", "ROLLBACK"}
            or any(kind in boundaries for kind in kinds[1:-1])
        ):
            raise ValueError("Поместите BEGIN и COMMIT или ROLLBACK в один запуск редактора.")

        standalone = any(
            kind == "VACUUM" or (kind == "PRAGMA" and any(
                re.search(rf"\b{name}\b", statement, re.I) for name in STANDALONE_PRAGMAS
            ))
            for kind, statement in zip(kinds, statements)
        )
        if standalone and len(statements) != 1:
            raise ValueError("Запускайте команды обслуживания SQLite отдельно.")
        # VACUUM использует внутренний ATTACH. VACUUM INTO потребовал бы отдельного
        # контроля пути и здесь заменяется копированием рабочего файла при закрытом приложении.
        vacuum = kinds == ["VACUUM"]
        if vacuum and not re.fullmatch(r"VACUUM(?:\s+main)?\s*;?", statements[0], re.I):
            raise ValueError("Поддерживается VACUUM для открытой базы.")
        if vacuum:
            self.connection.set_authorizer(lambda *_: sqlite3.SQLITE_OK)
        try:
            if standalone:
                return [self.result(statements[0])]
            if explicit:
                results = [self.result(statement) for statement in statements[:-1]]
                if kinds[-1] in {"COMMIT", "END"}:
                    self.check_foreign_keys()
                results.append(self.result(statements[-1]))
                return results
            with self.transaction(check=changes):
                return [self.result(statement) for statement in statements]
        except BaseException:
            self.connection.rollback()
            raise
        finally:
            if vacuum:
                self.connection.set_authorizer(authorize)
