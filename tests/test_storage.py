import sqlite3
import tempfile
import unittest
from pathlib import Path

from writer_world.storage import DEFAULT_CATEGORIES, ProjectDatabase


class ProjectDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_path = Path(self.temp_dir.name) / "test.storyproj"
        self.db = ProjectDatabase(self.project_path)

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()


    def test_close_is_idempotent(self):
        self.db.close()
        self.db.close()
        self.assertTrue(self.db._closed)

    def test_close_reports_commit_failure_and_keeps_connection_open(self):
        real_connection = self.db.connection

        class FailingCommitConnection:
            def __init__(self):
                self.closed = False

            def commit(self):
                raise sqlite3.OperationalError("simulated commit failure")

            def close(self):
                self.closed = True

        failing = FailingCommitConnection()
        self.db.connection = failing
        try:
            with self.assertRaisesRegex(sqlite3.OperationalError, "simulated commit failure"):
                self.db.close()
            self.assertFalse(failing.closed)
            self.assertFalse(self.db._closed)
        finally:
            self.db.connection = real_connection

    def test_invalid_project_is_not_overwritten_during_open(self):
        damaged_path = Path(self.temp_dir.name) / "damaged.storyproj"
        original_bytes = b"this is not a SQLite database"
        damaged_path.write_bytes(original_bytes)

        with self.assertRaises(sqlite3.DatabaseError):
            ProjectDatabase(damaged_path)

        self.assertEqual(damaged_path.read_bytes(), original_bytes)

    def test_default_categories_created(self):
        names = [row["name"] for row in self.db.list_categories()]
        self.assertEqual(names, DEFAULT_CATEGORIES)

    def test_project_settings_round_trip_nested_map_data(self):
        map_data = {
            "background_asset": "assets/world_map_ab12.png",
            "markers": [
                {"id": "north-port", "title": "Северный порт", "kind": "location", "x": 120.5, "y": -34.0},
                {"id": "battle", "title": "Битва", "kind": "event", "x": 420.0, "y": 95.0},
            ],
        }
        self.db.set_project_setting("map_workspace", map_data)
        self.assertEqual(self.db.get_project_setting("map_workspace", {}), map_data)
        self.assertEqual(self.db.get_project_setting("missing_key", {"fallback": True}), {"fallback": True})

    def test_page_and_folder_persist(self):
        folder_id = self.db.create_page("Материалы", "folder")
        page_id = self.db.create_page("Пролог", "page", folder_id)
        self.db.update_page(page_id, content="<p>Текст</p>")
        self.assertTrue(self.db.page_has_children(folder_id))
        self.assertEqual(self.db.get_page(page_id)["content"], "<p>Текст</p>")

    def test_page_can_be_moved_into_and_out_of_a_folder(self):
        first_folder = self.db.create_page("Первый раздел", "folder")
        second_folder = self.db.create_page("Второй раздел", "folder")
        page_id = self.db.create_page("Сцена", "page", first_folder)

        self.db.move_page(page_id, second_folder)
        self.assertEqual(self.db.get_page(page_id)["parent_id"], second_folder)

        self.db.move_page(page_id, None)
        self.assertIsNone(self.db.get_page(page_id)["parent_id"])

    def test_folder_cannot_be_moved_into_itself_or_descendant(self):
        parent_id = self.db.create_page("Родитель", "folder")
        child_id = self.db.create_page("Дочерняя папка", "folder", parent_id)
        page_id = self.db.create_page("Страница", "page", child_id)

        with self.assertRaises(ValueError):
            self.db.move_page(parent_id, child_id)
        with self.assertRaises(ValueError):
            self.db.move_page(child_id, page_id)

        self.assertIsNone(self.db.get_page(parent_id)["parent_id"])
        self.assertEqual(self.db.get_page(child_id)["parent_id"], parent_id)

    def test_old_page_can_be_moved_into_a_newer_folder(self):
        page_id = self.db.create_page("Старая страница")
        folder_id = self.db.create_page("Новая папка", "folder")

        self.db.move_page(page_id, folder_id)
        row = self.db.get_page(page_id)
        self.assertEqual(row["parent_id"], folder_id)
        self.assertEqual(self.db.list_pages()[0]["id"], folder_id)

    def test_page_sibling_order_can_be_changed(self):
        first = self.db.create_page("Первый")
        second = self.db.create_page("Второй")
        third = self.db.create_page("Третий")

        self.db.move_page(third, None, 0)
        ordered = [row["id"] for row in self.db.list_pages() if row["parent_id"] is None]
        self.assertEqual(ordered, [third, first, second])

    def test_page_can_be_moved_down_without_skipping_a_sibling(self):
        first = self.db.create_page("Первый")
        second = self.db.create_page("Второй")
        third = self.db.create_page("Третий")

        # Index is the final position after the moved item is removed.
        self.db.move_page(first, None, 1)
        ordered = [row["id"] for row in self.db.list_pages() if row["parent_id"] is None]
        self.assertEqual(ordered, [second, first, third])

    def test_world_custom_category_and_object(self):
        category_id = self.db.create_category("События")
        object_id = self.db.create_world_object(category_id, "Инцидент")
        self.db.update_world_object(object_id, short_description="Первое событие")
        self.assertEqual(self.db.get_world_object(object_id)["short_description"], "Первое событие")


    def test_asset_is_copied_next_to_project(self):
        source = Path(self.temp_dir.name) / "portrait.png"
        source.write_bytes(b"fake-image-data")
        stored = self.db.add_asset(source)
        resolved = self.db.resolve_asset_path(stored)
        self.assertTrue(resolved.exists())
        self.assertEqual(resolved.read_bytes(), b"fake-image-data")

    def test_board_card_persists(self):
        board = self.db.get_default_board()
        card_id = self.db.create_board_card(board["id"], "Начало", x=120, y=230)
        self.db.update_board_card(card_id, title="Первое событие", content="Описание")
        card = self.db.list_board_cards(board["id"])[0]
        self.assertEqual(card["title"], "Первое событие")
        self.assertEqual(card["x"], 120)
        self.assertEqual(card["y"], 230)
        self.assertEqual(card["width"], 360)
        self.assertEqual(card["height"], 230)

    def test_board_card_extra_fields_round_trip(self):
        board = self.db.get_default_board()
        card_id = self.db.create_board_card(board["id"], "Астра", "character")
        fields = {
            "short_description": "Капитан экспедиции",
            "description": "Полная биография персонажа.",
            "image_path": "test_assets/astra.png",
        }
        import json
        self.db.update_board_card(card_id, extra_json=json.dumps(fields, ensure_ascii=False))
        row = next(row for row in self.db.list_board_cards(board["id"]) if row["id"] == card_id)
        self.assertEqual(json.loads(row["extra_json"]), fields)

    def test_board_card_type_and_color_persist(self):
        board = self.db.get_default_board()
        card_id = self.db.create_board_card(board["id"], "Спайк", "note")
        self.db.update_board_card(card_id, card_type="character", color="#DCE8F4")
        card = next(row for row in self.db.list_board_cards(board["id"]) if row["id"] == card_id)
        self.assertEqual(card["card_type"], "character")
        self.assertEqual(card["color"], "#DCE8F4")


    def test_legacy_board_connections_gain_anchor_columns(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.storyproj"
        raw = sqlite3.connect(legacy_path)
        raw.execute(
            "CREATE TABLE board_connections ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "board_id INTEGER NOT NULL, source_card_id INTEGER NOT NULL, "
            "target_card_id INTEGER NOT NULL, connection_type TEXT NOT NULL DEFAULT 'arrow', "
            "label TEXT NOT NULL DEFAULT '')"
        )
        raw.execute(
            "INSERT INTO board_connections(board_id, source_card_id, target_card_id, label) "
            "VALUES(1, 1, 2, 'legacy')"
        )
        raw.commit()
        raw.close()

        migrated = ProjectDatabase(legacy_path)
        try:
            columns = {
                row[1] for row in migrated.connection.execute("PRAGMA table_info(board_connections)")
            }
            self.assertIn("source_anchor", columns)
            self.assertIn("target_anchor", columns)
            row = migrated.connection.execute(
                "SELECT source_anchor, target_anchor, label FROM board_connections WHERE id = 1"
            ).fetchone()
            self.assertEqual(tuple(row), ("right", "left", "legacy"))
        finally:
            migrated.close()

    def test_deleting_board_card_removes_all_attached_connections(self):
        board = self.db.get_default_board()
        first = self.db.create_board_card(board["id"], "Первая")
        middle = self.db.create_board_card(board["id"], "Средняя")
        last = self.db.create_board_card(board["id"], "Последняя")
        self.db.create_board_connection(board["id"], first, middle)
        self.db.create_board_connection(board["id"], middle, last)

        # Simulate an older project database where cascades are unavailable.
        self.db.connection.execute("PRAGMA foreign_keys = OFF")
        self.db.delete_board_card(middle)

        self.assertEqual(self.db.list_board_connections(board["id"]), [])
        remaining_cards = {row["id"] for row in self.db.list_board_cards(board["id"])}
        self.assertEqual(remaining_cards, {first, last})

    def test_board_arrow_connection_persists_and_can_be_removed(self):
        board = self.db.get_default_board()
        source = self.db.create_board_card(board["id"], "Начало")
        target = self.db.create_board_card(board["id"], "Продолжение")
        connection_id = self.db.create_board_connection(
            board["id"], source, target, "arrow", "Далее", "bottom", "top"
        )
        rows = self.db.list_board_connections(board["id"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source_card_id"], source)
        self.assertEqual(rows[0]["target_card_id"], target)
        self.assertEqual(rows[0]["label"], "Далее")
        self.assertEqual(rows[0]["source_anchor"], "bottom")
        self.assertEqual(rows[0]["target_anchor"], "top")
        self.db.delete_board_connection(connection_id)
        self.assertEqual(self.db.list_board_connections(board["id"]), [])


    def test_board_connections_round_trip_all_four_anchor_positions(self):
        board = self.db.get_default_board()
        source = self.db.create_board_card(board["id"], "Исходная заметка")
        target = self.db.create_board_card(board["id"], "Целевая заметка")
        anchors = ("left", "right", "top", "bottom")
        created = set()
        for source_anchor in anchors:
            for target_anchor in anchors:
                connection_id = self.db.create_board_connection(
                    board["id"], source, target,
                    source_anchor=source_anchor, target_anchor=target_anchor,
                )
                created.add(connection_id)
        rows = self.db.list_board_connections(board["id"])
        self.assertEqual(len(rows), 16)
        self.assertEqual({row["id"] for row in rows}, created)
        self.assertEqual(
            {(row["source_anchor"], row["target_anchor"]) for row in rows},
            {(a, b) for a in anchors for b in anchors},
        )

    def test_board_connection_rejects_self_link(self):
        board = self.db.get_default_board()
        note = self.db.create_board_card(board["id"], "Заметка")
        with self.assertRaisesRegex(ValueError, "саму с собой"):
            self.db.create_board_connection(board["id"], note, note)
        self.assertEqual(self.db.list_board_connections(board["id"]), [])

    def test_board_connections_allow_reverse_direction_and_multiple_anchor_pairs(self):
        board = self.db.get_default_board()
        first = self.db.create_board_card(board["id"], "А")
        second = self.db.create_board_card(board["id"], "Б")
        forward = self.db.create_board_connection(
            board["id"], first, second, source_anchor="right", target_anchor="left"
        )
        reverse = self.db.create_board_connection(
            board["id"], second, first, source_anchor="left", target_anchor="right"
        )
        rows = self.db.list_board_connections(board["id"])
        self.assertEqual({row["id"] for row in rows}, {forward, reverse})
        self.assertEqual(
            {(row["source_card_id"], row["target_card_id"]) for row in rows},
            {(first, second), (second, first)},
        )

    def test_story_variables_and_typed_connections_round_trip(self):
        board = self.db.get_default_board()
        source = self.db.create_board_card(board["id"], "Выбор", "choice")
        target = self.db.create_board_card(board["id"], "Ветка", "scene")
        connection_id = self.db.create_board_connection(
            board["id"], source, target, "choice", "Открыть дверь", "right", "left"
        )
        self.db.update_board_connection(connection_id, label="Войти", connection_type="choice")
        connection = self.db.list_board_connections(board["id"])[0]
        self.assertEqual(connection["connection_type"], "choice")
        self.assertEqual(connection["label"], "Войти")

        variable_id = self.db.create_story_variable(
            board["id"], "has_key", "boolean", "true", "Есть ли у героя ключ"
        )
        variable = self.db.list_story_variables(board["id"])[0]
        self.assertEqual(variable["id"], variable_id)
        self.assertEqual(variable["name"], "has_key")
        self.assertEqual(variable["initial_value"], "true")
        self.db.update_story_variable(variable_id, initial_value="false", description="Ключ отсутствует")
        changed = self.db.list_story_variables(board["id"])[0]
        self.assertEqual(changed["initial_value"], "false")
        self.assertEqual(changed["description"], "Ключ отсутствует")
        self.db.delete_story_variable(variable_id)
        self.assertEqual(self.db.list_story_variables(board["id"]), [])


if __name__ == "__main__":
    unittest.main()
