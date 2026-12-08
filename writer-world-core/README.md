# writer-world-core

Ядро Writer World на Rust, без интерфейса.

- Этап 1: хранилище, граф сюжета, геометрия A4.
- Этап 3: логика редактора (`editor.rs`) и раскладка по листам A4 (`layout.rs`).
- Этап 2: модель документа и разбор/запись HTML страниц (`document.rs`, `html.rs`).

| Python | Rust |
|---|---|
| `storage.py` | `src/storage.rs` |
| `story_graph.py` | `src/story_graph.rs` |
| `a4_layout.py` | `src/a4_layout.rs` |
| `QTextDocument.toHtml()` / `setHtml()` | `src/document.rs`, `src/html.rs` |

Файл проекта (`.storyproj`, SQLite) совместим с Python-версией в обе стороны:
схема и `schema_version` те же, миграция старых проектов тоже перенесена.

## Проверка

```
cargo test
```

Тесты в `tests/` — это перенос `test_storage.py`, `test_story_graph.py` и
`test_a4_layout.py` (кроме одного Python-специфичного теста с подменой соединения),
плюс несколько новых.

## Известные отличия

- Текст страницы хранится как HTML от Qt. Rust читает его в модель `Document` и пишет обратно в том
  же виде (маркеры разрыва страницы, `font-weight:700`, ссылки `writerworld-page://…`), так что Python-версия
  открывает такие страницы. Незнакомые теги и стили игнорируются, отступы и атрибуты таблиц сохраняются как есть.
- `casefold()` заменён на `to_lowercase()`: расходятся только редкие случаи вроде «ß».
- Частичные обновления (`**fields` в Python) стали структурами `*Patch`.
- Файл `Cargo.lock` появится после первой сборки, его стоит закоммитить.
