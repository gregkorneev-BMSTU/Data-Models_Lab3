# Соответствие методичке

Числа в правой колонке относятся к файлам в [screenshots/](../screenshots/). Автоматические проверки находятся в [test_core.py](../tests/test_core.py) и [gui_check.py](../tests/gui_check.py).

| Пункт | Реализация | Проверка | Снимки |
| --- | --- | --- | --- |
| 1.1 Главное окно Tkinter | [main.py](../main.py), `Application` и `make_shell()` в [ui.py](../app/ui.py) | `test_home_navigation_and_structural_screens`, запуск из корня | 01 |
| 1.2 Меню приложения | `make_menu()`, действия с файлом и выбранной строкой в [ui.py](../app/ui.py) | `test_connection_errors_switch_database_and_save_after_restart`, `test_student_form_validation_edit_delete_and_refresh` | 02, 13, 17 |
| 1.3 Навигация между разделами | `show()`, кнопки главной и боковой панели в [ui.py](../app/ui.py) | `test_home_navigation_and_structural_screens` | 01, 03–10, 19, 21, 23, 26 |
| 2.1 Подключение к существующему файлу | `connect_file()`, `working_copy()` в [database.py](../app/database.py) | `test_seed_schema_and_integrity` | 01, 18 |
| 2.2 Ошибки подключения | `connect_file()` в [database.py](../app/database.py), `report_connection_error()` в [ui.py](../app/ui.py) | `test_missing_and_invalid_file`, тест переключения файла через меню | 02 |
| 2.3 Закрытие соединения | `Database.close()`, `Application.disconnect()`, протокол закрытия окна | `test_working_copy_keeps_changes`, GUI-проверка закрытия и повторного запуска | 01, 02 |
| 3.1 Произвольный SQL | `split_sql()`, `execute_sql()` в [database.py](../app/database.py), `SqlView` в [tools_view.py](../app/tools_view.py) | Тесты SQL, включая DML, DDL, триггер и транзакции, запуск из виджета | 18–20, 27 |
| 3.2 Сообщения об ошибках SQL | `SqlView.run()`, `show_message()` | `test_sql_rollback_after_invalid_statement`, `test_sql_editor_results_errors_and_mutation_confirmation` | 20, 26 |
| 3.3 Разделение интерфейса и доступа к базе | `SqlView` передаёт операторы в `Database`; результаты возвращаются как `Result` | Тесты SQLite запускаются без Tk; GUI-тесты используют тот же модуль | 18–20 |
| 4.1 Просмотр таблиц | `TablesView` в [tables_view.py](../app/tables_view.py) | `test_home_navigation_and_structural_screens`, `test_search_filter_sort_and_scroll` | 03–10, 12 |
| 4.2 Отображение через Treeview | `Grid.set()` в [widgets.py](../app/widgets.py) | GUI-проверки числа строк, столбцов и двух осей прокрутки | 03–10, 19 |
| 4.3 Обновление после запросов | `TablesView.reload()`, повторное чтение при переходе из редактора и после форм | GUI-проверки формы, SQL и импорта | 12, 16, 26 |
| 5.1 Исходные запросы | [LR2_part1_queries.sql](../queries/LR2_part1_queries.sql), `load_presets()` в [queries.py](../app/queries.py) | `test_presets_are_the_sixteen_original_queries`, запуск всех 16 в GUI | 19 |
| 5.2 Результаты предопределённых запросов | `SqlView.show_result()` | Проверка точного SQL и ожидаемых чисел строк по каждому запросу | 19 |
| 5.3 Выбор и запуск | `ttk.Combobox`, `use_preset()`, «Выполнить» | GUI-тест каталога | 19 |
| 6.1 Экспорт CSV и JSON | `export_table()` в [transfer.py](../app/transfer.py), `TransferView` | `test_csv_json_round_trip`, GUI-тест обоих форматов | 21, 22 |
| 6.2 Импорт CSV и JSON | `import_table()`, `Database.transaction()` | Round trip обоих форматов, BOM, опциональные поля, отложенный FK | 23, 24 |
| 6.3 Ошибки импорта и экспорта | `decode_value()`, проверка структуры, транзакция и отображение статуса | Тесты типов, ключей, кодировки, плохого файла и отката; GUI-тест ошибки | 25, 26 |
| 7.1 Использование макетов Figma | [ui.py](../app/ui.py), [tables_view.py](../app/tables_view.py), [tools_view.py](../app/tools_view.py) | Сопоставление состояний с [экспортами ЛР 3.1](../../part1/screenshots/) | 01, 03–11, 13–15, 17, 19–26 |
| 7.2 Единое оформление | `setup_style()`, палитра и общие элементы в [widgets.py](../app/widgets.py) | Визуальная проверка главной, форм, таблиц, SQL и статусов | 01, 03, 11, 19, 21, 25 |
| 7.3 Визуальное соответствие | [Сравнение состояний и различия](design-qa.md) | Сравнение снимков macOS с 13 макетами, формами и состояниями прототипа | 01–26 |
| 8 Предметная область, проверка и сохранение | [domain.py](../app/domain.py), [validation.py](../app/validation.py), `RecordForm` и каскадное удаление | GUI-формы всех восьми таблиц, тесты студента, оценок, связей и повторного запуска | 03–17 |

В пункте 5.1 для каталога использована ЛР 2.1. Восьмое задание охватывает группы, студентов, преподавателей, дисциплины, курсы, связи дисциплин и преподавателей, занятия и результаты контроля. В оригинале после задания 8 нет описания дополнительной работы.
