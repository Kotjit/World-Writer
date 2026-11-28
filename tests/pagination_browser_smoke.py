"""Optional Chromium smoke tests for the paginated WebEngine document.

Run from the project root after installing Playwright and Chromium:
    python tests/pagination_browser_smoke.py
This is intentionally not collected by pytest so Playwright is not a runtime dependency.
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
    page.wait_for_timeout(60)
    return page


def snapshot(page):
    return page.evaluate("""() => {
      const selection = getSelection();
      const node = selection?.anchorNode;
      const element = node?.nodeType === Node.ELEMENT_NODE ? node : node?.parentElement;
      const selectedPage = element?.closest('.ww-page');
      const pages = [...document.querySelectorAll('#page-stack > .ww-page')];
      return {
        count: pages.length,
        selectionPage: pages.indexOf(selectedPage) + 1,
        selectionOffset: selection?.anchorOffset ?? -1,
        selectionConnected: !!node && node.isConnected,
        overflow: pages.filter(p => {
          const body = p.querySelector('.ww-page-content');
          return body.scrollHeight > body.clientHeight + 1;
        }).length,
        chars: pages.map(p => p.textContent.length),
        content: window.wwGetContent()
      };
    }""")


def set_caret_at_end_of_first_page(page):
    page.evaluate("""() => {
      const body = document.querySelector('#page-stack > .ww-page:first-child .ww-page-content');
      const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
      let last = null, node;
      while ((node = walker.nextNode())) last = node;
      if (!last) throw new Error('First page has no text node');
      const range = document.createRange();
      range.setStart(last, last.length);
      range.collapse(true);
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }""")


def test_continuous_typing_across_page_break(browser):
    page = make_page(browser)
    original = "Обычный текст для проверки пагинации. " * 250
    page.evaluate("text => window.wwLoadContent('<p>' + text + '</p>')", original)
    page.wait_for_timeout(80)
    initial = snapshot(page)
    assert initial["count"] >= 2, initial
    assert initial["overflow"] == 0, initial
    first_page_chars = initial["chars"][0]
    set_caret_at_end_of_first_page(page)
    inserted = "X" * 120
    page.keyboard.type(inserted, delay=0)
    page.wait_for_timeout(100)
    final = snapshot(page)
    assert final["count"] <= initial["count"] + 1, final
    assert final["overflow"] == 0, final
    assert final["selectionConnected"], final
    assert final["selectionPage"] >= 2, final
    expected_text = original[:first_page_chars] + inserted + original[first_page_chars:]
    actual_text = page.evaluate("() => { const d=document.createElement('div'); d.innerHTML=window.wwGetContent(); return d.textContent; }")
    if actual_text != expected_text:
        mismatch = next((i for i, (a, b) in enumerate(zip(actual_text, expected_text)) if a != b), min(len(actual_text), len(expected_text)))
        raise AssertionError((len(actual_text), len(expected_text), mismatch, actual_text[mismatch-30:mismatch+60], expected_text[mismatch-30:mismatch+60], final))
    page.close()


def test_typing_words_and_paragraph_breaks(browser):
    page = make_page(browser)
    original = "Обычный текст для проверки пагинации. " * 250
    page.evaluate("text => window.wwLoadContent('<p>' + text + '</p>')", original)
    page.wait_for_timeout(80)
    before = snapshot(page)
    first_page_chars = before["chars"][0]
    set_caret_at_end_of_first_page(page)
    inserted = " новое слово" * 8
    next_paragraph = "НОВЫЙ АБЗАЦ"
    page.keyboard.type(inserted, delay=0)
    page.keyboard.press("Enter")
    page.keyboard.type(next_paragraph, delay=0)
    page.wait_for_timeout(150)
    after = snapshot(page)
    assert after["overflow"] == 0, after
    assert after["selectionConnected"], after
    assert after["selectionPage"] >= 2, after
    actual = page.evaluate("""() => {
      const wrapper = document.createElement('div');
      wrapper.innerHTML = window.wwGetContent();
      return {
        text: wrapper.textContent,
        separateParagraph: [...wrapper.querySelectorAll('p')]
          .some(node => node.textContent === 'НОВЫЙ АБЗАЦ')
      };
    }""")
    assert actual["text"] == original[:first_page_chars] + inserted + next_paragraph + original[first_page_chars:]
    assert actual["separateParagraph"], actual
    page.close()



def test_typing_inside_long_paragraph_does_not_leave_a_sparse_middle_page(browser):
    page = make_page(browser)
    original = "This is a test of long continuous text and normal typing. " * 250
    page.evaluate("text => window.wwLoadContent('<p>' + text + '</p>')", original)
    page.wait_for_timeout(100)
    before = snapshot(page)
    assert before["count"] >= 4, before
    expected_offset = int(before["chars"][0] * 0.8)
    page.evaluate("""offset => {
      const p = document.querySelector('#page-stack > .ww-page:first-child .ww-page-content p');
      const node = p.firstChild;
      const range = document.createRange();
      range.setStart(node, Math.min(offset, node.length));
      range.collapse(true);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.querySelector('#page-stack').focus();
    }""", expected_offset)
    inserted = "x" * 1600
    for start in range(0, len(inserted), 100):
        page.keyboard.insert_text(inserted[start:start + 100])
        page.wait_for_timeout(10)
    page.wait_for_timeout(180)
    after = snapshot(page)
    assert after["overflow"] == 0, after
    assert after["selectionConnected"], after
    assert after["count"] <= before["count"] + 1, after
    # A previous build moved the entire continued paragraph away and left the
    # second sheet with less than half its normal content. Splitting the final
    # text block at the real page boundary keeps this middle sheet populated.
    assert after["chars"][1] >= 2500, after
    actual = page.evaluate("""() => {
      const wrapper = document.createElement('div');
      wrapper.innerHTML = window.wwGetContent();
      return wrapper.textContent;
    }""")
    expected = original[:expected_offset] + inserted + original[expected_offset:]
    assert actual == expected
    page.close()

def test_page_count_shrinks_after_deleting_large_tail(browser):
    page = make_page(browser)
    original = "Удаление и повторная пагинация. " * 350
    page.evaluate("text => window.wwLoadContent('<p>' + text + '</p>')", original)
    page.wait_for_timeout(80)
    initial = snapshot(page)
    assert initial["count"] >= 3, initial
    # Remove almost the complete document from its end through the editable surface.
    page.evaluate("""() => {
      const body = document.querySelector('#page-stack > .ww-page:last-child .ww-page-content');
      const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
      let last = null, node; while ((node = walker.nextNode())) last = node;
      if (!last) return;
      const range = document.createRange(); range.setStart(last, 0); range.setEnd(last, last.length);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
    }""")
    page.keyboard.press("Backspace")
    page.wait_for_timeout(120)
    after = snapshot(page)
    assert after["count"] <= initial["count"], after
    assert after["overflow"] == 0, after
    page.close()


def test_empty_page_placeholder_is_visible_then_disappears_on_typing(browser):
    page = make_page(browser)
    empty_state = page.evaluate("""() => {
      const body = document.querySelector('.ww-page-content');
      return {
        className: body.className,
        content: getComputedStyle(body, '::before').content,
        color: getComputedStyle(body, '::before').color
      };
    }""")
    assert "ww-empty" in empty_state["className"], empty_state
    assert "Начните писать здесь" in empty_state["content"], empty_state
    page.locator(".ww-page-content").click(position={"x": 12, "y": 12})
    page.keyboard.type("Первый текст")
    page.wait_for_timeout(60)
    non_empty_state = page.evaluate("""() => {
      const body = document.querySelector('.ww-page-content');
      return {className: body.className, content: getComputedStyle(body, '::before').content};
    }""")
    assert "ww-empty" not in non_empty_state["className"], non_empty_state
    page.close()


def test_manually_added_blank_page_survives_reopen(browser):
    page = make_page(browser)
    text = "Текст до вручную вставленной пустой страницы. " * 240
    page.evaluate("text => window.wwLoadContent('<p>' + text + '</p>')", text)
    page.wait_for_timeout(100)

    result = page.evaluate("""() => {
      const first = document.querySelector('#page-stack > .ww-page:first-child');
      const body = first.querySelector('.ww-page-content');
      const rect = body.getBoundingClientRect();
      body.dispatchEvent(new MouseEvent('contextmenu', {
        bubbles: true, cancelable: true,
        clientX: rect.left + 40, clientY: rect.top + 40
      }));
      return window.wwAddEmptyPage();
    }""")
    assert result is True
    page.wait_for_timeout(100)
    inserted = page.evaluate("""() => {
      const pages = [...document.querySelectorAll('#page-stack > .ww-page')];
      const manualIndex = pages.findIndex(p => p.dataset.wwKeepEmpty === '1');
      return {
        count: pages.length,
        manualIndex,
        manualText: manualIndex >= 0 ? pages[manualIndex].textContent.trim() : 'missing',
        overflow: pages.filter(p => {
          const body = p.querySelector('.ww-page-content');
          return body.scrollHeight > body.clientHeight + 1;
        }).length,
        serialized: window.wwGetContent()
      };
    }""")
    assert inserted["manualIndex"] >= 1, inserted
    assert inserted["manualText"] == "", inserted
    assert inserted["overflow"] == 0, inserted
    assert 'data-ww-manual-page-break="1"' in inserted["serialized"], inserted

    page.evaluate("html => window.wwLoadContent(html)", inserted["serialized"])
    page.wait_for_timeout(100)
    restored = page.evaluate("""() => {
      const pages = [...document.querySelectorAll('#page-stack > .ww-page')];
      const manualIndex = pages.findIndex(p => p.dataset.wwKeepEmpty === '1');
      const wrapper = document.createElement('div');
      wrapper.innerHTML = window.wwGetContent();
      return {
        count: pages.length,
        manualIndex,
        manualText: manualIndex >= 0 ? pages[manualIndex].textContent.trim() : 'missing',
        text: wrapper.textContent,
        overflow: pages.filter(p => {
          const body = p.querySelector('.ww-page-content');
          return body.scrollHeight > body.clientHeight + 1;
        }).length
      };
    }""")
    assert restored["manualIndex"] >= 1, restored
    assert restored["manualText"] == "", restored
    assert restored["text"] == text, restored
    assert restored["overflow"] == 0, restored
    page.close()


def test_world_object_drag_drop_inserts_a_real_clickable_hyperlink(browser):
    page = make_page(browser)
    result = page.evaluate("""() => {
      const body = document.querySelector('.ww-page-content');
      const paragraph = body.querySelector('p');
      const range = document.createRange();
      range.setStart(paragraph, 0);
      range.collapse(true);
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      const inserted = window.wwInsertWorldObjectLinkAt(42, 'Северная башня', -100, -100);
      const link = body.querySelector('a[data-writer-world-object]');
      return {
        inserted,
        href: link?.getAttribute('href') || '',
        objectId: link?.dataset.writerWorldObject || '',
        text: link?.textContent || '',
        isAnchor: !!link
      };
    }""")
    assert result == {
        "inserted": True,
        "href": "writerworld-object://42",
        "objectId": "42",
        "text": "Северная башня",
        "isAnchor": True,
    }, result
    page.close()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            executable_path="/usr/bin/chromium",
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        tests = [
            test_continuous_typing_across_page_break,
            test_typing_words_and_paragraph_breaks,
            test_typing_inside_long_paragraph_does_not_leave_a_sparse_middle_page,
            test_page_count_shrinks_after_deleting_large_tail,
            test_empty_page_placeholder_is_visible_then_disappears_on_typing,
            test_manually_added_blank_page_survives_reopen,
            test_world_object_drag_drop_inserts_a_real_clickable_hyperlink,
        ]
        for test in tests:
            test(browser)
            print(f"PASS: {test.__name__}")
        browser.close()


if __name__ == "__main__":
    main()
