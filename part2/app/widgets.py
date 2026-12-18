"""Общие элементы интерфейса и оформление по дизайн-системе ЛР 3.1."""
import tkinter as tk
from tkinter import font, ttk

# Общие цвета и шрифты используют все экраны приложения.
BG = "#f8fafc"
WHITE = "#ffffff"
SIDEBAR = "#dae6f2"
SIDEBAR_SELECTED = "#c9d4df"
PANEL = "#f1f5f9"
LINE = "#e2e8f0"
TEXT = "#0f172a"
MUTED = "#64748b"
BLUE = "#2563eb"
BLUE_LIGHT = "#eff6ff"
GREEN = "#16a34a"
RED = "#dc2626"
ERROR_BG = "#fef2f2"
DARK = "#1e293b"
FONT = "TkDefaultFont"
MONO = "TkFixedFont"


def setup_style(root):
    root.configure(background=BG)
    # Выбираем первый доступный шрифт отдельно для интерфейса и для текста SQL.
    families = set(font.families(root))
    ui = next((name for name in ("SF Pro Text", "Helvetica Neue", "Segoe UI") if name in families), "Helvetica")
    mono = next((name for name in ("JetBrains Mono", "Menlo", "Consolas") if name in families), "Courier")
    for named, family, size in (("TkDefaultFont", ui, 13), ("TkTextFont", ui, 13), ("TkFixedFont", mono, 13)):
        font.Font(root=root, name=named, exists=True).configure(family=family, size=size)
    for name, size, weight in (("PageTitle", 25, "bold"), ("SectionTitle", 17, "bold"),
                               ("LabelBold", 13, "bold"), ("Note", 11, "normal")):
        root.tk.call("font", "create", name, "-family", ui, "-size", size, "-weight", weight)
    style = ttk.Style(root)
    style.theme_use("clam")
    # configure задаёт обычный вид элемента, map меняет его при наведении, выборе или фокусе.
    style.configure(".", font=FONT, foreground=TEXT, background=BG, bordercolor=LINE)
    style.configure("TButton", padding=(12, 6), borderwidth=1, relief="flat",
                    background=WHITE, foreground=TEXT, bordercolor=LINE, lightcolor=WHITE, darkcolor=WHITE)
    style.map("TButton", background=[("active", PANEL)], foreground=[("disabled", MUTED)],
              bordercolor=[("focus", BLUE)])
    for name, color, hover in (("Primary", BLUE, "#1d4ed8"), ("Danger", RED, "#b91c1c"),
                               ("Dark", DARK, "#334155")):
        name += ".TButton"
        style.configure(name, background=color, foreground=WHITE, bordercolor=color,
                        lightcolor=color, darkcolor=color)
        style.map(name, background=[("disabled", MUTED), ("active", hover)],
                  foreground=[("disabled", WHITE)], bordercolor=[("focus", TEXT)])
    style.configure("Nav.TButton", anchor="w", padding=(10, 7), background=SIDEBAR,
                    bordercolor=SIDEBAR, lightcolor=SIDEBAR, darkcolor=SIDEBAR)
    style.map("Nav.TButton", background=[("active", SIDEBAR_SELECTED)])
    style.configure("Selected.Nav.TButton", background=SIDEBAR_SELECTED, bordercolor=SIDEBAR_SELECTED,
                    lightcolor=SIDEBAR_SELECTED, darkcolor=SIDEBAR_SELECTED, font="LabelBold")
    style.configure("TEntry", padding=6, fieldbackground=WHITE)
    style.configure("Error.TEntry", bordercolor=RED)
    style.configure("TCombobox", padding=5, fieldbackground=WHITE, background=WHITE, arrowsize=11)
    style.map("TCombobox", fieldbackground=[("readonly", WHITE)],
              foreground=[("readonly", TEXT)], bordercolor=[("focus", BLUE)])
    style.configure("Treeview", background=WHITE, fieldbackground=WHITE, rowheight=36,
                    font=FONT, borderwidth=0, relief="flat")
    style.configure("Treeview.Heading", padding=(8, 8), background=PANEL, font="LabelBold",
                    relief="flat", borderwidth=0)
    style.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", TEXT)])
    style.map("Treeview.Heading", background=[("active", "#e7eef7")])
    style.configure("Transfer.Horizontal.TProgressbar", background=BLUE, troughcolor=LINE,
                    lightcolor=BLUE, darkcolor=BLUE)
    style.configure("Success.Horizontal.TProgressbar", background=GREEN, troughcolor=LINE,
                    lightcolor=GREEN, darkcolor=GREEN)
    return style


def frame(parent, bg=BG, border=False):
    # При border=True толщина рамки равна одному пикселю.
    return tk.Frame(parent, bg=bg, highlightthickness=int(border), highlightbackground=LINE)


def caption(parent, text="", *, bg=None, fg=TEXT, font_name=FONT, **options):
    # Если фон не указан, подпись получает цвет фона родительского контейнера.
    return tk.Label(parent, text=text, bg=bg or parent.cget("bg"), fg=fg,
                    font=font_name, anchor="w", justify="left", **options)


