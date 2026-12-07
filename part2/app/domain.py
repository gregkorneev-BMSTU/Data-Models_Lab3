"""Предметные таблицы, подписи полей и параметризованные операции."""
from dataclasses import dataclass

from .database import identifier
from .validation import FieldError, clean_form_value


@dataclass(frozen=True)
class Table:
    title: str
    singular: str
    filter_column: str
    search: str


TABLES = {
    "student": Table("Студенты", "студент", "group_number", "Фамилия, имя, эл. почта"),
    "study_group": Table("Учебные группы", "учебная группа", "admission_year", "Номер группы"),
    "teacher": Table("Преподаватели", "преподаватель", "position", "Фамилия, имя, должность"),
    "discipline": Table("Дисциплины", "дисциплина", "discipline_name", "Название"),
    "discipline_course": Table("Курсы дисциплин", "курс дисциплины", "semester", "Группа или ID"),
    "discipline_teacher": Table("Дисциплины и преподаватели", "дисциплина и преподаватель",
                                "discipline_id", "ID дисциплины"),
    "lesson": Table("Занятия", "занятие", "topic", "Тема занятия"),
    "control_result": Table("Результаты контроля", "результат контроля", "control_type", "Студент или вид"),
}
LABELS = {
    "student_id": "ID студента", "teacher_id": "ID преподавателя", "discipline_id": "ID дисциплины",
    "lesson_id": "ID занятия", "course_id": "ID курса", "result_id": "ID результата",
    "surname": "Фамилия", "first_name": "Имя", "patronymic": "Отчество",
    "birth_date": "Дата рождения", "email": "Эл. почта", "group_number": "Номер группы",
    "admission_year": "Год поступления", "position": "Должность", "phone": "Телефон",
    "discipline_name": "Название дисциплины", "semester": "Семестр", "academic_year": "Учебный год",
    "lesson_date": "Дата занятия", "topic": "Тема", "lesson_type": "Тип занятия", "room": "Аудитория",
    "grade": "Оценка", "control_type": "Вид контроля", "control_date": "Дата контроля",
}
CHOICES = {
    "grade": ("2", "3", "4", "5", "зачтено", "не зачтено"),
    "lesson_type": ("лекция", "семинар", "лабораторная работа"),
}
HINTS = {
    "group_number": "1–20 символов", "admission_year": "1000–9999",
    "surname": "1–50 символов", "first_name": "1–50 символов", "patronymic": "1–50 символов",
    "birth_date": "ГГГГ-ММ-ДД", "lesson_date": "ГГГГ-ММ-ДД", "control_date": "ГГГГ-ММ-ДД",
    "email": "Уникальный адрес электронной почты", "discipline_name": "1–150 символов",
    "academic_year": "ГГГГ/ГГГГ, второй год на 1 больше", "semester": "1–12",
    "topic": "1–200 символов", "room": "До 30 символов",
}
DEFAULT_DATE = "Сегодня (CURRENT_DATE)"
NULL_OPTION = "— (NULL)"


def label(table, column):
    if column == "group_number" and table != "study_group":
        return "Группа"
    if column == "discipline_id" and table in {"discipline_course", "discipline_teacher"}:
        return "Дисциплина"
    if column == "teacher_id" and table in {"discipline_course", "discipline_teacher"}:
        return "Преподаватель"
    return LABELS.get(column, column)


def key_columns(schema):
    return [item[1] for item in sorted(schema, key=lambda row: row[5]) if item[5]]


def criteria(keys):
    return " AND ".join(f"{identifier(key)} IS ?" for key in keys)


def reference_label(table, row, key):
    if table in {"student", "teacher"} and "surname" in row:
        name = " ".join(str(row.get(field) or "") for field in ("surname", "first_name", "patronymic")).strip()
        return f"{name} · ID {key}"
    column = {"lesson": "topic", "discipline": "discipline_name",
              "discipline_course": "group_number"}.get(table)
    return f"{row[column]} · ID {key}" if column and row.get(column) else str(key)


class Records:
    def __init__(self, database):
        self.db = database

    def references(self, table):
        """Списки FK берутся из базы, поэтому форма показывает текущие записи."""
        references = {}
        for _, seq, parent, field, target, *_ in self.db.foreign_keys(table):
            if seq != 0:
                continue
            result = self.db.read_table(parent)
            matches = {}
            for values in result.rows:
                row = dict(zip(result.columns, values))
                key = row[target]
                matches[reference_label(parent, row, key)] = key
            references[field] = matches
        return references

    def save(self, table, values, previous=None):
        schema = self.db.schema(table)
        keys = key_columns(schema)
        data = {}
        for _, name, kind, required, default, pk in schema:
            value = values.get(name, "")
            if name == "control_date" and value == DEFAULT_DATE and default:
                continue
            data[name] = clean_form_value(name, value, kind, required or pk, CHOICES.get(name))
        table_sql = f"main.{identifier(table)}"
        with self.db.transaction():
            if previous is None:
                columns = ", ".join(map(identifier, data))
                placeholders = ", ".join("?" for _ in data)
                self.db.result(f"INSERT INTO {table_sql} ({columns}) VALUES ({placeholders})",
                               tuple(data.values()))
            else:
                changes = [f"{identifier(name)} = ?" for name in data]
                if "control_date" not in data and "control_date" in values:
                    changes.append('"control_date" = CURRENT_DATE')
                result = self.db.result(f"UPDATE {table_sql} SET {', '.join(changes)} WHERE {criteria(keys)}",
                                        (*data.values(), *(previous[key] for key in keys)))
                if result.affected != 1:
                    raise ValueError("Исходная запись уже была изменена или удалена.")

    def delete(self, table, record, *, preview=False, expected=None):
        keys = key_columns(self.db.schema(table))
        if not keys:
            raise ValueError("Для удаления через форму требуется первичный ключ.")
        connection = self.db.connection
        connection.execute("BEGIN IMMEDIATE")
        try:
            tables = self.db.table_names()
            counts = {name: connection.execute(f"SELECT COUNT(*) FROM main.{identifier(name)}").fetchone()[0]
                      for name in tables}
            result = self.db.result(f"DELETE FROM main.{identifier(table)} WHERE {criteria(keys)}",
                                    tuple(record[key] for key in keys))
            if result.affected != 1:
                raise ValueError("Исходная запись уже была изменена или удалена.")
            cascades = {}
            for name in tables:
                after = connection.execute(f"SELECT COUNT(*) FROM main.{identifier(name)}").fetchone()[0]
                extra = counts[name] - after - int(name == table)
                if extra > 0:
                    cascades[name] = extra
            if preview:
                connection.rollback()
                return cascades
            if expected is not None and cascades != expected:
                raise ValueError("Связанные записи изменились. Подтвердите удаление повторно.")
            self.db.check_foreign_keys()
            connection.commit()
            return cascades
        except BaseException:
            connection.rollback()
            raise


def error_text(error):
    text = str(error)
    if "UNIQUE constraint failed: student.email" in text:
        return "Этот адрес уже используется (UNIQUE)."
    if "UNIQUE constraint failed: discipline_teacher." in text:
        return "Такая пара дисциплины и преподавателя уже существует (составной PK)."
    if "UNIQUE constraint failed:" in text:
        return "Запись с таким ключом уже существует."
    if "FOREIGN KEY constraint failed" in text:
        return "Связанная запись отсутствует (FOREIGN KEY)."
    if isinstance(error, FieldError):
        return error.message
    return text
