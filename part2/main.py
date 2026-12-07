"""Точка входа настольного клиента."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
LOCAL_PYTHON = ROOT / ".runtime" / "python3"


def load_tk():
    try:
        import tkinter
    except ImportError:
        tkinter = None
    if tkinter is not None and (sys.platform != "darwin" or tkinter.TkVersion >= 8.6):
        return tkinter

    restarted = "LAB32_RESTARTED_WITH_LOCAL_PYTHON"
    if LOCAL_PYTHON.is_file() and restarted not in os.environ:
        argv = [str(LOCAL_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]]
        try:
            os.execve(LOCAL_PYTHON, argv, {**os.environ, restarted: "1"})
        except OSError as error:
            raise SystemExit(f"Локальный Python не запустился: {error}") from None

    details = (
        "Для запуска на macOS нужен Python с Tcl/Tk 8.6 или 9. "
        f"Текущий Python: {sys.executable}."
        if sys.platform == "darwin" else "Для запуска нужен Python с модулем tkinter."
    )
    raise SystemExit(f"{details} Инструкция находится в part2/README.md.")


def main():
    parser = argparse.ArgumentParser(description="Клиент учебной базы кафедры ИУ5")
    parser.add_argument("--db", type=Path, help="Открыть указанный файл SQLite")
    args = parser.parse_args()
    tk = load_tk()
    from app.ui import Application

    root = tk.Tk()
    app = Application(root, ROOT)
    app.start(args.db)
    root.mainloop()


if __name__ == "__main__":
    main()