def button(parent, text, action, style="TButton", **options):
    # Передаём саму функцию action. Tkinter вызовет её при нажатии кнопки.
    return ttk.Button(parent, text=text, command=action, style=style, **options)


def combo(parent, values, variable, width=19, readonly=True):
    # Выбранное значение попадает в variable. Режим readonly разрешает выбор только из списка.
    return ttk.Combobox(parent, values=values, textvariable=variable, width=width,
                        state="readonly" if readonly else "normal")


def display(value):
    # Готовим текст для одной ячейки. SQL NULL показываем как тире, для BLOB выводим размер.
    if value is None:
        return "—"
    if isinstance(value, bytes):
        return f"[BLOB · {len(value)} байт]"
    # Заменяем служебные символы, чтобы содержимое поместилось в одну строку по высоте.
    return str(value).replace("\x00", "\\0").replace("\n", " ↵ ").replace("\r", "")


class Grid:
    """Treeview со скроллбарами, одинаковыми ячейками и произвольными заголовками."""
    def __init__(self, parent):
        self.frame = frame(parent, WHITE, True)
        # При изменении размера окна свободное место получает ячейка с таблицей.
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        # Treeview умеет показывать дерево. Здесь show="headings" скрывает столбец иерархии.
        # Режим browse позволяет выбрать одну строку, height задаёт начальную высоту в строках.
        self.tree = ttk.Treeview(self.frame, show="headings", selectmode="browse", height=5)
        self.tree.grid(row=0, column=0, sticky="nsew")
        # Полосы прокрутки вызывают yview и xview, чтобы сдвинуть видимую область таблицы.
        vertical = ttk.Scrollbar(self.frame, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self.frame, orient="horizontal", command=self.tree.xview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        def sync_scrollbar(scrollbar, first, last):
            # Treeview сообщает границы видимой части в долях от 0 до 1.
            # Если видно всё, скрываем полосу с сохранением её места в сетке для повторного показа.
            scrollbar.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scrollbar.grid_remove()
            else:
                scrollbar.grid()

        self.tree.configure(yscrollcommand=lambda first, last: sync_scrollbar(vertical, first, last),
                            xscrollcommand=lambda first, last: sync_scrollbar(horizontal, first, last))
        self.tree.tag_configure("even", background=WHITE)
        self.tree.tag_configure("odd", background=BG)

    def set(self, columns, rows, *, sort=None, actions=False, widths=None):
        # При обновлении Grid получает заголовки и готовые строки от вызывающего кода.
        # Удаление старых строк из Treeview не затрагивает записи в SQLite.
        tree = self.tree
        if tree.get_children():
            tree.delete(*tree.get_children())
        # Копия позволяет добавить служебные заголовки без изменения исходного списка.
        headers = list(columns)
        if actions:
            headers.extend(("Изм.", "Удал."))
        # Внутренние имена столбцов уникальны, даже если в результате SQL совпали заголовки.
        keys = [f"column{index}" for index in range(len(headers))]
        tree.configure(columns=keys)
        sizes = widths or []
        for index, (key, header) in enumerate(zip(keys, headers)):
            action = actions and index >= len(columns)
            # Для данных берём заданную ширину или оцениваем её по заголовку. Для действий оставляем 60 пикселей.
            width = 60 if action else (sizes[index] if index < len(sizes) else max(95, min(len(header) * 9 + 25, 300)))
            # i=index запоминает номер столбца при создании функции. Без этого при щелчке
            # все заголовки передавали бы в sort последний индекс цикла.
            callback = (lambda i=index: sort(i)) if sort and not action else ""
            tree.heading(key, text=header, anchor="w", command=callback)
            tree.column(key, width=width, minwidth=width, stretch=not action,
                        anchor="center" if action else "w")
        for index, row in enumerate(rows):
            values = tuple(display(value) for value in row)
            if actions:
                # Это текстовые ячейки. Обработчик в tables_view.py определяет действие по месту щелчка.
                values += ("Изм.", "Удал.")
            # Пустая строка задаёт корень дерева, "end" добавляет запись в конец.
            # iid хранит индекс в текущем списке строк и может измениться после сортировки.
            # Теги odd и even чередуют цвет фона соседних строк.
            tree.insert("", "end", iid=str(index), values=values, tags=("odd" if index % 2 else "even",))
        tree.yview_moveto(0)


def dialog(parent, title, size):
    window = tk.Toplevel(parent)
    window.title(title)
    window.configure(bg=WHITE)
    window.transient(parent)
    width, height = size
    # Вычисляем положение окна относительно центра родительского окна.
    x = parent.winfo_rootx() + max((parent.winfo_width() - width) // 2, 0)
    y = parent.winfo_rooty() + max((parent.winfo_height() - height) // 2, 0)
    window.geometry(f"{width}x{height}+{x}+{y}")
    window.minsize(width, height)
    window.bind("<Escape>", lambda _event: window.destroy())
    # Пока диалог открыт, Tkinter направляет события мыши в него и его дочерние элементы.
    window.grab_set()
    return window
