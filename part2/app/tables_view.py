"""Экран таблиц, поиск, сортировка и модальные формы записей."""
import sqlite3
import tkinter as tk
from tkinter import ttk

from .domain import CHOICES, DEFAULT_DATE, HINTS, NULL_OPTION, TABLES, Records, error_text, key_columns, label
from .validation import FieldError
from .widgets import (BLUE, GREEN, MUTED, RED, WHITE, Grid, button, caption, combo, dialog,
                      display, frame)

PAGE_SIZE = 25
ALL_ROWS = "Все значения"
WIDE = {"email": 225, "topic": 205, "discipline_name": 210, "position": 157,
        "lesson_type": 150, "control_type": 145, "first_name": 95, "patronymic": 110,
        "control_date": 115, "birth_date": 110, "admission_year": 125, "academic_year": 115}


def order_key(value):
    if isinstance(value, (int, float)):
        return (0, value)
    if value is not None:
        return (1, str(value).casefold())
    return (2, "")


class TablesView:
    def __init__(self, app, table):
        self.app = app
        self.db = app.db
        self.records = Records(self.db)
        self.table = table
        self.spec = TABLES.get(table)
        self.schema = self.db.schema(table)
        self.keys = key_columns(self.schema)
        self.columns = tuple(row[1] for row in self.schema)
        self.editable = self.spec is not None and bool(self.keys)
        self.default_sort = "surname" if table == "student" and "surname" in self.columns else (self.keys or self.columns)[0]
        self.sort_column = self.default_sort
        self.desc = False
        self.page = 0
        self.filter_column = self.spec.filter_column if self.spec else self.sort_column
        self.filter = tk.StringVar(value=ALL_ROWS)
        self.selected_table = tk.StringVar(value=table)
        self.search = tk.StringVar()
        self.status = tk.StringVar()
        self.rows = []
        self.form = None
        self.confirmation = None

        search = ttk.Entry(app.bar, textvariable=self.search, width=28)
        search.pack(side="right", padx=(14, 0), pady=8)
        caption(app.bar, self.spec.search if self.spec else "Поиск", fg=MUTED, font_name="Note").pack(side="right", padx=(14, 0))
        self.search_field = search
        header = app.title(self.spec.title if self.spec else table, f"Таблица {table}")
        if self.editable:
            self.add_button = button(header, "+  Добавить запись", self.add, "Primary.TButton")
            self.add_button.pack(side="right")
        button(header, "Экспорт", lambda: app.show("export", table)).pack(side="right", padx=8)

        if self.filter_column not in self.columns:
            self.filter_column = self.columns[0]
        filters = frame(app.content)
        filters.pack(fill="x", pady=(17, 15))
        table_field = self.add_filter(filters, "Таблица", app.tables(), self.selected_table)
        table_field.bind("<<ComboboxSelected>>", lambda _event: app.show("tables", self.selected_table.get()))
        self.filter_box = self.add_filter(filters, label(table, self.filter_column), [], self.filter)
        self.filter_box.bind("<<ComboboxSelected>>", lambda _event: self.reset_page())
        self.sort_info = caption(filters, fg=MUTED, font_name="Note")
        self.sort_info.pack(side="right")
        self.reset_button = button(filters, "Сбросить", self.reset)
        self.reset_button.pack(side="right", padx=12)

        self.grid = Grid(app.content)
        self.grid.frame.pack(fill="both", expand=False)
        self.grid.tree.bind("<ButtonRelease-1>", self.action_cell)
        self.grid.tree.bind("<Double-Button-1>", self.double_click)
        footer = frame(app.content, WHITE, True)
        footer.pack(fill="x")
        self.count = caption(footer, fg=MUTED, font_name="Note")
        self.count.pack(side="left", padx=12, pady=9)
        self.next = button(footer, "›", lambda: self.change_page(1), width=3)
        self.number = caption(footer, bg=BLUE, fg=WHITE, padx=10, pady=5)
        self.back = button(footer, "‹", lambda: self.change_page(-1), width=3)
        for widget in (self.next, self.number, self.back):
            widget.pack(side="right", padx=3, pady=7)
        caption(app.content, textvariable=self.status, fg=GREEN).pack(fill="x", pady=(10, 0))
        self.search.trace_add("write", lambda *_: self.reset_page())
        self.reload()

    @staticmethod
    def add_filter(parent, title, values, variable):
        holder = frame(parent)
        holder.pack(side="left", padx=(0, 12))
        caption(holder, title, font_name="LabelBold").pack(fill="x", pady=(0, 4))
        widget = combo(holder, values, variable)
        widget.pack(fill="x")
        return widget

    def reload(self):
        result = self.db.read_table(self.table)
        self.rows = result.rows
        self.columns = result.columns
        if self.filter_column not in self.columns:
            self.filter_column = self.columns[0]
        index = self.columns.index(self.filter_column)
        values = sorted({row[index] for row in self.rows}, key=order_key)
        self.filter_values = {display(value) if value is not None else NULL_OPTION: value for value in values}
        self.filter_values.pop(ALL_ROWS, None)
        self.filter_box.configure(values=(ALL_ROWS, *self.filter_values))
        if self.filter.get() not in self.filter_values:
            self.filter.set(ALL_ROWS)
        self.app.subtitle.set(f"Таблица {self.table}  ·  {len(self.rows)} записей")
        self.render()

    def render(self):
        expression = self.search.get().strip().casefold()
        name = self.filter.get()
        filter_index = self.columns.index(self.filter_column)
        order_index = self.columns.index(self.sort_column)
        selected = self.filter_values.get(name)
        rows = [row for row in self.rows if (name == ALL_ROWS or row[filter_index] == selected)
                and (not expression or any(expression in display(value).casefold() for value in row))]
        rows.sort(key=lambda row: order_key(row[order_index]), reverse=self.desc)
        pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        self.page = min(self.page, pages - 1)
        start = self.page * PAGE_SIZE
        self.visible = rows[start:start + PAGE_SIZE]
        arrow = "↓" if self.desc else "↑"
        headers = [label(self.table, name) + (f" {arrow}" if name == self.sort_column else "")
                   for name in self.columns]
        widths = [WIDE.get(name, max(90, min(len(header) * 8 + 22, 185)))
                  for name, header in zip(self.columns, headers)]
        self.grid.set(headers, self.visible, sort=self.sort, actions=self.editable, widths=widths)
        self.grid.tree.configure(height=max(3, min(len(self.visible), 11)))
        self.sort_info.configure(text=f"Сортировка: {label(self.table, self.sort_column)} {arrow}")
        visible = f"{start + 1}–{start + len(self.visible)} из {len(rows)}" if rows else "0 из 0"
        self.count.configure(text=f"Показано {visible}")
        self.number.configure(text=str(self.page + 1))
        self.back.state(["!disabled" if self.page else "disabled"])
        self.next.state(["!disabled" if self.page + 1 < pages else "disabled"])

    def sort(self, index):
        name = self.columns[index]
        self.desc = not self.desc if name == self.sort_column else False
        self.sort_column = name
        self.reset_page()

    def reset_page(self):
        self.page = 0
        self.render()

    def reset(self):
        self.filter.set(ALL_ROWS)
        self.sort_column = self.default_sort
        self.desc = False
        self.search.set("")
        self.reset_page()

    def change_page(self, step):
        self.page += step
        self.render()

    def action_cell(self, event):
        if not self.editable or self.grid.tree.identify_region(event.x, event.y) != "cell":
            return
        row = self.grid.tree.identify_row(event.y)
        column = self.grid.tree.identify_column(event.x)
        if not row or not column:
            return
        index = int(column[1:]) - 1
        if index == len(self.columns):
            self.edit()
        if index == len(self.columns) + 1:
            self.delete()

    def double_click(self, event):
        column = self.grid.tree.identify_column(event.x)
        if (column and 0 < int(column[1:]) <= len(self.columns)
                and self.grid.tree.identify_region(event.x, event.y) == "cell"):
            self.edit()

    def selection(self):
        selection = self.grid.tree.selection()
        if not selection:
            self.status.set("Выберите строку в таблице.")
            return None
        return dict(zip(self.columns, self.visible[int(selection[0])]))

    def add(self):
        if self.editable:
            self.form = RecordForm(self)

    def edit(self):
        if self.editable:
            record = self.selection()
            if record:
                self.form = RecordForm(self, record)

    def delete(self):
        if not self.editable:
            return
        record = self.selection()
        if not record:
            return
        try:
            cascades = self.records.delete(self.table, record, preview=True)
        except (sqlite3.Error, ValueError) as error:
            self.app.record("Удаление", self.table, error_text(error), error=True)
            self.status.set(error_text(error))
            return
        title = "Удалить запись?"
        window = dialog(self.app.root, title, (600, 315))
        self.confirmation = window
        content = frame(window, WHITE)
        content.pack(fill="both", expand=True, padx=24, pady=18)
        caption(content, title, font_name="PageTitle").pack(fill="x")
        keys = "  ·  ".join(f"{label(self.table, key)} {record[key]}" for key in self.keys)
        caption(content, f"{self.spec.title}  ·  {keys}", fg=MUTED).pack(fill="x", pady=(8, 14))
        if cascades:
            warning = frame(content, "#fff7ed", True)
            warning.pack(fill="x", pady=(5, 12))
            caption(warning, "Связанные записи будут удалены", fg="#9a3412",
                    font_name="LabelBold").pack(fill="x", padx=12, pady=(9, 3))
            details = ", ".join(f"{table} — {count}" for table, count in cascades.items())
            caption(warning, f"ON DELETE CASCADE  ·  {details}", fg="#9a3412", wraplength=500).pack(
                fill="x", padx=12, pady=(0, 9))
        caption(content, "Подтвердите удаление выбранной записи.", fg=MUTED).pack(fill="x", pady=6)
        controls = frame(content, WHITE)
        controls.pack(side="bottom", fill="x")

        def confirm():
            try:
                self.records.delete(self.table, record, expected=cascades)
            except (ValueError, sqlite3.Error) as error:
                message = error_text(error)
                self.app.record("Удаление", self.table, message, error=True)
            else:
                message = "Запись удалена."
                self.app.record("Удаление", self.table, message)
            window.destroy()
            self.reload()
            self.status.set(message)

        self.delete_button = button(controls, "Удалить", confirm, "Danger.TButton")
        self.delete_button.pack(side="right")
        self.cancel_delete = button(controls, "Отмена", window.destroy)
        self.cancel_delete.pack(side="right", padx=9)
        self.cancel_delete.focus_set()


