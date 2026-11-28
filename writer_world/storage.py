from __future__ import annotations

import json
import sqlite3
import shutil
import hashlib
from pathlib import Path
from typing import Any


DEFAULT_CATEGORIES = ["Персонажи", "Локации", "Предметы", "Организации", "Крафты"]


class ProjectDatabase:
    """Local SQLite storage for one Writer World project."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path))
        self._closed = False
        try:
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA foreign_keys = ON")
            self.connection.execute("PRAGMA journal_mode = WAL")
            self._initialize()
        except Exception:
            # A damaged or unsupported project must not leave an open SQLite
            # handle behind. The original file is left untouched for recovery.
            self.connection.close()
            self._closed = True
            raise

    def _initialize(self) -> None:
        with self.connection:
            self.connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS project_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    parent_id INTEGER NULL REFERENCES pages(id) ON DELETE CASCADE,
                    node_type TEXT NOT NULL CHECK(node_type IN ('page', 'folder')),
                    title TEXT NOT NULL,
                    content TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS world_categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    is_default INTEGER NOT NULL DEFAULT 0,
                    sort_order INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS world_objects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category_id INTEGER NOT NULL REFERENCES world_categories(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    short_description TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    image_path TEXT NOT NULL DEFAULT '',
                    extra_json TEXT NOT NULL DEFAULT '{}',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS boards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS board_cards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    board_id INTEGER NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
                    card_type TEXT NOT NULL DEFAULT 'note',
                    title TEXT NOT NULL DEFAULT 'Новая карточка',
                    content TEXT NOT NULL DEFAULT '',
                    x REAL NOT NULL DEFAULT 0,
                    y REAL NOT NULL DEFAULT 0,
                    width REAL NOT NULL DEFAULT 240,
                    height REAL NOT NULL DEFAULT 150,
                    color TEXT NOT NULL DEFAULT '#E8EDF3',
                    linked_object_type TEXT NOT NULL DEFAULT '',
                    linked_object_id INTEGER NULL,
                    extra_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS board_connections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    board_id INTEGER NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
                    source_card_id INTEGER NOT NULL REFERENCES board_cards(id) ON DELETE CASCADE,
                    target_card_id INTEGER NOT NULL REFERENCES board_cards(id) ON DELETE CASCADE,
                    connection_type TEXT NOT NULL DEFAULT 'arrow',
                    label TEXT NOT NULL DEFAULT '',
                    source_anchor TEXT NOT NULL DEFAULT 'right',
                    target_anchor TEXT NOT NULL DEFAULT 'left'
                );

                CREATE TABLE IF NOT EXISTS story_variables (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    board_id INTEGER NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    value_type TEXT NOT NULL DEFAULT 'boolean',
                    initial_value TEXT NOT NULL DEFAULT 'false',
                    description TEXT NOT NULL DEFAULT '',
                    UNIQUE(board_id, name)
                );
                """
            )
            # Migrate projects created by earlier prototypes. Existing arrows
            # receive sensible right-to-left attachment points automatically.
            connection_columns = {
                row[1] for row in self.connection.execute("PRAGMA table_info(board_connections)")
            }
            if "source_anchor" not in connection_columns:
                self.connection.execute(
                    "ALTER TABLE board_connections ADD COLUMN source_anchor TEXT NOT NULL DEFAULT 'right'"
                )
            if "target_anchor" not in connection_columns:
                self.connection.execute(
                    "ALTER TABLE board_connections ADD COLUMN target_anchor TEXT NOT NULL DEFAULT 'left'"
                )
            self.connection.execute(
                "INSERT OR REPLACE INTO project_meta(key, value) VALUES('schema_version', '2')"
            )
            count = self.connection.execute("SELECT COUNT(*) FROM world_categories").fetchone()[0]
            if count == 0:
                self.connection.executemany(
                    "INSERT INTO world_categories(name, is_default, sort_order) VALUES(?, 1, ?)",
                    [(name, index) for index, name in enumerate(DEFAULT_CATEGORIES)],
                )
            board_count = self.connection.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
            if board_count == 0:
                self.connection.execute("INSERT INTO boards(title) VALUES(?)", ("Основная доска",))

    # Pages -----------------------------------------------------------------
    def list_pages(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM pages ORDER BY COALESCE(parent_id, 0), sort_order, title COLLATE NOCASE"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_page(self, page_id: int) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
        return dict(row) if row else None

    def create_page(self, title: str, node_type: str = "page", parent_id: int | None = None) -> int:
        if node_type not in {"page", "folder"}:
            raise ValueError("Неизвестный тип элемента страницы")
        row = self.connection.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM pages WHERE parent_id IS ?", (parent_id,)
        ).fetchone()
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO pages(parent_id, node_type, title, sort_order) VALUES(?, ?, ?, ?)",
                (parent_id, node_type, title.strip() or "Без названия", row[0]),
            )
        return int(cursor.lastrowid)

    def update_page(self, page_id: int, **fields: Any) -> None:
        allowed = {"title", "content", "parent_id", "sort_order", "node_type"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        if "node_type" in updates and updates["node_type"] not in {"page", "folder"}:
            raise ValueError("Неизвестный тип элемента страницы")
        updates["updated_at"] = "CURRENT_TIMESTAMP"
        assignments = []
        values: list[Any] = []
        for key, value in updates.items():
            if key == "updated_at":
                assignments.append("updated_at = CURRENT_TIMESTAMP")
            else:
                assignments.append(f"{key} = ?")
                values.append(value)
        values.append(page_id)
        with self.connection:
            self.connection.execute(
                f"UPDATE pages SET {', '.join(assignments)} WHERE id = ?", values
            )

    def move_page(self, page_id: int, parent_id: int | None, index: int | None = None) -> None:
        """Move a page/folder into a folder or reorder it among siblings.

        ``index`` is the destination position in the destination sibling list.
        Passing ``None`` appends the item to the end. Folder cycles are rejected.
        """
        source = self.get_page(int(page_id))
        if source is None:
            raise ValueError("Элемент для перемещения не найден.")

        destination_parent = None
        if parent_id is not None:
            destination_parent = self.get_page(int(parent_id))
            if destination_parent is None or destination_parent["node_type"] != "folder":
                raise ValueError("Перемещать элементы можно только внутрь существующей папки.")

            ancestor_id = int(parent_id)
            while ancestor_id is not None:
                if ancestor_id == int(page_id):
                    raise ValueError("Нельзя переместить папку внутрь самой себя или её потомка.")
                ancestor = self.get_page(ancestor_id)
                ancestor_id = int(ancestor["parent_id"]) if ancestor and ancestor["parent_id"] is not None else None

        old_parent_id = source["parent_id"]

        def sibling_ids(parent: int | None) -> list[int]:
            rows = self.connection.execute(
                "SELECT id FROM pages WHERE parent_id IS ? ORDER BY sort_order, title COLLATE NOCASE, id",
                (parent,),
            ).fetchall()
            return [int(row[0]) for row in rows]

        old_siblings = sibling_ids(old_parent_id)
        new_siblings = old_siblings if old_parent_id == parent_id else sibling_ids(parent_id)
        if int(page_id) in new_siblings:
            new_siblings.remove(int(page_id))
        destination_index = len(new_siblings) if index is None else max(0, min(int(index), len(new_siblings)))
        new_siblings.insert(destination_index, int(page_id))

        with self.connection:
            if old_parent_id != parent_id:
                self.connection.execute(
                    "UPDATE pages SET parent_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (parent_id, int(page_id)),
                )
                for order, sibling_id in enumerate(old_siblings):
                    if sibling_id != int(page_id):
                        self.connection.execute(
                            "UPDATE pages SET sort_order = ? WHERE id = ?", (order, sibling_id)
                        )
            for order, sibling_id in enumerate(new_siblings):
                self.connection.execute(
                    "UPDATE pages SET sort_order = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (order, sibling_id),
                )

    def delete_page(self, page_id: int) -> None:
        with self.connection:
            self.connection.execute("DELETE FROM pages WHERE id = ?", (page_id,))

    def page_has_children(self, page_id: int) -> bool:
        return bool(
            self.connection.execute("SELECT 1 FROM pages WHERE parent_id = ? LIMIT 1", (page_id,)).fetchone()
        )

    # World categories -----------------------------------------------------
    def list_categories(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM world_categories ORDER BY sort_order, name COLLATE NOCASE"
        ).fetchall()
        return [dict(row) for row in rows]

    def create_category(self, name: str) -> int:
        clean = name.strip()
        if not clean:
            raise ValueError("Название категории не может быть пустым")
        row = self.connection.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 FROM world_categories").fetchone()
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO world_categories(name, is_default, sort_order) VALUES(?, 0, ?)",
                (clean, row[0]),
            )
        return int(cursor.lastrowid)

    def rename_category(self, category_id: int, name: str) -> None:
        clean = name.strip()
        if not clean:
            raise ValueError("Название категории не может быть пустым")
        with self.connection:
            self.connection.execute(
                "UPDATE world_categories SET name = ? WHERE id = ? AND is_default = 0",
                (clean, category_id),
            )

    def delete_category(self, category_id: int) -> bool:
        row = self.connection.execute(
            "SELECT is_default FROM world_categories WHERE id = ?", (category_id,)
        ).fetchone()
        if not row or row[0]:
            return False
        with self.connection:
            self.connection.execute("DELETE FROM world_categories WHERE id = ?", (category_id,))
        return True

    # World objects --------------------------------------------------------
    def list_world_objects(self, category_id: int) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM world_objects WHERE category_id = ? ORDER BY sort_order, name COLLATE NOCASE",
            (category_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_world_object(self, object_id: int) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM world_objects WHERE id = ?", (object_id,)).fetchone()
        return dict(row) if row else None

    def create_world_object(self, category_id: int, name: str) -> int:
        row = self.connection.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM world_objects WHERE category_id = ?",
            (category_id,),
        ).fetchone()
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO world_objects(category_id, name, sort_order) VALUES(?, ?, ?)",
                (category_id, name.strip() or "Без названия", row[0]),
            )
        return int(cursor.lastrowid)

    def update_world_object(self, object_id: int, **fields: Any) -> None:
        allowed = {"name", "short_description", "description", "image_path", "extra_json"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        assignments = []
        values: list[Any] = []
        for key, value in updates.items():
            assignments.append(f"{key} = ?")
            values.append(value)
        assignments.append("updated_at = CURRENT_TIMESTAMP")
        values.append(object_id)
        with self.connection:
            self.connection.execute(
                f"UPDATE world_objects SET {', '.join(assignments)} WHERE id = ?", values
            )

    def delete_world_object(self, object_id: int) -> None:
        with self.connection:
            self.connection.execute("DELETE FROM world_objects WHERE id = ?", (object_id,))


    def add_asset(self, source_path: str | Path) -> str:
        """Copy an image beside the project and return a project-relative path."""
        source = Path(source_path).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        asset_dir = self.path.parent / f"{self.path.stem}_assets"
        asset_dir.mkdir(parents=True, exist_ok=True)
        # Hash in chunks: map images and portraits can be large, and reading an
        # entire source file into RAM just to derive its stable name is wasteful.
        with source.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha1").hexdigest()[:10]
        destination = asset_dir / f"{source.stem}_{digest}{source.suffix.lower()}"
        if not destination.exists():
            shutil.copy2(source, destination)
        return str(Path(asset_dir.name) / destination.name)

    def resolve_asset_path(self, stored_path: str) -> Path:
        path = Path(stored_path)
        return path if path.is_absolute() else (self.path.parent / path).resolve()

    def get_project_setting(self, key: str, default=None):
        """Read a small project-specific JSON setting stored in project_meta."""
        row = self.connection.execute(
            "SELECT value FROM project_meta WHERE key = ?", (str(key),)
        ).fetchone()
        if not row:
            return default
        raw = row[0]
        try:
            return json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return raw

    def set_project_setting(self, key: str, value) -> None:
        """Persist an interface workspace setting without changing the DB schema."""
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with self.connection:
            self.connection.execute(
                "INSERT INTO project_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(key), encoded),
            )

    def close(self) -> None:
        """Commit and close the project database, surfacing save failures.

        A failed commit deliberately leaves the connection open so the caller
        can report the problem and retry instead of silently discarding data.
        """
        if self._closed:
            return
        self.connection.commit()
        self.connection.close()
        self._closed = True

    # Boards ----------------------------------------------------------------
    def get_default_board(self) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM boards ORDER BY id LIMIT 1").fetchone()
        return dict(row) if row else None

    def list_board_cards(self, board_id: int) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM board_cards WHERE board_id = ? ORDER BY id", (board_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def create_board_card(
        self,
        board_id: int,
        title: str = "Новая карточка",
        card_type: str = "note",
        x: float = 0,
        y: float = 0,
    ) -> int:
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO board_cards(board_id, card_type, title, x, y, width, height) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (board_id, card_type, title, x, y, 360, 230),
            )
        return int(cursor.lastrowid)

    def list_board_connections(self, board_id: int) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM board_connections WHERE board_id = ? ORDER BY id", (board_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def create_board_connection(
        self, board_id: int, source_card_id: int, target_card_id: int,
        connection_type: str = "arrow", label: str = "",
        source_anchor: str = "right", target_anchor: str = "left",
    ) -> int:
        if source_card_id == target_card_id:
            raise ValueError("Нельзя соединить карточку саму с собой")
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO board_connections("
                "board_id, source_card_id, target_card_id, connection_type, label, source_anchor, target_anchor"
                ") VALUES(?, ?, ?, ?, ?, ?, ?)",
                (board_id, source_card_id, target_card_id, connection_type, label, source_anchor, target_anchor),
            )
        return int(cursor.lastrowid)

    def update_board_connection(self, connection_id: int, **fields: Any) -> None:
        allowed = {"connection_type", "label", "source_anchor", "target_anchor"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        assignments = [f"{key} = ?" for key in updates]
        with self.connection:
            self.connection.execute(
                f"UPDATE board_connections SET {', '.join(assignments)} WHERE id = ?",
                [*updates.values(), int(connection_id)],
            )

    def delete_board_connection(self, connection_id: int) -> None:
        with self.connection:
            self.connection.execute("DELETE FROM board_connections WHERE id = ?", (connection_id,))

    def list_story_variables(self, board_id: int) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM story_variables WHERE board_id = ? ORDER BY name COLLATE NOCASE, id",
            (int(board_id),),
        ).fetchall()
        return [dict(row) for row in rows]

    def create_story_variable(
        self, board_id: int, name: str, value_type: str = "boolean",
        initial_value: str = "false", description: str = "",
    ) -> int:
        clean_name = str(name or "").strip()
        clean_type = str(value_type or "boolean").strip().lower()
        if not clean_name:
            raise ValueError("Имя переменной не может быть пустым.")
        if clean_type not in {"boolean", "number", "text"}:
            raise ValueError("Неизвестный тип переменной.")
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO story_variables(board_id, name, value_type, initial_value, description) "
                "VALUES(?, ?, ?, ?, ?)",
                (int(board_id), clean_name, clean_type, str(initial_value), str(description or "")),
            )
        return int(cursor.lastrowid)

    def update_story_variable(self, variable_id: int, **fields: Any) -> None:
        allowed = {"name", "value_type", "initial_value", "description"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        if "name" in updates and not str(updates["name"] or "").strip():
            raise ValueError("Имя переменной не может быть пустым.")
        if "value_type" in updates and str(updates["value_type"]).lower() not in {"boolean", "number", "text"}:
            raise ValueError("Неизвестный тип переменной.")
        assignments = [f"{key} = ?" for key in updates]
        with self.connection:
            self.connection.execute(
                f"UPDATE story_variables SET {', '.join(assignments)} WHERE id = ?",
                [*updates.values(), int(variable_id)],
            )

    def delete_story_variable(self, variable_id: int) -> None:
        with self.connection:
            self.connection.execute("DELETE FROM story_variables WHERE id = ?", (int(variable_id),))

    def update_board_card(self, card_id: int, **fields: Any) -> None:
        allowed = {
            "card_type", "title", "content", "x", "y", "width", "height", "color",
            "linked_object_type", "linked_object_id", "extra_json",
        }
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        assignments = [f"{key} = ?" for key in updates]
        with self.connection:
            self.connection.execute(
                f"UPDATE board_cards SET {', '.join(assignments)} WHERE id = ?",
                [*updates.values(), card_id],
            )

    def delete_board_card(self, card_id: int) -> None:
        # Explicitly remove incoming and outgoing arrows before the card. This
        # also repairs projects created by early schemas without FK cascades.
        with self.connection:
            self.connection.execute(
                "DELETE FROM board_connections "
                "WHERE source_card_id = ? OR target_card_id = ?",
                (card_id, card_id),
            )
            self.connection.execute("DELETE FROM board_cards WHERE id = ?", (card_id,))
