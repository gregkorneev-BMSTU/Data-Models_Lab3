"""Проверки настоящих виджетов Tk. Запускать в графическом сеансе."""
import sqlite3
from pathlib import Path
import tempfile
import tkinter as tk
from unittest.mock import patch
import unittest

from test_core import PART2
from app.database import working_copy
from app.tables_view import ALL_ROWS
from app.ui import Application


class TkTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = working_copy(PART2 / "database" / "LR1_part2.sqlite", self.directory / "test.sqlite")
        self.root = tk.Tk()
        self.root.report_callback_exception = self.callback_failure
        self.app = Application(self.root, PART2)
        self.addCleanup(self.close)
        self.app.start(self.path)
        self.root.update_idletasks()

    def callback_failure(self, _type, value, trace):
        raise value.with_traceback(trace)

    def close(self):
        if self.root.winfo_exists():
            self.app.close()

    def select_record(self, table, column, value):
        self.app.show("tables", table)
        view = self.app.view
        index = view.columns.index(column)
        item = next(iid for iid, row in enumerate(view.visible) if row[index] == value)
        view.grid.tree.selection_set(str(item))
        return view

    def fill_form(self, form, **values):
        for name, value in values.items():
            if name in form.references:
                value = next(title for title, key in form.references[name].items() if key == value)
            form.variables[name].set(value)
        form.save_button.invoke()
        self.root.update_idletasks()

    def test_home_navigation_and_structural_screens(self):
        self.assertEqual(self.app.page, "home")
        cards = tuple(self.app.table_buttons)
        self.assertEqual(len(cards), 8)
        for table in cards:
            self.app.table_buttons[table].invoke()
            view = self.app.view
            self.assertEqual(view.table, table)
            self.assertEqual(len(view.grid.tree.get_children()), len(view.visible))
            self.assertIn("Показано", view.count.cget("text"))
            self.app.nav["home"].invoke()
        for route in ("tables", "sql", "import", "log"):
            self.app.nav[route].invoke()
            self.assertEqual(self.app.page, route)
        self.app.nav["home"].invoke()
        self.app.quick_buttons["export"].invoke()
        self.assertEqual(self.app.page, "export")

    def test_search_filter_sort_and_scroll(self):
        self.app.show("tables", "student")
        view = self.app.view
        view.search.set("ПЕТРОВ")
        self.assertEqual(len(view.grid.tree.get_children()), 1)
        self.assertEqual(view.visible[0][1], "Петров")
        view.reset_button.invoke()
        view.filter.set("ИУ5-42Б")
        view.filter_box.event_generate("<<ComboboxSelected>>")
        self.assertEqual(len(view.visible), 3)
        view.sort(1)
        self.assertEqual(view.visible[0][1], "Сидорова")
        view.reset_button.invoke()
        self.assertEqual(view.filter.get(), ALL_ROWS)
        self.assertEqual(len(view.visible), 7)
        with self.app.db.transaction():
            for i in range(500, 530):
                self.app.db.result("INSERT INTO student(student_id,surname,first_name,group_number) VALUES(?,?,?,?)",
                                   (i, "Тест", "Имя", "ИУ5-34Б"))
        view.reload()
        self.root.update_idletasks()
        view.grid.tree.yview_moveto(1)
        self.assertGreater(view.grid.tree.yview()[0], 0)
        view.next.invoke()
        self.assertEqual(view.number.cget("text"), "2")
        view.back.invoke()
        self.assertEqual(view.number.cget("text"), "1")
        self.root.geometry("930x650")
        self.root.update_idletasks()
        view.grid.tree.xview_moveto(1)
        self.assertGreater(view.grid.tree.xview()[0], 0)

    def test_student_form_validation_edit_delete_and_refresh(self):
        self.app.show("tables", "student")
        view = self.app.view
        view.add_button.invoke()
        view.form.save_button.invoke()
        self.assertIn("обязательное", view.form.hints["student_id"][0].cget("text"))
        form = view.form
        self.fill_form(form, student_id="945", surname="Тестов", first_name="Имя",
                       group_number="ИУ5-34Б", email="student1@example.com")
        self.assertIn("UNIQUE", form.hints["email"][0].cget("text"))
        self.fill_form(form, email="")
        self.assertEqual(len(view.grid.tree.get_children()), 8)
        view = self.select_record("student", "student_id", 945)
        self.app.data_menu.invoke(3)
        self.fill_form(view.form, surname="Тестовый")
        self.assertIn("Тестовый", [row[1] for row in view.visible])
        self.app.show("tables", "control_result")
        results = self.app.view
        results.add_button.invoke()
        self.fill_form(results.form, result_id="945", grade="6", control_type="зачёт", student_id=945, lesson_id=1)
        self.assertIn("Допустимые", results.form.hints["grade"][0].cget("text"))
        self.fill_form(results.form, grade="5")
        self.assertEqual(len(results.visible), 10)
        view = self.select_record("student", "student_id", 945)
        self.app.data_menu.invoke(4)
        view.cancel_delete.invoke()
        self.assertEqual(len(view.visible), 8)
        self.app.data_menu.invoke(4)
        view.delete_button.invoke()
        self.assertEqual(len(view.grid.tree.get_children()), 7)
        self.assertEqual(self.app.db.result("SELECT * FROM control_result WHERE result_id=945").rows, [])

    def test_forms_for_seven_other_tables(self):
        scenarios = (
            ("study_group", dict(group_number="ТЕСТ-1", admission_year=2026)),
            ("teacher", dict(teacher_id=945, surname="Тестов", first_name="Имя", position="Доцент", phone="+7 000")),
            ("discipline", dict(discipline_id=945, discipline_name="Временная дисциплина")),
            ("discipline_teacher", dict(discipline_id=945, teacher_id=945)),
            ("discipline_course", dict(course_id=945, semester=5, academic_year="2026/2027", discipline_id=945,
                                       teacher_id=945, group_number="ТЕСТ-1")),
            ("lesson", dict(lesson_id=945, lesson_date="2026-12-05", topic="Тестовое занятие", lesson_type="лекция",
                            room="555", course_id=945)),
            ("control_result", dict(result_id=945, grade="зачтено", control_type="зачёт", student_id=1, lesson_id=945)),
        )
        for table, fields in scenarios:
            with self.subTest(table=table):
                self.app.show("tables", table)
                view = self.app.view
                count = len(view.visible)
                view.add_button.invoke()
                if table == "study_group":
                    view.form.cancel_button.invoke()
                    self.assertEqual(len(view.visible), count)
                    view.add_button.invoke()
                self.fill_form(view.form, **fields)
                self.assertEqual(len(view.visible), count + 1)
        self.app.db.check_foreign_keys()

    def test_sql_editor_results_errors_and_mutation_confirmation(self):
        self.app.nav["sql"].invoke()
        view = self.app.view
        for index, preset in enumerate(self.app.presets):
            with self.subTest(query=preset.title):
                view.presets.current(index)
                view.presets.event_generate("<<ComboboxSelected>>")
                view.run_button.invoke()
                self.assertEqual(view.input.get("1.0", "end-1c"), preset.sql)
                self.assertTrue(view.grid.tree["columns"])
        view.clear_button.invoke()
        self.assertFalse(view.grid.tree.get_children())
        view.input.insert("1.0", "SELECT invalid FROM student;")
        view.run_button.invoke()
        self.assertIn("no such column", view.message.cget("text"))
        view.clear_button.invoke()
        view.input.insert("1.0", "INSERT INTO study_group VALUES ('ТЕСТ',2026); "
                                 "UPDATE study_group SET admission_year=2027 WHERE group_number='ТЕСТ'; "
                                 "SELECT admission_year FROM study_group WHERE group_number='ТЕСТ';")
        with patch("app.tools_view.messagebox.askyesno", return_value=False) as confirm:
            view.run_button.invoke()
            confirm.assert_called_once()
            self.assertIn("отменено", view.message.cget("text"))
        with patch("app.tools_view.messagebox.askyesno", return_value=True):
            view.run_button.invoke()
        self.assertEqual(view.grid.tree.item("0", "values"), ("2027",))
        self.assertEqual(len(view.results["values"]), 3)
        view.clear_button.invoke()
        view.input.insert("1.0", "DELETE FROM study_group WHERE group_number='ТЕСТ';")
        with patch("app.tools_view.messagebox.askyesno", return_value=True):
            view.run_button.invoke()
        self.app.nav["tables"].invoke()
        self.app.show("tables", "study_group")
        self.assertEqual(len(self.app.view.visible), 4)

    def test_transfer_dialogs_csv_json_and_journal(self):
        for fmt in ("CSV", "JSON"):
            self.app.show("import", "teacher")
            view = self.app.view
            view.format_buttons[fmt].invoke()
            with patch("app.tools_view.filedialog.askopenfilename", return_value=str(
                PART2 / "data" / ("teacher." + fmt.lower())
            )) as choose:
                view.browse_button.invoke()
                choose.assert_called_once()
            view.start_button.invoke()
            self.assertEqual(view.progress.get(), 100)
            self.assertTrue(view.counter.cget("text").endswith("1"))
            self.app.show("tables", "teacher")
            self.app.show("export", "teacher")
            view = self.app.view
            view.format_buttons[fmt].invoke()
            with patch("app.tools_view.filedialog.askdirectory", return_value=str(self.directory)):
                view.browse_button.invoke()
            view.start_button.invoke()
            self.assertEqual(view.progress.get(), 100)
            self.assertTrue((self.directory / view.name.get()).is_file())
        self.app.show("import", "teacher")
        self.app.view.start_button.invoke()
        self.assertIn("не выполнена", self.app.view.state.cget("text"))
        self.app.nav["log"].invoke()
        self.app.log_status.set("Ошибка")
        self.assertEqual(len(self.app.log_grid.tree.get_children()), 1)

    def test_connection_errors_switch_database_and_save_after_restart(self):
        db = self.app.db
        self.app.disconnect()
        with self.assertRaises(sqlite3.ProgrammingError):
            db.result("SELECT 1")
        missing = self.directory / "нет.sqlite"
        self.app.start(missing)
        self.assertIn("не найден", self.app.connection_error)
        malformed = self.directory / "wrong.sqlite"
        malformed.write_text("invalid", encoding="utf-8")
        self.app.start(malformed)
        self.assertIn("не файл", self.app.connection_error)
        with patch("app.ui.filedialog.askopenfilename", return_value=str(self.path)):
            self.app.db_menu.invoke(0)
        self.assertIsNotNone(self.app.db)
        self.app.show("tables", "discipline")
        self.app.view.add_button.invoke()
        self.fill_form(self.app.view.form, discipline_id=945, discipline_name="Проверка сохранности")
        with patch("app.ui.messagebox.showinfo") as info:
            self.app.check_database()
            info.assert_called_once()
        self.app.close()
        self.root = tk.Tk()
        self.app = Application(self.root, PART2)
        self.app.start(self.path)
        self.assertEqual(self.app.db.result("SELECT discipline_name FROM discipline WHERE discipline_id=945").rows,
                         [("Проверка сохранности",)])


if __name__ == "__main__":
    unittest.main()
