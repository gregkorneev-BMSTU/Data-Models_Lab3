"""SQL-редактор и экран обмена файлами."""
import csv
from pathlib import Path
import re
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .database import needs_confirmation, split_sql
from .transfer import export_table, import_table
from .widgets import (BLUE, DARK, ERROR_BG, GREEN, MONO, MUTED, PANEL, RED, WHITE,
                      Grid, button, caption, combo, frame)

SQL_TOKENS = re.compile(
    r"(?P<comment>--[^\n]*|/\*[\s\S]*?\*/)|(?P<string>'(?:''|[^'])*')|"
    r"(?P<keyword>\b(?:SELECT|FROM|WHERE|INSERT|INTO|VALUES|UPDATE|SET|DELETE|RETURNING|AND|OR|"
    r"ORDER|BY|ASC|DESC|GROUP|HAVING|BEGIN|COMMIT|ROLLBACK|PRAGMA|CREATE|TABLE|AS|IN|IS|"
    r"NULL|BETWEEN|WITH|EXISTS|JOIN|ON|DISTINCT|LIMIT|OFFSET|CASE|WHEN|THEN|ELSE|END)\b)",
    re.I,
)


class SqlView:
    def __init__(self, app):
        self.app = app
        header = app.title("SQL-запросы", "Выполнение запросов к базе данных SQLite")
        self.run_button = button(header, "Выполнить", self.run, "Primary.TButton")
        self.run_button.pack(side="right")
        self.clear_button = button(header, "Очистить", self.clear)
        self.clear_button.pack(side="right", padx=8)

        preset = frame(app.content)
        preset.pack(fill="x", pady=(12, 12))
        caption(preset, "Запрос ЛР 2.1", font_name="LabelBold").pack(side="left", padx=(0, 10))
        self.selected = tk.StringVar()
        self.presets = combo(preset, tuple(p.title for p in app.presets), self.selected)
        self.presets.pack(side="left", fill="x", expand=True)
        self.presets.bind("<<ComboboxSelected>>", self.use_preset)

        caption(app.content, "SQL-запрос", font_name="LabelBold").pack(fill="x", pady=(0, 4))
        editor = frame(app.content, PANEL, True)
        editor.pack(fill="x")
        self.lines = tk.Text(editor, height=8, width=5, state="disabled", bg="#e8eef6", fg=MUTED,
                             font=MONO, borderwidth=0, highlightthickness=0, padx=10, pady=11,
                             takefocus=False, wrap="none")
        self.lines.pack(side="left", fill="y")
        self.input = tk.Text(editor, height=8, bg=PANEL, fg=DARK, insertbackground=DARK, font=MONO,
                             undo=True, borderwidth=0, highlightthickness=0, padx=11, pady=11, wrap="none")
        scroll = ttk.Scrollbar(editor, command=self.input.yview)
        scroll.pack(side="right", fill="y")
        self.input.pack(side="left", fill="both", expand=True)
        self.input.configure(yscrollcommand=lambda first, last: (self.lines.yview_moveto(first), scroll.set(first, last)))
        self.input.tag_configure("comment", foreground=MUTED)
        self.input.tag_configure("string", foreground="#08783f")
        self.input.tag_configure("keyword", foreground=BLUE)
        self.input.bind("<<Modified>>", self.highlight)
        self.input.bind("<Control-Return>", self.run_shortcut)
        if app.root.tk.call("tk", "windowingsystem") == "aqua":
            self.input.bind("<Command-Return>", self.run_shortcut)

        section = frame(app.content)
        section.pack(fill="x", pady=(17, 7))
        caption(section, "Результаты", font_name="SectionTitle").pack(side="left")
        self.result_label = caption(section, "Нет результатов", fg=MUTED)
        self.result_label.pack(side="right")
        self.results = ttk.Combobox(section, state="readonly", width=25)
        self.results.bind("<<ComboboxSelected>>", lambda _event: self.show_result(self.results.current()))
        self.grid = Grid(app.content)
        self.grid.frame.pack(fill="both", expand=True)
        self.messages = frame(app.content, WHITE, True)
        self.messages.pack(side="bottom", fill="x", pady=(12, 0), before=self.grid.frame)
        self.message_heading = caption(self.messages, "Сообщения SQLite", font_name="LabelBold")
        self.message_heading.pack(fill="x", padx=12, pady=(7, 1))
        self.message = caption(self.messages, "Введите SQL-запрос и нажмите «Выполнить».",
                               fg=MUTED, wraplength=800)
        self.message.pack(fill="x", padx=12, pady=(0, 8))
        self.outputs = []
        self.input.insert("1.0", app.sql_text)
        self.highlight()

    def run_shortcut(self, _event):
        self.run()
        return "break"

    def highlight(self, _event=None):
        self.input.edit_modified(False)
        source = self.input.get("1.0", "end-1c")
        for tag in ("comment", "string", "keyword"):
            self.input.tag_remove(tag, "1.0", "end")
        for match in SQL_TOKENS.finditer(source):
            self.input.tag_add(match.lastgroup, f"1.0+{match.start()} chars", f"1.0+{match.end()} chars")
        self.lines.configure(state="normal")
        self.lines.delete("1.0", "end")
        self.lines.insert("1.0", "\n".join(f"{line:>3}" for line in range(1, source.count("\n") + 2)))
        self.lines.yview_moveto(self.input.yview()[0])
        self.lines.configure(state="disabled")
        self.app.sql_text = source

    def use_preset(self, _event=None):
        if self.presets.current() >= 0:
            preset = self.app.presets[self.presets.current()]
            self.input.delete("1.0", "end")
            self.input.insert("1.0", preset.sql)
            self.highlight()

    def show_message(self, message, error=False):
        color = ERROR_BG if error else WHITE
        self.messages.configure(bg=color)
        self.message_heading.configure(bg=color, fg=RED if error else DARK)
        self.message.configure(text=message, bg=color, fg=RED if error else MUTED)

    def clear_results(self):
        self.outputs = []
        self.grid.set((), [])
        self.results.pack_forget()
        self.result_label.configure(text="Нет результатов")

    def clear(self):
        self.input.delete("1.0", "end")
        self.selected.set("")
        self.highlight()
        self.clear_results()
        self.show_message("Введите SQL-запрос и нажмите «Выполнить».")

    def show_result(self, index):
        if not 0 <= index < len(self.outputs):
            return
        result = self.outputs[index]
        self.grid.set(result.columns, result.rows)
        summary = f"Строк в результате: {len(result.rows)}" if result.columns else f"Изменено строк: {result.affected}"
        self.result_label.configure(text=summary)

    def run(self):
        self.highlight()
        statements = split_sql(self.app.sql_text)
        changes = needs_confirmation(statements)
        if changes and not messagebox.askyesno(
            "Подтвердите выполнение", "SQL может изменить или удалить данные и объекты базы. Выполнить?",
            parent=self.app.root, default="no"
        ):
            self.show_message("Выполнение отменено.")
            return
        try:
            self.outputs = self.app.db.execute_sql(statements, allow_changes=changes)
        except (sqlite3.Error, ValueError, OverflowError) as error:
            self.clear_results()
            self.result_label.configure(text="Ошибка выполнения")
            self.show_message(str(error), error=True)
            self.app.record("SQL-запрос", "—", str(error), error=True)
            return
        options = [f"Оператор {i + 1}" for i in range(len(self.outputs))]
        if len(options) > 1:
            self.results.configure(values=options)
            self.results.pack(side="right", padx=(0, 12))
        else:
            self.results.pack_forget()
        index = max((i for i, result in enumerate(self.outputs) if result.columns), default=len(options) - 1)
        if options:
            self.results.configure(values=options)
            self.results.current(index)
        self.show_result(index)
        summary = f"Выполнено операторов: {len(self.outputs)}. {self.result_label.cget('text')}."
        self.show_message(summary)
        self.app.record("SQL-запрос", "—", summary)


