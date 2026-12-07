"""Каталог исходных запросов ЛР 2.1 с названиями из комментариев."""
from dataclasses import dataclass
import re

from .database import split_sql


@dataclass(frozen=True)
class Preset:
    title: str
    sql: str


def load_presets(path):
    source = path.read_text(encoding="utf-8-sig")
    parts = re.split(r"^-- ((?:Задание|Вариант) [^\n]+)\n", source, flags=re.MULTILINE)
    presets = []
    for title, body in zip(parts[1::2], parts[2::2]):
        statements = split_sql(body)
        if len(statements) != 1:
            raise ValueError(f"В пункте «{title}» ожидался один SQL-запрос.")
        extra = re.match(r"-- ([^\n]+)", body)
        if extra:
            title = title.rstrip(".") + " — " + extra[1]
        presets.append(Preset(title, statements[0]))
    return presets
