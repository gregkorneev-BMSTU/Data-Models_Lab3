"""Главное окно, навигация, сводка базы и журнал операций."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox

from .database import Database, identifier, working_copy
from .domain import TABLES
from .queries import load_presets
from .tables_view import TablesView
from .tools_view import SqlView, TransferView
from .widgets import (BLUE, BLUE_LIGHT, DARK, GREEN, MUTED, RED, SIDEBAR, SIDEBAR_SELECTED, WHITE,
                      Grid, button, caption, combo, frame, setup_style)

NAV = (
    ("ОБЗОР", "home", "⌂   Главная"),
    ("ДАННЫЕ", "tables", "▤   Таблицы"),
    ("ИНСТРУМЕНТЫ", "sql", "›_   SQL-запросы"),
    ("", "import", "⇄   Импорт и экспорт"),
    ("СЛУЖЕБНОЕ", "log", "◷   Журнал операций"),
)


@dataclass
class Entry:
    time: str
    operation: str
    table: str
    status: str
    message: str


class Application:
    def __init__(self, root, workspace):
        self.root = root
        self.workspace = workspace
        self.seed = workspace / "database" / "LR1_part2.sqlite"
        self.runtime = workspace / ".runtime" / "LR1_part2.sqlite"
        self.db = None
        self.sql_text = ""
        self.entries = []
        self.view = None
        self.page = "home"
        self.table = "student"
        self.connection_error = ""
        self.presets = load_presets(workspace / "queries" / "LR2_part1_queries.sql")
        self.subtitle = tk.StringVar()
        root.title("Клиент учебной БД — Кафедра ИУ5")
        width = min(1420, max(940, root.winfo_screenwidth() - 70))
        height = min(795, max(640, root.winfo_screenheight() - 100))
        root.geometry(f"{width}x{height}+35+48")
        root.minsize(910, 630)
        setup_style(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.createcommand("::tk::mac::Quit", self.close)
        self.make_menu()
        self.make_shell()

    def start(self, path=None):
        try:
            if path is None:
                path = working_copy(self.seed, self.runtime)
            self.connect(path)
        except (OSError, sqlite3.Error, ValueError) as error:
            self.report_connection_error(error)

    def connect(self, path):
        if self.seed.exists() and path.is_file() and path.samefile(self.seed):
            raise ValueError("Исходная база предназначена для копирования. Выберите рабочий файл.")
        next_db = Database(path)
        try:
            check = next_db.result("PRAGMA quick_check").rows
            if check != [("ok",)]:
                raise sqlite3.DatabaseError(f"Файл SQLite не прошёл quick_check: {check[0][0]}")
        except (sqlite3.Error, ValueError):
            next_db.close()
            raise
        if self.db:
            self.db.close()
        self.db = next_db
        self.connection_error = ""
        self.record("Подключение", "—", "Открыта база SQLite. Контроль внешних ключей включён.")
        self.show("home")

    def report_connection_error(self, error):
        self.connection_error = str(error)
        self.record("Подключение", "—", self.connection_error, error=True)
        self.show("home")

    def choose_db(self):
        path = filedialog.askopenfilename(parent=self.root,
                                          filetypes=[("База SQLite", "*.sqlite *.sqlite3 *.db"), ("Все файлы", "*")])
        if path:
            try:
                self.connect(Path(path))
            except (OSError, sqlite3.Error, ValueError) as error:
                self.report_connection_error(error)

    def disconnect(self):
        if self.db:
            self.db.close()
            self.db = None
            self.record("Подключение", "—", "Соединение закрыто.")
        self.connection_error = ""
        self.show("home")

    def close(self):
        if self.db:
            self.db.close()
            self.db = None
        self.root.destroy()

    def check_database(self):
        if not self.db:
            self.show("home")
            return
        try:
            integrity = self.db.result("PRAGMA integrity_check").rows
            self.db.check_foreign_keys()
            if integrity != [("ok",)]:
                raise sqlite3.DatabaseError(str(integrity))
        except sqlite3.Error as error:
            self.record("Проверка базы", "—", str(error), error=True)
            messagebox.showerror("Проверка базы", str(error), parent=self.root)
        else:
            text = "integrity_check: ok\nforeign_key_check: нарушений нет\nforeign_keys: ON"
            self.record("Проверка базы", "—", "integrity_check: ok. Нарушений внешних ключей нет.")
            messagebox.showinfo("Проверка базы", text, parent=self.root)

    def make_menu(self):
        self.menu = tk.Menu(self.root)
        self.root.configure(menu=self.menu)

        def submenu(name, items):
            menu = tk.Menu(self.menu, tearoff=False)
            for title, action in items:
                menu.add_command(label=title, command=action)
            self.menu.add_cascade(label=name, menu=menu)
            return menu

        self.db_menu = submenu("База данных", (
            ("Открыть файл SQLite…", self.choose_db), ("Открыть рабочую копию", self.start),
            ("Закрыть соединение", self.disconnect), ("Проверить целостность", self.check_database),
            ("Выход", self.close),
        ))
        self.data_menu = submenu("Записи", (
            ("Главная", lambda: self.show("home")),
            ("Таблицы", lambda: self.show("tables")),
            ("Добавить запись", lambda: self.table_action("add")),
            ("Изменить выбранную", lambda: self.table_action("edit")),
            ("Удалить выбранную", lambda: self.table_action("delete")),
        ))
        submenu("Инструменты", (
            ("SQL-запросы", lambda: self.show("sql")),
            ("Импорт", lambda: self.show("import")),
            ("Экспорт", lambda: self.show("export")),
            ("Журнал операций", lambda: self.show("log")),
        ))
        aqua = self.root.tk.call("tk", "windowingsystem") == "aqua"
        key = "Command" if aqua else "Control"
        self.root.bind(f"<{key}-o>", lambda _event: self.choose_db())

    def table_action(self, name):
        if isinstance(self.view, TablesView):
            getattr(self.view, name)()

    def make_shell(self):
        sidebar = frame(self.root, SIDEBAR)
        sidebar.configure(width=226)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        brand = frame(sidebar, SIDEBAR)
        brand.pack(fill="x", padx=14, pady=(19, 23))
        caption(brand, "▤", bg=BLUE, fg=WHITE, padx=10, pady=5, font_name="SectionTitle").pack(side="left")
        texts = frame(brand, SIDEBAR)
        texts.pack(side="left", padx=9, fill="x")
        caption(texts, "Кафедра ИУ5", font_name="LabelBold").pack(anchor="w")
        caption(texts, "Учёт учебного процесса", fg=MUTED, font_name="Note").pack(anchor="w")

        self.nav = {}
        for category, page, title in NAV:
            if category:
                caption(sidebar, category, fg=MUTED, font_name="Note").pack(anchor="w", padx=17, pady=(12, 4))
            action = button(sidebar, title, lambda name=page: self.show(name), "Nav.TButton")
            action.pack(fill="x", padx=11, pady=(0, 3))
            self.nav[page] = action

        self.connection = frame(sidebar, SIDEBAR_SELECTED)
        self.connection.pack(side="bottom", fill="x", padx=12, pady=13)
        self.connection_dot = caption(self.connection, "●", fg=MUTED)
        self.connection_dot.pack(side="left", padx=(9, 2))
        info = frame(self.connection, SIDEBAR_SELECTED)
        info.pack(side="left", fill="x", expand=True, padx=4, pady=8)
        self.connection_name = caption(info, fg=DARK, font_name="LabelBold")
        self.connection_name.pack(fill="x")
        self.connection_info = caption(info, fg=MUTED, font_name="Note")
        self.connection_info.pack(fill="x")

        self.shell = frame(self.root)
        self.shell.pack(side="left", fill="both", expand=True)
        self.header_host = frame(self.shell, WHITE)
        self.header_host.pack(fill="x")
        self.content_host = frame(self.shell)
        self.content_host.pack(fill="both", expand=True)

    def title(self, heading, subtitle):
        row = frame(self.content)
        row.pack(fill="x")
        stack = frame(row)
        stack.pack(side="left", fill="x", expand=True)
        caption(stack, heading, font_name="PageTitle").pack(fill="x")
        self.subtitle.set(subtitle)
        caption(stack, textvariable=self.subtitle, fg=MUTED).pack(fill="x", pady=(3, 0))
        return row

    def tables(self):
        present = self.db.table_names()
        return [table for table in TABLES if table in present] + [table for table in present if table not in TABLES]

    def show(self, page, table=None):
        if page in {"tables", "sql", "import", "export"} and not self.db:
            page = "home"
        if page in {"tables", "import", "export"}:
            present = self.tables()
            if not present:
                page = "sql" if page == "tables" else "home"
            elif page == "tables":
                self.table = table if table in present else self.table if self.table in present else present[0]
            elif table not in present:
                table = None
        if isinstance(self.view, SqlView):
            self.sql_text = self.view.input.get("1.0", "end-1c")
        self.view = None
        self.page = page
        for parent in (self.header_host, self.content_host):
            for child in parent.winfo_children():
                child.destroy()
        titles = {"home": "Главная", "tables": f"Таблицы  /  {self.table}", "sql": "SQL-запросы",
                  "import": "Импорт и экспорт", "export": "Импорт и экспорт", "log": "Журнал операций"}
        self.bar = frame(self.header_host, WHITE)
        self.bar.pack(fill="x", padx=24)
        caption(self.bar, titles[page], fg="#475569").pack(side="left", pady=15)
        caption(self.bar, "Учебная БД  ·  ИУ5", fg=MUTED, font_name="Note").pack(side="right")
        self.content = frame(self.content_host)
        self.content.pack(fill="both", expand=True, padx=24, pady=19)
        for key, widget in self.nav.items():
            active = key == page or key == "import" and page == "export"
            style = ("Dark.TButton" if key in {"sql", "import", "log"} else "Selected.Nav.TButton") if active else "Nav.TButton"
            widget.configure(style=style)
        name = self.db.path.name if self.db else "База не открыта"
        if len(name) > 22:
            name = name[:20] + "…"
        self.connection_name.configure(text=name)
        self.connection_info.configure(text="SQLite · foreign_keys ON" if self.db else "Подключение отсутствует")
        self.connection_dot.configure(fg=GREEN if self.db else MUTED)
        editable = self.db is not None and page == "tables" and self.table in TABLES
        for index in (2, 3, 4):
            self.data_menu.entryconfigure(index, state="normal" if editable else "disabled")
        self.db_menu.entryconfigure(2, state="normal" if self.db else "disabled")
        if page == "home":
            self.home()
        elif page == "log":
            self.log()
        elif page == "tables":
            self.view = TablesView(self, self.table)
        elif page == "sql":
            self.view = SqlView(self)
        else:
            self.view = TransferView(self, page, table)

    def record(self, operation, table, message, *, error=False):
        time = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        self.entries.insert(0, Entry(time, operation, table, "Ошибка" if error else "Успех", message))

    def home(self):
        title = self.title("Главная", "Учёт учебного процесса кафедры ИУ5"
                           + (f"  ·  База данных {self.db.path.name}" if self.db else ""))
        if self.connection_error:
            alert = frame(self.content, "#fef2f2", True)
            alert.pack(fill="x", pady=(15, 0))
            caption(alert, self.connection_error, fg=RED, wraplength=670).pack(fill="x", padx=14, pady=10)
        if not self.db:
            button(title, "Открыть SQLite…", self.choose_db, "Primary.TButton").pack(side="right")
            button(title, "Открыть рабочую копию", self.start).pack(side="right", padx=8)
            caption(self.content, "Откройте рабочую копию или укажите файл SQLite.", fg=MUTED).pack(
                fill="x", pady=16)
            return
        tables = self.tables()
        counts = {table: self.db.result(f"SELECT COUNT(*) FROM main.{identifier(table)}").rows[0][0]
                  for table in tables}
        fk_count = sum(len(self.db.foreign_keys(table)) for table in tables)
        status = self.db.result("PRAGMA quick_check").rows[0][0]
        try:
            if self.db.result("PRAGMA foreign_key_check").rows:
                status = "Ошибка FK"
        except sqlite3.Error:
            status = "Ошибка FK"
        metrics = frame(self.content)
        metrics.pack(fill="x", pady=(21, 17))
        stats = ((len(tables), "таблиц в базе данных", "▤"),
                 (sum(counts.values()), "записей во всех таблицах", "▦"),
                 (fk_count, "внешних ключей", "↔"), (status, "проверка целостности", "✓"))
        for index, (value, label, icon) in enumerate(stats):
            metrics.columnconfigure(index, weight=1, uniform="metric")
            item = frame(metrics, WHITE, True)
            item.grid(row=0, column=index, sticky="nsew", padx=(0, 12 if index < 3 else 0))
            color = RED if index == 3 and status != "ok" else GREEN if index == 3 else BLUE
            caption(item, icon, bg="#ecfdf3" if index == 3 else BLUE_LIGHT, fg=color,
                    font_name="SectionTitle", padx=9, pady=5).pack(side="left", padx=12, pady=12)
            text = frame(item, WHITE)
            text.pack(side="left", fill="x", pady=12)
            caption(text, str(value), font_name="SectionTitle").pack(fill="x")
            caption(text, label, fg=MUTED, font_name="Note").pack(fill="x")

        body = frame(self.content)
        body.pack(fill="x")
        body.columnconfigure(0, weight=7, uniform="home")
        body.columnconfigure(1, weight=3, uniform="home")
        table_box = frame(body, WHITE, True)
        table_box.grid(row=0, column=0, sticky="new", padx=(0, 15))
        cards = frame(table_box, WHITE)
        cards.pack(fill="x", padx=17, pady=16)
        caption(cards, "Таблицы базы данных", font_name="SectionTitle").grid(row=0, column=0, columnspan=4, sticky="ew")
        caption(cards, "Выберите таблицу, чтобы просмотреть или изменить записи", fg=MUTED, font_name="Note").grid(
            row=1, column=0, columnspan=4, sticky="ew", pady=(2, 10))
        self.table_buttons = {}
        for column in range(4):
            cards.columnconfigure(column, weight=1, uniform="card")
        for index, table in enumerate(tables[:8]):
            block = frame(cards, WHITE, True)
            block.grid(row=2 + index // 4, column=index % 4, sticky="nsew", padx=3, pady=4)
            top = frame(block, WHITE)
            top.pack(fill="x", padx=8, pady=(8, 3))
            caption(top, "▤", fg=BLUE, bg=BLUE_LIGHT, padx=3).pack(side="left")
            caption(top, f"{counts[table]} зап.", fg=MUTED, bg="#f1f5f9", padx=3,
                    font_name="Note").pack(side="right")
            action = button(block, table, lambda name=table: self.show("tables", name), width=14)
            action.pack(fill="x", padx=5)
            self.table_buttons[table] = action
            description = TABLES[table].title if table in TABLES else table
            caption(block, description, fg=MUTED, font_name="Note", wraplength=120).pack(fill="x", padx=8, pady=(3, 8))

        box = frame(body)
        box.grid(row=0, column=1, sticky="new")
        fast = frame(box, WHITE, True)
        fast.pack(fill="x")
        caption(fast, "Быстрые действия", font_name="SectionTitle").pack(fill="x", padx=14, pady=(12, 8))
        self.quick_buttons = {}
        for page, title in (("sql", "Новый SQL-запрос"), ("import", "Импорт данных"), ("export", "Экспорт данных")):
            action = button(fast, title, lambda name=page: self.quick(name),
                            "Primary.TButton" if page == "sql" else "TButton")
            action.pack(fill="x", padx=14, pady=(0, 8))
            self.quick_buttons[page] = action

        recent = frame(box, WHITE, True)
        recent.pack(fill="x", pady=(13, 0))
        caption(recent, "Последние операции", font_name="SectionTitle").pack(fill="x", padx=14, pady=(12, 5))
        for entry in self.entries[:3]:
            line = f"{entry.operation}  ·  {entry.table}" if entry.table != "—" else entry.operation
            caption(recent, f"{line}  /  {entry.time[11:16]}", fg=MUTED).pack(fill="x", padx=14, pady=(1, 7))

    def quick(self, page):
        if page == "sql":
            self.sql_text = ""
        self.show(page)

    def log(self):
        self.title("Журнал операций", "Операции текущего сеанса")
        filters = frame(self.content)
        filters.pack(fill="x", pady=(15, 15))
        any_operation, any_status = "Все операции", "Все статусы"
        self.log_operation = tk.StringVar(value=any_operation)
        self.log_status = tk.StringVar(value=any_status)
        for title, var, values in (
            ("Тип операции", self.log_operation, [any_operation] + sorted({entry.operation for entry in self.entries})),
            ("Статус", self.log_status, [any_status, "Успех", "Ошибка"]),
        ):
            holder = frame(filters)
            holder.pack(side="left", padx=(0, 14))
            caption(holder, title, font_name="LabelBold").pack(fill="x", pady=(0, 4))
            field = combo(holder, values, var)
            field.pack(fill="x")
        self.log_grid = Grid(self.content)
        self.log_grid.frame.pack(fill="both", expand=True)
        summary = caption(self.content, fg=MUTED, font_name="Note")
        summary.pack(fill="x", pady=(10, 0))

        def update(*_args):
            rows = [(entry.time, entry.operation, entry.table, entry.status, entry.message) for entry in self.entries
                    if self.log_operation.get() in {any_operation, entry.operation}
                    and self.log_status.get() in {any_status, entry.status}]
            self.log_grid.set(("Дата и время", "Тип операции", "Таблица", "Статус", "Сообщение"), rows,
                              widths=(172, 125, 99, 76, 550))
            summary.configure(text=f"Показано записей: {len(rows)}")

        self.log_operation.trace_add("write", update)
        self.log_status.trace_add("write", update)
        update()
