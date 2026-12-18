"""Экспорт и транзакционный импорт строк в UTF-8 CSV и JSON."""
import base64
import csv
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile

from .database import identifier


NULL = r"\N"
BLOB = r"\B"
LEGACY_NULLABLE_TEXT = {"patronymic", "birth_date", "lesson_date", "control_date",
                        "academic_year", "lesson_type", "grade"}
FORMATS = {"CSV", "JSON"}


def affinity(declared):
    kind = declared.upper()
    if "INT" in kind:
        return "INTEGER"
    if any(token in kind for token in ("CHAR", "CLOB", "TEXT")):
        return "TEXT"
    if any(token in kind for token in ("REAL", "FLOA", "DOUB")):
        return "REAL"
    return "BLOB" if "BLOB" in kind or not kind else "NUMERIC"


def encode_csv(value):
    if value is None:
        return NULL
    if isinstance(value, bytes):
        return BLOB + base64.b64encode(value).decode("ascii")
    if isinstance(value, str) and value.startswith("\\"):
        return "\\" + value
    return value


def encode_json(value):
    if isinstance(value, bytes):
        return {"$blob": base64.b64encode(value).decode("ascii")}
    return value


def decode_value(value, name, declared, fmt):
    kind = affinity(declared)
    if fmt == "CSV":
        if value == NULL or (value == "" and (kind in {"INTEGER", "REAL", "NUMERIC"}
                                             or name in LEGACY_NULLABLE_TEXT)):
            return None
        if value.startswith(BLOB):
            return base64.b64decode(value[len(BLOB):], validate=True)
        if value.startswith("\\\\"):
            value = value[1:]
        if kind in {"INTEGER", "NUMERIC"} and re.fullmatch(r"[+-]?[0-9]+", value):
            value = int(value)
        elif kind == "REAL" or kind == "NUMERIC" and re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?", value, re.I
        ):
            value = float(value)
    if value is None:
        return None
    if isinstance(value, dict) and value.keys() == {"$blob"} and isinstance(value["$blob"], str):
        return base64.b64decode(value["$blob"], validate=True)
    if type(value) is int and not -(2**63) <= value < 2**63:
        raise ValueError("Целое число находится за пределами SQLite.")
    if type(value) is float and not math.isfinite(value):
        raise ValueError("Ожидалось конечное число.")
    allowed = {"INTEGER": (int,), "REAL": (int, float), "TEXT": (str,),
               "BLOB": (str, int, float), "NUMERIC": (str, int, float)}
    if type(value) not in allowed[kind]:
        raise ValueError(f"Столбец {name}: ожидается тип {kind}.")
    return value


def export_table(db, table, path, fmt): #экспорт
    if fmt not in FORMATS:
        raise ValueError("Выберите формат CSV или JSON.")
    path = Path(path)
    if path.resolve() == db.path or (path.exists() and path.samefile(db.path)):
        raise ValueError("Нельзя перезаписать открытую базу файлом экспорта.")
    result = db.read_table(table) #Получение данных из базы
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent,
                                suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            if fmt == "CSV": #Экспорт в CSV
                writer = csv.writer(handle)
                writer.writerow(result.columns)
                writer.writerows(map(encode_csv, row) for row in result.rows)
            else: #Экспорт в JSON
                records = [dict(zip(result.columns, map(encode_json, row))) for row in result.rows]
                json.dump(records, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(result.rows)


def json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Повторяется поле JSON: {key}.")
        result[key] = value
    return result


def import_table(db, table, path, fmt):
    if fmt not in FORMATS:
        raise ValueError("Выберите формат CSV или JSON.")
    schema = db.schema(table)
    types = {row[1]: row[2] for row in schema}
    primary = {row[1] for row in schema if row[5]}
    required = primary | {row[1] for row in schema if row[3] and row[4] is None}

    def check_fields(fields):
        missing = required.difference(fields)
        extra = set(fields).difference(types)
        if missing:
            raise ValueError(f"Отсутствуют обязательные столбцы: {', '.join(sorted(missing))}.")
        if extra:
            raise ValueError(f"Неизвестные столбцы: {', '.join(sorted(extra))}.")

    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        if fmt == "CSV":
            reader = csv.DictReader(stream, strict=True)
            fields = reader.fieldnames or []
            if not fields or len(fields) != len(set(fields)):
                raise ValueError("CSV должен содержать заголовки без повторов.")
            check_fields(fields)
            records = reader
        else:
            records = json.load(stream, object_pairs_hook=json_object)
            if not isinstance(records, list):
                raise ValueError("JSON должен содержать массив объектов.")
        count = 0
        with db.transaction():
            for index, record in enumerate(records, start=1):
                try:
                    if not isinstance(record, dict) or None in record or (fmt == "CSV" and None in record.values()):
                        raise ValueError("Структура записи не соответствует формату.")
                    check_fields(record)
                    fields = ", ".join(map(identifier, record))
                    markers = ", ".join("?" for _ in record)
                    values = tuple(decode_value(value, name, types[name], fmt)
                                   for name, value in record.items())
                    if any(value is None for name, value in zip(record, values) if name in required):
                        raise ValueError("Обязательный столбец содержит NULL.")
                    db.result(f"INSERT INTO main.{identifier(table)} ({fields}) VALUES ({markers})", values)
                except (ValueError, sqlite3.Error) as error:
                    raise ValueError(f"Запись {index}: {error}") from error
                count += 1
        return count
