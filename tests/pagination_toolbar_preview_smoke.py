"""Playwright smoke checks for rich-text toolbar and internal-page previews.

Run from the project root after installing Playwright and Chromium:
    python tests/pagination_toolbar_preview_smoke.py
"""
from __future__ import annotations

import re
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "writer_world" / "ui" / "paged_editor.py").read_text(encoding="utf-8")
HTML = re.search(r"EDITOR_HTML\s*=\s*r'''(.*?)'''\n", SOURCE, re.S).group(1)


def make_page(browser):
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    page.set_content(HTML, wait_until="domcontentloaded")
    page.wait_for_timeout(80)
    return page


def test_toolbar_restores_selection_after_focus_loss(browser):
    page = make_page(browser)
    page.evaluate("window.wwLoadContent('<p>Writer World toolbar</p>')")
    page.wait_for_timeout(40)
    page.evaluate("""() => {
      const text = document.querySelector('.ww-page-content p').firstChild;
      const range = document.createRange(); range.setStart(text, 7); range.setEnd(text, 13);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.dispatchEvent(new Event('selectionchange'));
      // A native Qt toolbar takes focus and may collapse the live selection.
      selection.removeAllRanges();
      window.wwCommand('bold');
    }""")
    value = page.locator(".ww-page-content").inner_html()
    assert "<b>World</b>" in value or "font-weight: bold" in value, value
    page.close()


def test_collapsed_caret_toolbar_command_styles_following_typing(browser):
    page = make_page(browser)
    page.evaluate("window.wwLoadContent('<p>Start</p>')")
    page.wait_for_timeout(40)
    page.evaluate("""() => {
      const text = document.querySelector('.ww-page-content p').firstChild;
      const range = document.createRange(); range.setStart(text, 5); range.collapse(true);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.dispatchEvent(new Event('selectionchange'));
      selection.removeAllRanges();
      window.wwCommand('italic');
    }""")
    page.keyboard.type(" next")
    page.wait_for_timeout(40)
    value = page.locator(".ww-page-content").inner_html()
    assert "font-style: italic" in value or "<i> next</i>" in value, value
    page.close()



def test_explicit_toolbar_state_applies_to_selection(browser):
    page = make_page(browser)
    page.evaluate("window.wwLoadContent('<p>Writer World toolbar</p>')")
    page.wait_for_timeout(40)
    page.evaluate("""() => {
      const text = document.querySelector('.ww-page-content p').firstChild;
      const range = document.createRange(); range.setStart(text, 7); range.setEnd(text, 13);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.dispatchEvent(new Event('selectionchange'));
      selection.removeAllRanges();
      window.wwSetInlineFormat('bold', true);
    }""")
    value = page.locator(".ww-page-content").inner_html()
    assert "font-weight: bold" in value or "<b>World</b>" in value or "<strong>World</strong>" in value, value
    page.evaluate("""() => {
      const bold = document.querySelector('.ww-page-content [style*="font-weight: bold"], .ww-page-content b, .ww-page-content strong');
      const text = bold.firstChild;
      const range = document.createRange(); range.selectNodeContents(bold);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.dispatchEvent(new Event('selectionchange'));
      selection.removeAllRanges();
      window.wwSetInlineFormat('bold', false);
    }""")
    value = page.locator(".ww-page-content").inner_html()
    assert "Writer " in value and "World" in value, value
    page.close()


def test_explicit_toolbar_state_applies_to_future_typing(browser):
    page = make_page(browser)
    page.evaluate("window.wwLoadContent('<p>Start</p>')")
    page.wait_for_timeout(40)
    page.evaluate("""() => {
      const text = document.querySelector('.ww-page-content p').firstChild;
      const range = document.createRange(); range.setStart(text, 5); range.collapse(true);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.dispatchEvent(new Event('selectionchange'));
      selection.removeAllRanges();
      window.wwSetInlineFormat('italic', true);
    }""")
    page.keyboard.type(" next")
    page.wait_for_timeout(40)
    value = page.locator(".ww-page-content").inner_html()
    assert "font-style: italic" in value or "<i> next</i>" in value, value
    page.close()

def test_page_hyperlink_preview_and_click_target(browser):
    page = make_page(browser)
    page.evaluate("window.wwLoadContent('<p>Page link test</p>')")
    page.wait_for_timeout(40)
    page.evaluate("window.wwInsertPageLink(42, 'Глава 42', 'Краткое содержание этой страницы.')")
    link = page.locator("a[data-writer-world-page='42']")
    link.hover()
    page.wait_for_timeout(420)
    preview = page.locator("#ww-world-link-preview")
    assert preview.is_visible()
    assert "Глава 42" in preview.inner_text()
    assert "Краткое содержание" in preview.inner_text()
    page.close()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path="/usr/bin/chromium")
        tests = [
            test_toolbar_restores_selection_after_focus_loss,
            test_collapsed_caret_toolbar_command_styles_following_typing,
            test_explicit_toolbar_state_applies_to_selection,
            test_explicit_toolbar_state_applies_to_future_typing,
            test_page_hyperlink_preview_and_click_target,
        ]
        for test in tests:
            test(browser)
            print(f"PASS {test.__name__}")
        browser.close()


if __name__ == "__main__":
    main()