class TransferView:
    def __init__(self, app, page, table=None):
        self.app = app
        self.export = page == "export"
        self.operation = "Экспорт" if self.export else "Импорт"
        tables = app.tables()
        self.table = tk.StringVar(value=table or ("teacher" if "teacher" in tables else tables[0]))
        self.fmt = tk.StringVar(value="CSV")
        self.path = tk.StringVar()
        self.name = tk.StringVar(value=self.table.get() + ".csv")
        self.progress = tk.IntVar(value=0)
        app.title(f"{self.operation} данных", "Сохранение данных выбранной таблицы" if self.export
                  else "Загрузка записей в выбранную таблицу")
        tabs = frame(app.content, "#e8eef6")
        tabs.pack(anchor="w", pady=(13, 16))
        button(tabs, "Импорт", lambda: app.show("import", self.table.get()),
               "Primary.TButton" if not self.export else "TButton", width=10).pack(side="left")
        button(tabs, "Экспорт", lambda: app.show("export", self.table.get()),
               "Primary.TButton" if self.export else "TButton", width=10).pack(side="left")

        layout = frame(app.content)
        layout.pack(fill="x")
        layout.columnconfigure(0, weight=2, uniform="transfer")
        layout.columnconfigure(1, weight=1, uniform="transfer")
        form_box = frame(layout, WHITE, True)
        form_box.grid(row=0, column=0, padx=(0, 16), sticky="nsew")
        form = frame(form_box, WHITE)
        form.pack(fill="both", expand=True, padx=20, pady=18)
        status_box = frame(layout, WHITE, True)
        status_box.grid(row=0, column=1, sticky="new")
        status = frame(status_box, WHITE)
        status.pack(fill="both", expand=True, padx=20, pady=18)

        caption(form, "Параметры", font_name="SectionTitle").pack(fill="x", pady=(0, 14))
        caption(form, "Таблица", font_name="LabelBold").pack(fill="x", pady=(0, 4))
        table_list = combo(form, tables, self.table)
        table_list.pack(fill="x")
        table_list.bind("<<ComboboxSelected>>", lambda _event: self.update_format())
        caption(form, "Формат файла", font_name="LabelBold").pack(fill="x", pady=(15, 5))
        formats = frame(form, WHITE)
        formats.pack(fill="x")
        self.format_buttons = {fmt: button(formats, fmt, lambda val=fmt: self.set_format(val), width=7)
                               for fmt in ("CSV", "JSON")}
        for widget in self.format_buttons.values():
            widget.pack(side="left", padx=(0, 6))

        caption(form, "Место сохранения" if self.export else "Файл для загрузки",
                font_name="LabelBold").pack(fill="x", pady=(15, 5))
        selection = frame(form, WHITE)
        selection.pack(fill="x")
        self.path_field = ttk.Entry(selection, textvariable=self.path)
        self.path_field.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.browse_button = button(selection, "Выбрать папку…" if self.export else "Выбрать файл…", self.browse)
        self.browse_button.pack(side="right")
        if self.export:
            caption(form, "Имя выходного файла", font_name="LabelBold").pack(fill="x", pady=(10, 5))
            ttk.Entry(form, textvariable=self.name).pack(fill="x")
        self.start_button = button(form, "Начать экспорт" if self.export else "Начать импорт",
                                   self.run, "Primary.TButton")
        self.start_button.pack(anchor="w", pady=(15, 0))

        caption(status, "Статус операции", font_name="SectionTitle").pack(fill="x", pady=(0, 13))
        initial = "Настройка экспорта" if self.export else "Ожидание выбора файла"
        self.state = caption(status, initial, font_name="LabelBold")
        self.state.pack(fill="x", pady=(0, 7))
        self.bar = ttk.Progressbar(status, variable=self.progress, maximum=100, style="Transfer.Horizontal.TProgressbar")
        self.bar.pack(fill="x")
        self.percent = caption(status, "Прогресс: 0 %", fg=MUTED, font_name="Note")
        self.percent.pack(fill="x", pady=(6, 12))
        action = "Экспортировано записей" if self.export else "Импортировано записей"
        self.counter = caption(status, action + ": —", font_name="LabelBold")
        self.counter.pack(fill="x")
        caption(status, "Сообщение", fg=MUTED, font_name="Note").pack(fill="x", pady=(10, 3))
        self.message = caption(status, "Выберите папку сохранения." if self.export else "Выберите файл для загрузки.",
                               wraplength=270)
        self.message.pack(fill="x")
        self.update_format()

    def set_format(self, fmt):
        if self.fmt.get() != fmt and not self.export:
            self.path.set("")
        self.fmt.set(fmt)
        self.update_format()

    def update_format(self):
        active = self.fmt.get()
        for fmt, widget in self.format_buttons.items():
            selected = active == fmt
            widget.configure(style="Primary.TButton" if selected else "TButton",
                             text=("●  " if selected else "○  ") + fmt)
        self.name.set(f"{self.table.get()}.{active.lower()}")

    def browse(self):
        if self.export:
            path = filedialog.askdirectory(parent=self.app.root, mustexist=True)
        else:
            fmt = self.fmt.get()
            path = filedialog.askopenfilename(parent=self.app.root, filetypes=[(fmt, "*." + fmt.lower()), ("Все файлы", "*")])
        if path:
            self.path.set(path)

    def run(self):
        table, fmt = self.table.get(), self.fmt.get()
        path = self.path.get().strip()
        self.progress.set(0)
        self.state.configure(text="Выполняется…", fg=DARK)
        self.bar.configure(style="Transfer.Horizontal.TProgressbar")
        self.percent.configure(text="Прогресс: 0 %")
        self.app.root.update_idletasks()
        try:
            if not path:
                raise ValueError("Выберите папку сохранения." if self.export else "Выберите файл для загрузки.")
            if self.export:
                name = self.name.get().strip()
                if not name or Path(name).name != name or Path(name).suffix.lower() != "." + fmt.lower():
                    raise ValueError(f"Введите имя файла с расширением .{fmt.lower()}.")
                target = Path(path).expanduser() / name
                if target.exists() and not messagebox.askyesno("Заменить файл?", f"Файл {name} существует. Заменить?",
                                                               parent=self.app.root, default="no"):
                    self.finish(0, "Экспорт отменён.", cancelled=True)
                    return
                count = export_table(self.app.db, table, target, fmt)
                detail = f"Сохранён файл {target.name}."
            else:
                count = import_table(self.app.db, table, Path(path).expanduser(), fmt)
                detail = f"Записи добавлены в таблицу {table}."
        except (OSError, sqlite3.Error, ValueError, csv.Error, OverflowError) as error:
            self.finish(0, str(error), error=True)
            self.app.record(f"{self.operation} {fmt}", table, str(error), error=True)
            return
        self.finish(count, detail)
        self.app.record(f"{self.operation} {fmt}", table, f"{detail} Записей: {count}.")

    def finish(self, count, detail, *, error=False, cancelled=False):
        if error or cancelled:
            state = "Операция не выполнена" if error else "Операция отменена"
            color = RED if error else MUTED
            progress = 0
        else:
            state, color, progress = "Операция завершена", GREEN, 100
            self.bar.configure(style="Success.Horizontal.TProgressbar")
        self.state.configure(text=state, fg=color)
        self.progress.set(progress)
        self.percent.configure(text=f"Прогресс: {progress} %")
        action = "Экспортировано записей" if self.export else "Импортировано записей"
        self.counter.configure(text=f"{action}: {count}")
        self.message.configure(text=detail, fg=color)
