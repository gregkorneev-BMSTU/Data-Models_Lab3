"""Точка входа настольного клиента."""
import argparse
from pathlib import Path
import tkinter as tk

from app.ui import Application

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Клиент учебной базы кафедры ИУ5")
    parser.add_argument("--db", type=Path, help="Открыть указанный файл SQLite")
    args = parser.parse_args()
    root = tk.Tk()
    app = Application(root, ROOT)
    app.start(args.db)
    root.mainloop()


if __name__ == "__main__":
    main()