class RecordForm:
    def __init__(self, view, previous=None):
        self.view = view
        self.previous = previous
        self.references = view.records.references(view.table)
        self.variables = {}
        self.fields = {}
        self.hints = {}
        title = ("Изменить" if previous else "Добавить") + f": {view.spec.singular}"
        self.window = dialog(view.app.root, title, (670, 655))
        outer = frame(self.window, WHITE)
        outer.pack(fill="both", expand=True, padx=24, pady=20)
        caption(outer, title, font_name="PageTitle").pack(fill="x")
        subtitle = "изменение записи" if previous else "новая запись"
        caption(outer, f"{view.table}  ·  {subtitle}", fg=MUTED).pack(fill="x", pady=(4, 9))
        caption(outer, "* Обязательное поле", fg=MUTED, font_name="Note").pack(fill="x")
        inputs = frame(outer, WHITE)
        inputs.pack(fill="x", pady=(12, 4))
        for index in range(2):
            inputs.columnconfigure(index, weight=1, uniform="field")
        for index, (_, name, kind, required, default, pk) in enumerate(view.schema):
            holder = frame(inputs, WHITE)
            holder.grid(row=index // 2, column=index % 2, sticky="new", padx=(0, 12), pady=(0, 14))
            value = (previous or {}).get(name)
            variable = tk.StringVar(value="" if value is None else str(value))
            self.variables[name] = variable
            marker = " *" if required or pk else ""
            caption(holder, label(view.table, name) + marker, font_name="LabelBold").pack(fill="x", pady=(0, 4))
            if name in self.references:
                mapping = self.references[name]
                variable.set(next((title for title, key in mapping.items() if key == value), ""))
                widget = combo(holder, tuple(mapping), variable)
                hint = "FK · выберите существующую запись"
                if pk:
                    hint = "PK / FK · часть составного ключа"
            elif name in CHOICES or name == "control_date" and default:
                choices = CHOICES.get(name, (DEFAULT_DATE,))
                widget = combo(holder, (NULL_OPTION, *choices), variable, readonly=False)
                hint = ", ".join(choices)
                if name == "control_date":
                    hint = HINTS[name] + " · пустое поле — NULL"
                    if previous is None:
                        variable.set(DEFAULT_DATE)
            else:
                widget = ttk.Entry(holder, textvariable=variable)
                hint = "PK · целое число больше 0" if pk and kind == "INTEGER" else HINTS.get(name, " ")
            widget.pack(fill="x")
            self.fields[name] = widget
            hint_widget = caption(holder, hint, fg=MUTED, font_name="Note", wraplength=286)
            hint_widget.pack(fill="x", pady=(3, 0))
            self.hints[name] = (hint_widget, hint)
        self.message = caption(outer, fg=RED, wraplength=608)
        self.message.pack(fill="x")
        controls = frame(outer, WHITE)
        controls.pack(side="bottom", fill="x", before=inputs)
        self.save_button = button(controls, "Сохранить", self.save, "Primary.TButton")
        self.save_button.pack(side="right")
        self.cancel_button = button(controls, "Отмена", self.window.destroy)
        self.cancel_button.pack(side="right", padx=8)
        self.window.bind("<Return>", lambda _event: self.save())
        self.fields[next(iter(self.fields))].focus_set()

    def save(self):
        values = {}
        for name, variable in self.variables.items():
            value = variable.get()
            if name in self.references:
                value = self.references[name].get(value)
            values[name] = None if value == NULL_OPTION else value
        for widget, hint in self.hints.values():
            widget.configure(text=hint, fg=MUTED)
        for widget in self.fields.values():
            if isinstance(widget, ttk.Entry) and not isinstance(widget, ttk.Combobox):
                widget.configure(style="TEntry")
        self.message.configure(text="")
        operation = "Изменение" if self.previous else "Добавление"
        try:
            self.view.records.save(self.view.table, values, self.previous)
        except (ValueError, sqlite3.Error) as error:
            if isinstance(error, FieldError):
                field = error.name
            elif "student.email" in str(error):
                field = "email"
            elif "discipline_teacher." in str(error):
                field = "teacher_id"
            else:
                field = None
            message = error_text(error)
            self.view.app.record(operation, self.view.table, message, error=True)
            if field in self.hints:
                self.hints[field][0].configure(text=message, fg=RED)
                widget = self.fields[field]
                if not isinstance(widget, ttk.Combobox):
                    widget.configure(style="Error.TEntry")
                widget.focus_set()
            else:
                self.message.configure(text=message)
            return
        message = "Изменения сохранены." if self.previous else "Запись добавлена."
        self.view.app.record(operation, self.view.table, message)
        self.window.destroy()
        self.view.reload()
        self.view.status.set(message)
