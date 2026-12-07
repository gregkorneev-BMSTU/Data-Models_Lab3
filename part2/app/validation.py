"""Проверки типов, форматов и допустимых значений в пользовательских формах."""
from datetime import date
import re


class FieldError(ValueError):
    def __init__(self, name, message):
        super().__init__(f"{name}: {message}")
        self.name = name
        self.message = message


LIMITS = {"surname": 50, "first_name": 50, "patronymic": 50, "group_number": 20,
          "discipline_name": 150, "topic": 200, "room": 30}
RANGES = {"admission_year": (1000, 9999), "semester": (1, 12)}


def clean_form_value(name, value, kind, required, choices=None):
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise FieldError(name, "Заполните обязательное поле.")
        return None
    if kind == "INTEGER":
        if not re.fullmatch(r"[+-]?[0-9]+", text) or len(text) > 40:
            raise FieldError(name, "Введите целое число.")
        number = int(text)
        low, high = RANGES.get(name, (1, 2**63 - 1))
        if not low <= number <= high:
            raise FieldError(name, f"Допустимый диапазон: {low}–{high}.")
        return number
    if choices and text not in choices:
        raise FieldError(name, f"Допустимые значения: {', '.join(choices)}.")
    if name in LIMITS and len(text) > LIMITS[name]:
        raise FieldError(name, f"Допустимо до {LIMITS[name]} символов.")
    if name in {"birth_date", "lesson_date", "control_date"}:
        try:
            if date.fromisoformat(text).isoformat() != text:
                raise ValueError
        except ValueError:
            raise FieldError(name, "Введите существующую дату в формате ГГГГ-ММ-ДД.") from None
    if name == "academic_year":
        if not re.fullmatch(r"[0-9]{4}/[0-9]{4}", text) or int(text[5:]) != int(text[:4]) + 1:
            raise FieldError(name, "Введите два последовательных года в формате ГГГГ/ГГГГ.")
    if name == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", text):
        raise FieldError(name, "Введите адрес вида name@example.test.")
    return text
