import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

PART2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PART2))

from app.database import Database, needs_confirmation, split_sql, working_copy
from app.domain import Records, TABLES
from app.queries import load_presets
from app.transfer import export_table, import_table
from app.validation import FieldError


class CoreTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.seed = PART2 / "database" / "LR1_part2.sqlite"
        self.path = working_copy(self.seed, self.directory / "test.sqlite")
        self.db = Database(self.path)
        self.addCleanup(self.db.close)
        self.records = Records(self.db)

    def test_seed_schema_and_integrity(self):
        self.assertEqual(self.db.result("PRAGMA integrity_check").rows, [("ok",)])
        self.assertEqual(self.db.result("PRAGMA foreign_keys").rows, [(1,)])
        self.db.check_foreign_keys()
        self.assertEqual(set(self.db.table_names()), set(TABLES))
        self.assertEqual(sum(len(self.db.read_table(t).rows) for t in TABLES), 49)
        self.assertEqual(sum(len(self.db.foreign_keys(t)) for t in TABLES), 9)
        self.assertIn("phone", self.db.read_table("teacher").columns)

    def test_missing_and_invalid_file(self):
        missing = self.directory / "missing.sqlite"
        with self.assertRaises(FileNotFoundError):
            Database(missing)
        self.assertFalse(missing.exists())
        wrong = self.directory / "wrong.sqlite"
        wrong.write_text("invalid", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "не файл"):
            Database(wrong)
        with self.assertRaises(FileNotFoundError):
            working_copy(missing, self.directory / "no-copy.sqlite")

    def test_working_copy_keeps_changes(self):
        self.db.result("INSERT INTO study_group VALUES ('ТЕСТ', 2026)")
        self.assertEqual(working_copy(self.seed, self.path), self.path)
        reopened = Database(self.path)
        try:
            self.assertEqual(reopened.result("SELECT * FROM study_group WHERE group_number='ТЕСТ'").rows,
                             [("ТЕСТ", 2026)])
        finally:
            reopened.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            reopened.read_table("student")

    def test_sql_transactions_and_returning(self):
        source = """-- comment
        INSERT INTO study_group VALUES ('Г;1', 2024) RETURNING group_number;
        UPDATE study_group SET admission_year = 2025 WHERE group_number = 'Г;1';
        SELECT admission_year AS year FROM study_group WHERE group_number = 'Г;1';
        DELETE FROM study_group WHERE group_number = 'Г;1';
        """
        statements = split_sql(source)
        self.assertTrue(needs_confirmation(statements))
        with self.assertRaisesRegex(ValueError, "Подтвердите"):
            self.db.execute_sql(statements)
        first, update, query, delete = self.db.execute_sql(statements, allow_changes=True)
        self.assertEqual(first.rows, [("Г;1",)])
        self.assertEqual(update.affected, 1)
        self.assertEqual(query.columns, ("year",))
        self.assertEqual(query.rows, [(2025,)])
        self.assertEqual(delete.affected, 1)

    def test_sql_rollback_after_invalid_statement(self):
        with self.assertRaises(sqlite3.Error):
            self.db.execute_sql(split_sql("INSERT INTO study_group VALUES ('Откат', 2026); SELT *;"),
                                allow_changes=True)
        self.assertEqual(self.db.result("SELECT * FROM study_group WHERE group_number='Откат'").rows, [])
        self.assertFalse(self.db.connection.in_transaction)

    def test_sql_explicit_and_savepoints(self):
        items = split_sql("""BEGIN; INSERT INTO study_group VALUES ('Г1', 2026);
        SAVEPOINT draft; INSERT INTO study_group VALUES ('Г2', 2026);
        ROLLBACK TO draft; RELEASE draft; COMMIT;""")
        self.db.execute_sql(items, allow_changes=True)
        self.db.execute_sql(split_sql("BEGIN; DELETE FROM study_group; ROLLBACK;"), allow_changes=True)
        self.assertEqual(self.db.result("SELECT group_number FROM study_group WHERE group_number GLOB 'Г?'").rows,
                         [("Г1",)])
        with self.assertRaises(ValueError):
            self.db.execute_sql(split_sql("BEGIN; DELETE FROM study_group;"), allow_changes=True)

    def test_sql_maintenance_protection(self):
        self.db.execute_sql(["VACUUM"], allow_changes=True)
        for setting in ("foreign_keys=OFF", "ignore_check_constraints=ON", "writable_schema=ON"):
            with self.subTest(setting=setting), self.assertRaises(sqlite3.DatabaseError):
                self.db.execute_sql([f"PRAGMA {setting}"], allow_changes=True)
        self.assertEqual(self.db.execute_sql(["PRAGMA foreign_keys"])[0].rows, [(1,)])

    def test_sql_trigger_and_dynamic_table(self):
        statements = split_sql("""CREATE TABLE extra(id INTEGER PRIMARY KEY, text TEXT);
        CREATE TABLE log(value TEXT);
        CREATE TRIGGER extra_ai AFTER INSERT ON extra BEGIN
            INSERT INTO log VALUES (new.text); INSERT INTO log VALUES ('1;2');
        END;
        WITH items AS (SELECT 'test') INSERT INTO extra(text) SELECT * FROM items;""")
        self.assertEqual(len(statements), 4)
        self.db.execute_sql(statements, allow_changes=True)
        self.assertEqual(self.db.read_table("log").rows, [("test",), ("1;2",)])
        rows = self.db.execute_sql(["SELECT 1 AS x, 2 AS x"])[0]
        self.assertEqual(rows.columns, ("x", "x"))

    def test_presets_are_the_sixteen_original_queries(self):
        presets = load_presets(PART2 / "queries" / "LR2_part1_queries.sql")
        expected = [7, 7, 5, 1, 5, 3, 1, 1, 1, 1, 7, 3, 4, 9, 7, 1]
        self.assertEqual(len(presets), len(expected))
        for preset, count in zip(presets, expected):
            with self.subTest(query=preset.title):
                result = self.db.execute_sql([preset.sql])[0]
                self.assertEqual(len(result.rows), count)
                self.assertTrue(result.columns)

    def test_student_form_create_edit_delete_and_cascade(self):
        student = {"student_id": "950", "surname": "Тестов", "first_name": "Иван",
                   "group_number": "ИУ5-34Б", "email": "testing@example.test"}
        self.records.save("student", student)
        row = dict(zip(self.db.read_table("student").columns,
                       self.db.result("SELECT * FROM student WHERE student_id=950").rows[0]))
        self.records.save("student", dict(student, surname="Тестовый"), row)
        self.assertEqual(self.db.result("SELECT surname FROM student WHERE student_id=950").rows, [("Тестовый",)])
        self.records.save("control_result", {"result_id": 950, "grade": "5", "control_type": "зачёт",
                                             "student_id": 950, "lesson_id": 1,
                                             "control_date": "Сегодня (CURRENT_DATE)"})
        self.assertEqual(self.db.result("SELECT control_date=CURRENT_DATE FROM control_result WHERE result_id=950").rows,
                         [(1,)])
        expected = self.records.delete("student", row, preview=True)
        self.assertEqual(expected, {"control_result": 1})
        self.assertEqual(self.db.result("SELECT COUNT(*) FROM student WHERE student_id=950").rows, [(1,)])
        self.records.delete("student", row, expected=expected)
        self.assertEqual(self.db.result("SELECT COUNT(*) FROM control_result WHERE result_id=950").rows, [(0,)])

    def test_validation_and_constraints(self):
        for table, data, field in (
            ("study_group", {"group_number": "Тест", "admission_year": "май"}, "admission_year"),
            ("student", {"student_id": 900, "surname": "А", "first_name": "Б",
                         "birth_date": "2026-02-31", "group_number": "ИУ5-34Б"}, "birth_date"),
            ("control_result", {"result_id": 990, "grade": "6", "control_type": "зачёт",
                                "student_id": 1, "lesson_id": 1}, "grade"),
        ):
            with self.subTest(table=table), self.assertRaises(FieldError) as caught:
                self.records.save(table, data)
            self.assertEqual(caught.exception.name, field)
        with self.assertRaises(sqlite3.IntegrityError):
            self.records.save("discipline_teacher", {"discipline_id": 1, "teacher_id": 1})
        with self.assertRaises(sqlite3.IntegrityError):
            self.records.save("student", {"student_id": 991, "surname": "А", "first_name": "Б",
                                          "group_number": "Неверная группа"})
        with self.assertRaises(sqlite3.IntegrityError):
            self.records.save("student", {"student_id": 992, "surname": "А", "first_name": "Б",
                                          "email": "student1@example.com", "group_number": "ИУ5-34Б"})

    def test_csv_json_round_trip(self):
        self.db.result("""CREATE TABLE exchange(id INTEGER NOT NULL PRIMARY KEY, value TEXT, money REAL, raw BLOB)""")
        original = [(1, None, 2.5, b"\x00\xff"), (2, "", None, b""), (3, r"\N", -2.0, None),
                    (4, 'кавычки, "текст"\nещё строка', 0.0, None)]
        for row in original:
            self.db.result("INSERT INTO exchange VALUES (?, ?, ?, ?)", row)
        for fmt in ("CSV", "JSON"):
            with self.subTest(fmt=fmt):
                path = self.directory / ("sample." + fmt.lower())
                self.assertEqual(export_table(self.db, "exchange", path, fmt), len(original))
                self.db.result("DELETE FROM exchange")
                self.assertEqual(import_table(self.db, "exchange", path, fmt), len(original))
                self.assertEqual(self.db.read_table("exchange").rows, original)

    def test_csv_external_bom_and_optional_field(self):
        path = self.directory / "teachers.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("teacher_id", "surname", "first_name", "patronymic", "position"))
            writer.writerow((901, "Проверка", "Имя", "", "доцент, методист"))
        self.assertEqual(import_table(self.db, "teacher", path, "CSV"), 1)
        self.assertEqual(self.db.result("SELECT patronymic, position, phone FROM teacher WHERE teacher_id=901").rows,
                         [(None, "доцент, методист", None)])

    def test_import_rollback_from_wrong_type_and_fk(self):
        path = self.directory / "broken.json"
        first = dict(student_id=901, surname="Тестов", first_name="Имя", group_number="ИУ5-34Б")
        for broken in (dict(first, student_id="902"), dict(first, student_id=902, group_number="Нет"),
                       dict(first, student_id=901)):
            with self.subTest(broken=broken):
                path.write_text(json.dumps([first, broken]), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Запись 2"):
                    import_table(self.db, "student", path, "JSON")
                self.assertEqual(self.db.result("SELECT COUNT(*) FROM student WHERE student_id=901").rows, [(0,)])
        self.db.check_foreign_keys()

    def test_deferred_fk_checked_before_import_commit(self):
        self.db.result("""CREATE TABLE delayed(id INT PRIMARY KEY, group_number TEXT,
            FOREIGN KEY(group_number) REFERENCES study_group(group_number) DEFERRABLE INITIALLY DEFERRED)""")
        path = self.directory / "delayed.json"
        path.write_text('[{"id": 8, "group_number": "absent"}]', encoding="utf-8")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "ссылочная целостность"):
            import_table(self.db, "delayed", path, "JSON")
        self.assertEqual(self.db.read_table("delayed").rows, [])

    def test_import_bad_file_and_export_protection(self):
        path = self.directory / "broken.csv"
        for content in (b"\x81\xff", b"teacher_id,teacher_id\n1,2\n",
                        b"teacher_id,surname,first_name,position\n555,A,B\n",
                        b"teacher_id,surname,first_name,position\n555,\"A,B,Doc"):
            with self.subTest(content=content):
                path.write_bytes(content)
                with self.assertRaises((ValueError, csv.Error)):
                    import_table(self.db, "teacher", path, "CSV")
        with self.assertRaises(ValueError):
            export_table(self.db, "teacher", self.path, "CSV")
        self.assertEqual(len(self.db.read_table("teacher").rows), 4)


if __name__ == "__main__":
    unittest.main()
