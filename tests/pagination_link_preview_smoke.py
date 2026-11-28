"""Chromium smoke tests for World-object link previews in the A4 editor."""
from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "writer_world" / "ui" / "paged_editor.py").read_text(encoding="utf-8")
match = re.search(r"EDITOR_HTML\s*=\s*r'''(.*?)'''\n", SOURCE, re.S)
assert match, "EDITOR_HTML was not found"
EDITOR_HTML = match.group(1)


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            executable_path="/usr/bin/chromium",
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page(viewport={"width": 1200, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(EDITOR_HTML, wait_until="domcontentloaded")
        page.wait_for_timeout(120)

        page.evaluate("window.wwLoadContent('<p>Подготовленный текст</p>')")
        page.wait_for_timeout(100)
        page.evaluate("""() => {
          const text = document.querySelector('.ww-page-content p').firstChild;
          const range = document.createRange();
          range.setStart(text, text.length);
          range.collapse(true);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          document.dispatchEvent(new Event('selectionchange'));
        }""")
        page.evaluate("""() => window.wwInsertWorldObjectLinkAt(
          42,
          'Тестовый персонаж',
          {category: 'Персонажи', description: 'Краткое описание персонажа для карточки-подсказки.'},
          -1,
          -1
        )""")
        link = page.locator('a[data-writer-world-object="42"]')
        assert link.count() == 1, "Object link was not inserted"
        assert link.get_attribute("data-ww-category") == "Персонажи"
        assert link.get_attribute("data-ww-description") == "Краткое описание персонажа для карточки-подсказки."
        await_link_box = link.bounding_box()
        assert await_link_box, "Link has no layout box"
        page.mouse.move(await_link_box["x"] + 2, await_link_box["y"] + 2)
        page.wait_for_timeout(450)
        preview = page.locator("#ww-world-link-preview")
        assert preview.is_visible(), "Hover preview card did not appear"
        assert "Тестовый персонаж" in preview.inner_text()
        assert "Краткое описание персонажа" in preview.inner_text()

        serialized = page.evaluate("window.wwGetContent()")
        assert "ww-world-link-preview" not in serialized, "Transient preview leaked into saved document"
        assert "writerworld-object://42" in serialized

        page.mouse.move(800, 800)
        page.wait_for_timeout(80)
        assert not preview.is_visible(), "Preview card did not hide after pointer left the link"
        assert not errors, f"Browser JavaScript errors: {errors}"
        print("PASS: object metadata is attached to the hyperlink")
        print("PASS: hover preview appears with category, title and description")
        print("PASS: preview remains transient and is excluded from saved HTML")
        print("PASS: preview hides when the pointer leaves the link")
        browser.close()


if __name__ == "__main__":
    main()
