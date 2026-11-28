from __future__ import annotations

import html
import json
from pathlib import Path
from html.parser import HTMLParser

from PySide6.QtCore import Qt, QTimer, Signal, QUrl, QPoint
from PySide6.QtGui import QColor, QCursor, QDragEnterEvent, QDragMoveEvent, QDropEvent, QIcon, QPixmap, QPainter
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMenu, QWidget
from PySide6.QtCore import QObject, Slot, QByteArray, QRectF
from PySide6.QtSvg import QSvgRenderer


PAGE_MIME_TYPE = "application/x-writerworld-page"
PAGE_NODE_TYPE_MIME = "application/x-writerworld-node-type"
WORLD_OBJECT_MIME_TYPE = "application/x-writerworld-world-object"


_ALIGNMENT_ICON_PATHS = {
    "align_left": '<path d="M3 5h18M3 9h12M3 13h18M3 17h12M3 21h18"/>',
    "align_center": '<path d="M3 5h18M6 9h12M3 13h18M6 17h12M3 21h18"/>',
    "align_right": '<path d="M3 5h18M9 9h12M3 13h18M9 17h12M3 21h18"/>',
    "align_justify": '<path d="M3 5h18M3 9h18M3 13h18M3 17h18M3 21h18"/>',
}


def _alignment_menu_icon(name: str) -> QIcon:
    """Render the paragraph-alignment glyphs used by the 0.3.41 editor menu."""
    app = QApplication.instance()
    dark = bool(app.property("writerWorldDarkTheme")) if app is not None else True
    color = "#D4D9E2" if dark else "#536171"
    body = _ALIGNMENT_ICON_PATHS.get(name, _ALIGNMENT_ICON_PATHS["align_justify"])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        f'{body}</svg>'
    )
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if renderer.isValid():
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            renderer.render(painter, QRectF(0, 0, 24, 24))
        finally:
            painter.end()
    return QIcon(pixmap)

# CSS pixels at 96 DPI: A4 portrait (210 × 297 mm), rounded to whole pixels.
A4_WIDTH_PX = 794
A4_HEIGHT_PX = 1123
A4_PAGE_GAP_PX = 36


class _PreviewTextParser(HTMLParser):
    """Extract readable preview text from a stored page's HTML safely."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = " ".join(str(data).split())
        if value:
            self.parts.append(value)


def _page_preview_text(source: str, limit: int = 480) -> str:
    parser = _PreviewTextParser()
    try:
        parser.feed(str(source or ""))
        parser.close()
    except Exception:
        return ""
    text = " ".join(parser.parts)
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


EDITOR_HTML = r'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root {
  color-scheme: light;
  --workspace: #E5E5E5;
  --paper: #ffffff;
  --paper-edge: #B8B8B8;
  --ink: #242424;
  --selection: #D5D5D5;
  --scrollbar-track: #D9D9D9;
  --scrollbar-thumb: #ADADAD;
  --scrollbar-thumb-hover: #858585;
  --page-width: 794px;
  --page-height: 1123px;
  --page-gap: 36px;
  --page-margin: 96px;
}
* { box-sizing: border-box; }
html, body {
  width: 100%; min-width: 100%; min-height: 100%;
  margin: 0; padding: 0; overflow-x: hidden;
  background: var(--workspace); color: var(--ink);
  font-family: Arial, sans-serif;
}
body { overflow-y: auto; }
#workspace {
  min-width: 100%; min-height: 100vh; width: 100%;
  padding: 24px 12px 36px; background: var(--workspace);
}
#page-stack {
  display: flex; flex-direction: column; align-items: center;
  gap: var(--page-gap); width: 100%; min-height: calc(100vh - 60px);
  outline: none; border: 0; padding: 0; margin: 0;
  background: transparent; color: var(--ink);
  caret-color: #202833; white-space: normal;
}
.ww-page {
  position: relative; flex: 0 0 var(--page-height);
  width: var(--page-width); height: var(--page-height);
  min-width: var(--page-width); max-width: var(--page-width);
  min-height: var(--page-height); max-height: var(--page-height);
  padding: var(--page-margin); margin: 0;
  overflow: hidden; background: var(--paper);
  border: 1px solid var(--paper-edge);
  box-shadow: 0 3px 10px rgba(27, 39, 54, .13);
}
.ww-page-content {
  display: flow-root; position: relative;
  width: 100%; height: 100%; min-height: 0;
  overflow: hidden; outline: none;
  font-family: Arial, sans-serif; font-size: 12pt;
  line-height: 1.25; color: var(--ink);
  overflow-wrap: break-word; word-wrap: break-word;
  /* Keep trailing/repeated spaces caret-addressable in Chromium contenteditable. */
  white-space: pre-wrap;
}
.ww-page-content.ww-empty::before {
  content: "Начните писать здесь…";
  position: absolute; top: 0; left: 0;
  color: #9aa5b1; opacity: .92;
  pointer-events: none; user-select: none;
  font: inherit; line-height: inherit;
}
.ww-page-content p { margin: 0 0 .45em; min-height: 1em; text-indent: 24px; }
.ww-page-content > div { text-indent: 24px; }
.ww-page-content p:last-child { margin-bottom: 0; }
.ww-page-content h1 { font-size: 22pt; line-height: 1.18; margin: 14pt 0 8pt; }
.ww-page-content h2 { font-size: 17pt; line-height: 1.2; margin: 12pt 0 6pt; }
.ww-page-content h3 { font-size: 14pt; line-height: 1.2; margin: 10pt 0 5pt; }
.ww-page-content blockquote {
  margin: 5pt 18px 5pt 24px; padding: 7px 10px;
  border-left: 3px solid #b7c1cc; background: #F0F0F0;
  font-style: italic;
}
.ww-page-content ul, .ww-page-content ol {
  padding-left: 28px; margin: .35em 0 .55em;
}
.ww-page-content li { margin: .12em 0; }
.ww-page-content pre { white-space: pre-wrap; overflow-wrap: anywhere; font-family: Consolas, monospace; }
.ww-page-content table {
  width: 100%; max-width: 100%; border-collapse: collapse;
  table-layout: fixed; margin: 6px 0;
}
.ww-page-content td, .ww-page-content th {
  border: 1px solid #888888; padding: 4px 6px; min-width: 18px;
  vertical-align: top;
}
.ww-page-content img { max-width: 100%; max-height: 100%; height: auto; object-fit: contain; }
.ww-page-content a { color: #3975b7; text-decoration: underline; }
.ww-page-content a[data-writer-world-object], .ww-page-content a[data-writer-world-page] { cursor: help; text-decoration-thickness: 1px; text-underline-offset: 2px; }
#ww-world-link-preview {
  display: none; position: fixed; z-index: 2147483000;
  width: 292px; max-width: calc(100vw - 24px); box-sizing: border-box;
  padding: 12px 14px 13px 15px; border: 1px solid #BEBEBE;
  border-left: 4px solid var(--ww-accent, #C89B32); border-radius: 9px;
  background: #FFFFFF; color: #25313E;
  box-shadow: 0 8px 24px rgba(27, 39, 54, .20);
  font: 13px/1.45 'Segoe UI', Arial, sans-serif;
  pointer-events: none; overflow-wrap: anywhere;
}
#ww-world-link-preview .ww-preview-category {
  display: inline-block; margin: 0 0 6px; padding: 2px 7px;
  border-radius: 4px; background: #F0F0F0; color: #657384;
  font-size: 10px; font-weight: 700; letter-spacing: .04em;
  text-transform: uppercase;
}
#ww-world-link-preview .ww-preview-title {
  margin: 0 0 5px; color: #25313E; font-size: 14px; font-weight: 700;
}
#ww-world-link-preview .ww-preview-description {
  margin: 0; max-height: 120px; overflow: hidden;
  color: #5D6A78; white-space: pre-wrap;
}
#ww-world-link-preview .ww-preview-hint {
  margin: 9px 0 0; padding-top: 7px; border-top: 1px solid #E4E4E4;
  color: #8A96A3; font-size: 10px;
}
#page-stack ::selection { background: var(--selection); }
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: var(--scrollbar-track); }
::-webkit-scrollbar-thumb { background: var(--scrollbar-thumb); border: 2px solid var(--scrollbar-track); border-radius: 6px; }
::-webkit-scrollbar-thumb:hover { background: var(--scrollbar-thumb-hover); }
</style>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
</head>
<body>
<div id="workspace">
  <div id="page-stack" contenteditable="true" spellcheck="true" role="textbox" aria-multiline="true">
    <section class="ww-page" data-ww-page="1"><div class="ww-page-content ww-empty"><p><br></p></div></section>
  </div>
</div>
<script>
(() => {
  'use strict';
  const stack = document.getElementById('page-stack');
  const GAP = 36;
  let bridge = null;
  let isLoading = false;
  let isPaginating = false;
  let paginateQueued = false;
  let paginationRaf = 0;
  let savedRange = null;
  let contextImage = null;
  let contextMenuRange = null;
  let contextMenuHasSelection = false;
  let contextMenuTargetPage = null;
  let worldPreviewTimer = 0;
  let activeWorldPreviewLink = null;
  let worldPreviewElement = null;
  const pendingSplitSelections = new WeakMap();
  let lastPageCount = 1;

  function bodies() {
    return Array.from(stack.querySelectorAll(':scope > .ww-page > .ww-page-content'));
  }
  function pageFor(node) {
    if (!node) return null;
    const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    return el ? el.closest('.ww-page') : null;
  }
  function contentBody(node) {
    const page = pageFor(node);
    return page ? page.querySelector('.ww-page-content') : null;
  }
  function emptyParagraph() {
    const p = document.createElement('p');
    p.appendChild(document.createElement('br'));
    return p;
  }
  function updateEmptyPlaceholders() {
    bodies().forEach(body => {
      body.classList.toggle('ww-empty', !hasRealContent(body));
    });
  }
  function hasRealContent(body) {
    return Array.from(body.childNodes).some(node => {
      if (node.nodeType === Node.TEXT_NODE) return !!node.textContent.trim();
      if (node.nodeType !== Node.ELEMENT_NODE) return false;
      if (node.tagName === 'BR') return false;
      if ((node.tagName === 'UL' || node.tagName === 'OL') && !node.children.length) return false;
      if (node.tagName === 'TABLE' && !node.rows.length) return false;
      if (node.tagName === 'P' && !node.textContent.trim() && node.querySelector('br') && !node.querySelector('img,table,hr')) return false;
      return true;
    });
  }
  function selectionTouches(node) {
    const selection = window.getSelection();
    if (!selection || !selection.anchorNode || !selection.focusNode) return false;
    const contains = point => point === node || (node.contains && node.contains(point));
    return contains(selection.anchorNode) || contains(selection.focusNode);
  }
  function captureLiveSelectionWithin(root) {
    const selection = window.getSelection();
    if (!root || !selection || !selection.anchorNode || !selection.focusNode) return null;
    const contains = node => node === root || (root.contains && root.contains(node));
    if (!contains(selection.anchorNode) || !contains(selection.focusNode)) return null;
    return {
      anchorNode: selection.anchorNode,
      anchorOffset: selection.anchorOffset,
      focusNode: selection.focusNode,
      focusOffset: selection.focusOffset,
    };
  }
  function restoreLiveSelection(snapshot) {
    if (!snapshot || !snapshot.anchorNode.isConnected || !snapshot.focusNode.isConnected ||
        !stack.contains(snapshot.anchorNode) || !stack.contains(snapshot.focusNode)) return false;
    const selection = window.getSelection();
    try {
      selection.removeAllRanges();
      if (typeof selection.setBaseAndExtent === 'function') {
        selection.setBaseAndExtent(
          snapshot.anchorNode, snapshot.anchorOffset,
          snapshot.focusNode, snapshot.focusOffset
        );
      } else {
        const range = document.createRange();
        range.setStart(snapshot.anchorNode, snapshot.anchorOffset);
        range.setEnd(snapshot.focusNode, snapshot.focusOffset);
        selection.addRange(range);
      }
      saveSelection();
      return true;
    } catch (_) {
      return false;
    }
  }
  function cleanPlaceholder(body) {
    const children = Array.from(body.childNodes);
    for (const node of children) {
      if (node.nodeType !== Node.ELEMENT_NODE) continue;
      if ((node.tagName === 'UL' || node.tagName === 'OL') && !node.children.length) node.remove();
      else if (node.tagName === 'TABLE' && !node.rows.length) node.remove();
      else if ((children.length > 1 || hasRealContent(body)) && node.tagName === 'P' &&
          !node.textContent.trim() && node.querySelector('br') &&
          !node.querySelector('img,table,hr') && !selectionTouches(node)) node.remove();
    }
    if (!body.childNodes.length) body.appendChild(emptyParagraph());
  }
  function createPage(afterPage = null) {
    const page = document.createElement('section');
    page.className = 'ww-page';
    page.dataset.wwPage = '1';
    const body = document.createElement('div');
    body.className = 'ww-page-content ww-empty';
    body.appendChild(emptyParagraph());
    page.appendChild(body);
    if (afterPage && afterPage.parentNode === stack) afterPage.after(page);
    else stack.appendChild(page);
    return page;
  }
  function ensureNextPage(page) {
    const next = page.nextElementSibling;
    // Overflow must not consume a user-inserted blank page. Put the automatic
    // continuation immediately before that deliberate page instead.
    if (next && next.classList.contains('ww-page') &&
        next.dataset.wwKeepEmpty !== '1') return next;
    return createPage(page);
  }
  function bodyFits(body) {
    return body.scrollHeight <= body.clientHeight + 1;
  }
  function removeEmptyPages() {
    const pages = Array.from(stack.children).filter(el => el.classList.contains('ww-page'));
    while (pages.length > 1) {
      const last = pages[pages.length - 1];
      const body = last.querySelector('.ww-page-content');
      if (last.dataset.wwKeepEmpty === '1' || hasRealContent(body)) break;
      last.remove(); pages.pop();
    }
    if (!pages.length) createPage();
  }
  function collectTextPositions(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const result = [];
    let node, total = 0;
    while ((node = walker.nextNode())) {
      const length = node.nodeValue ? node.nodeValue.length : 0;
      if (!length) continue;
      result.push({node, start: total, end: total + length, length});
      total += length;
    }
    return {items: result, length: total};
  }
  function pointAt(positions, index) {
    for (const item of positions.items) {
      if (index <= item.end) return {node: item.node, offset: Math.max(0, index - item.start)};
    }
    const last = positions.items[positions.items.length - 1];
    return last ? {node:last.node, offset:last.length} : null;
  }
  function rangeBottomAt(block, point) {
    const range = document.createRange();
    range.setStart(block, 0);
    range.setEnd(point.node, point.offset);
    const rect = range.getBoundingClientRect();
    return rect.bottom;
  }
  function textOffsetWithin(root, node, offset) {
    if (!root || !node || (node !== root && !root.contains(node))) return null;
    try {
      const range = document.createRange();
      range.selectNodeContents(root);
      range.setEnd(node, offset);
      return range.toString().length;
    } catch (_) {
      return null;
    }
  }
  function textPointWithin(root, offset) {
    const positions = collectTextPositions(root);
    if (positions.items.length) {
      let remaining = Math.max(0, Math.min(Number(offset) || 0, positions.length));
      for (const item of positions.items) {
        if (remaining < item.length) return {node: item.node, offset: remaining};
        if (remaining === item.length) return {node: item.node, offset: item.length};
        remaining -= item.length;
      }
      const last = positions.items[positions.items.length - 1];
      return {node: last.node, offset: last.length};
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    let element;
    while ((element = walker.nextNode())) {
      if (element.tagName === 'BR') return {node: element.parentNode, offset: Array.prototype.indexOf.call(element.parentNode.childNodes, element)};
    }
    return {node: root, offset: 0};
  }
  function captureSelectionPoint(node, offset, root) {
    const localOffset = textOffsetWithin(root, node, offset);
    return localOffset === null ? {node, offset, localOffset: null} : {node, offset, localOffset};
  }
  function restoreSelectionAfterSplit(block, continuation, splitOffset, snapshot) {
    if (!snapshot) return;
    const resolve = point => {
      if (!point) return null;
      if (point.localOffset === null) {
        return point.node && (point.node === block || point.node === continuation ||
          block.contains(point.node) || continuation.contains(point.node) || point.node.isConnected)
          ? {node: point.node, offset: point.offset} : null;
      }
      if (point.localOffset >= splitOffset) {
        return textPointWithin(continuation, point.localOffset - splitOffset);
      }
      return textPointWithin(block, point.localOffset);
    };
    const anchor = resolve(snapshot.anchor);
    const focus = resolve(snapshot.focus);
    if (!anchor || !focus) return;
    const selection = window.getSelection();
    try {
      selection.removeAllRanges();
      if (typeof selection.setBaseAndExtent === 'function') {
        selection.setBaseAndExtent(anchor.node, anchor.offset, focus.node, focus.offset);
      } else {
        const range = document.createRange();
        range.setStart(anchor.node, anchor.offset);
        range.setEnd(focus.node, focus.offset);
        selection.addRange(range);
      }
    } catch (_) {}
  }
  function restorePendingSplitSelection(continuation) {
    const pending = continuation && pendingSplitSelections.get(continuation);
    if (!pending || !continuation.isConnected) return;
    pendingSplitSelections.delete(continuation);
    restoreSelectionAfterSplit(
      pending.block, continuation, pending.splitOffset, pending.snapshot
    );
    saveSelection();
  }
  function splitTextBlock(block, body) {
    const positions = collectTextPositions(block);
    if (!positions.length) return null;
    // Reserve a small bottom safety band for table cell padding, borders,
    // line-box rounding and paragraph margins. Range rectangles report the
    // glyph box, while the enclosing table contributes its own final pixels.
    const bodyBottom = body.getBoundingClientRect().bottom - 18;
    const first = pointAt(positions, 1);
    if (!first || rangeBottomAt(block, first) > bodyBottom + 1) return null;
    let low = 1, high = positions.length, firstOverflow = positions.length + 1;
    while (low <= high) {
      const mid = (low + high) >> 1;
      const point = pointAt(positions, mid);
      if (point && rangeBottomAt(block, point) > bodyBottom + 1) {
        firstOverflow = mid; high = mid - 1;
      } else low = mid + 1;
    }
    if (firstOverflow > positions.length) return null;
    const cutIndex = Math.max(1, firstOverflow - 1);
    const cutPoint = pointAt(positions, cutIndex);
    if (!cutPoint || !cutPoint.node.nodeValue) return null;
    const text = cutPoint.node.nodeValue;
    let localOffset = cutPoint.offset;
    const whitespace = Math.max(
      text.lastIndexOf(' ', localOffset - 1),
      text.lastIndexOf('\n', localOffset - 1),
      text.lastIndexOf('\t', localOffset - 1)
    );
    if (whitespace >= 0 && localOffset - whitespace < 28) localOffset = whitespace + 1;
    if (localOffset <= 0 || localOffset >= text.length) return null;

    // Range objects are not a safe caret bookmark when extractContents() splits
    // a text node: Chromium may keep the old endpoint in the shortened prefix.
    // Store logical offsets inside this block and rebuild them in the prefix or
    // continuation after the DOM fragment has been moved.
    const selection = window.getSelection();
    let selectionSnapshot = null;
    if (selection && selection.anchorNode && selection.focusNode &&
        stack.contains(selection.anchorNode) && stack.contains(selection.focusNode)) {
      selectionSnapshot = {
        anchor: captureSelectionPoint(selection.anchorNode, selection.anchorOffset, block),
        focus: captureSelectionPoint(selection.focusNode, selection.focusOffset, block),
      };
    } else if (savedRange && savedRange.startContainer.isConnected &&
        savedRange.endContainer.isConnected && stack.contains(savedRange.commonAncestorContainer)) {
      selectionSnapshot = {
        anchor: captureSelectionPoint(savedRange.startContainer, savedRange.startOffset, block),
        focus: captureSelectionPoint(savedRange.endContainer, savedRange.endOffset, block),
      };
    }
    const splitOffset = textOffsetWithin(block, cutPoint.node, localOffset);
    const continuation = block.cloneNode(false);
    const tail = document.createRange();
    tail.setStart(cutPoint.node, localOffset);
    tail.setEnd(block, block.childNodes.length);
    const fragment = tail.extractContents();
    continuation.appendChild(fragment);
    if (!continuation.textContent.trim() && !continuation.querySelector('img,table,br')) {
      tail.insertNode(fragment);
      return null;
    }
    if (selectionSnapshot && splitOffset !== null) {
      pendingSplitSelections.set(continuation, {block, splitOffset, snapshot: selectionSnapshot});
    }
    return continuation;
  }
  function splitOversizedBlock(block, body, nextBody) {
    // First split block containers at their child-block boundary. This covers
    // imported HTML where QTextEdit wrapped a whole chapter in a single DIV.
    const direct = Array.from(block.childNodes).filter(node =>
      node.nodeType === Node.ELEMENT_NODE || (node.nodeType === Node.TEXT_NODE && node.textContent.trim())
    );
    const hasNestedBlocks = direct.some(node => node.nodeType === Node.ELEMENT_NODE &&
      ['P','DIV','H1','H2','H3','H4','BLOCKQUOTE','UL','OL','TABLE'].includes(node.tagName));
    if (hasNestedBlocks && direct.length > 1) {
      const continuation = block.cloneNode(false);
      let guard = 0;
      while (!bodyFits(body) && guard++ < 500 && block.childNodes.length > 1) {
        continuation.insertBefore(block.lastChild, continuation.firstChild);
      }
      if (continuation.childNodes.length) {
        nextBody.insertBefore(continuation, nextBody.firstChild);
        return true;
      }
    }
    // A wrapper containing one tall paragraph needs a matching wrapper on the
    // following sheet; split the paragraph's text nodes without losing inline
    // formatting such as bold, italic, links, or spans.
    if (block.tagName !== 'P' && block.children.length === 1) {
      const child = block.firstElementChild;
      const tail = splitTextBlock(child, body);
      if (tail) {
        const continuation = block.cloneNode(false);
        continuation.appendChild(tail);
        nextBody.insertBefore(continuation, nextBody.firstChild);
        restorePendingSplitSelection(tail);
        return true;
      }
    }
    const tail = splitTextBlock(block, body);
    if (!tail) return false;
    if (block.parentElement && ['UL','OL'].includes(block.parentElement.tagName)) {
      let nextList = nextBody.firstElementChild;
      if (!nextList || nextList.tagName !== block.parentElement.tagName) {
        nextList = block.parentElement.cloneNode(false);
        nextBody.insertBefore(nextList, nextBody.firstChild);
      }
      if (nextList.tagName === 'OL') {
        nextList.start = orderedListStart(block.parentElement) + block.parentElement.children.length - 1;
      }
      nextList.insertBefore(tail, nextList.firstChild);
    } else {
      nextBody.insertBefore(tail, nextBody.firstChild);
    }
    restorePendingSplitSelection(tail);
    return true;
  }
  function orderedListStart(list) {
    const value = parseInt(list.getAttribute('start') || '1', 10);
    return Number.isFinite(value) ? value : 1;
  }
  function getContinuationList(sourceList, nextBody) {
    let nextList = nextBody.firstElementChild;
    if (!nextList || nextList.tagName !== sourceList.tagName) {
      nextList = sourceList.cloneNode(false);
      nextBody.insertBefore(nextList, nextBody.firstChild);
    }
    return nextList;
  }
  function moveLastListItem(list, nextBody) {
    const lastItem = list.lastElementChild;
    if (!lastItem) return false;
    // Numbered lists must continue from the original item index when their
    // tail moves to the next physical sheet. Preserve a live caret in the item
    // because Chromium can otherwise collapse it when the item changes parent.
    const selectionSnapshot = captureLiveSelectionWithin(lastItem);
    const continuationStart = orderedListStart(list) + list.children.length - 1;
    const nextList = getContinuationList(list, nextBody);
    nextList.insertBefore(lastItem, nextList.firstChild);
    if (list.tagName === 'OL') nextList.start = continuationStart;
    if (!list.children.length) list.remove();
    restoreLiveSelection(selectionSnapshot);
    return true;
  }
  function tableGroup(table, tagName) {
    if (tagName === 'THEAD') return table.tHead || table.createTHead();
    if (tagName === 'TFOOT') return table.tFoot || table.createTFoot();
    return table.tBodies[0] || table.createTBody();
  }
  function continuationTable(sourceTable, nextBody, sourceGroup) {
    let nextTable = nextBody.firstElementChild;
    if (!nextTable || nextTable.tagName !== 'TABLE') {
      nextTable = sourceTable.cloneNode(false);
      nextBody.insertBefore(nextTable, nextBody.firstChild);
    }
    const groupTag = sourceGroup ? sourceGroup.tagName : 'TBODY';
    let targetGroup = groupTag === 'THEAD' ? nextTable.tHead
      : groupTag === 'TFOOT' ? nextTable.tFoot : nextTable.tBodies[0];
    if (!targetGroup) {
      targetGroup = sourceGroup ? sourceGroup.cloneNode(false)
        : document.createElement('tbody');
      nextTable.appendChild(targetGroup);
    }
    return targetGroup;
  }
  function splitSingleTableRow(table, body, nextBody, row) {
    // Very tall single-row tables need to split their cell content, otherwise
    // the whole row would be moved from sheet to sheet forever.
    const nextRow = row.cloneNode(false);
    let didSplit = false;
    for (const cell of Array.from(row.children)) {
      const nextCell = cell.cloneNode(false);
      // Preserve all content that follows the current page's lower edge.
      while (!bodyFits(body) && cell.childNodes.length > 1) {
        nextCell.insertBefore(cell.lastChild, nextCell.firstChild);
        didSplit = true;
      }
      const lastBlock = cell.lastElementChild;
      if (!bodyFits(body) && lastBlock) {
        const tail = splitTextBlock(lastBlock, body);
        if (tail) {
          nextCell.insertBefore(tail, nextCell.firstChild);
          didSplit = true;
        }
      }
      nextRow.appendChild(nextCell);
    }
    if (!didSplit) return false;
    const sourceGroup = row.parentElement;
    const targetGroup = continuationTable(table, nextBody, sourceGroup);
    targetGroup.insertBefore(nextRow, targetGroup.firstChild);
    for (const cell of Array.from(nextRow.children)) {
      for (const child of Array.from(cell.children)) restorePendingSplitSelection(child);
    }
    return true;
  }
  function splitTableOverflow(table, body, nextBody) {
    const rows = Array.from(table.rows);
    if (rows.length > 1) {
      const row = rows[rows.length - 1];
      const selectionSnapshot = captureLiveSelectionWithin(row);
      const sourceGroup = row.parentElement;
      const targetGroup = continuationTable(table, nextBody, sourceGroup);
      targetGroup.insertBefore(row, targetGroup.firstChild);
      restoreLiveSelection(selectionSnapshot);
      return true;
    }
    if (rows.length === 1) return splitSingleTableRow(table, body, nextBody, rows[0]);
    return false;
  }
  function pushOverflow(page) {
    const body = page.querySelector('.ww-page-content');
    let moved = 0;
    while (!bodyFits(body) && moved < 300) {
      cleanPlaceholder(body);
      if (bodyFits(body)) break;
      const last = body.lastElementChild;
      if (!last) break;
      const nextPage = ensureNextPage(page);
      const nextBody = nextPage.querySelector('.ww-page-content');

      if (last.tagName === 'TABLE') {
        if (splitTableOverflow(last, body, nextBody)) {
          // Rows/cell tails are moved incrementally, retaining table order.
        } else if (body.children.length > 1) {
          const selectionSnapshot = captureLiveSelectionWithin(last);
          nextBody.insertBefore(last, nextBody.firstChild);
          restoreLiveSelection(selectionSnapshot);
        } else {
          // An indivisible object must not create an endless chain of blank
          // pages. Keep it on this sheet and expose the overflow in diagnostics.
          break;
        }
      } else if (last.tagName === 'UL' || last.tagName === 'OL') {
        if (last.children.length > 1) {
          moveLastListItem(last, nextBody);
        } else if (last.lastElementChild && splitOversizedBlock(last.lastElementChild, body, nextBody)) {
          // A single long list item was split into a continuation list.
        } else if (body.children.length > 1) {
          const selectionSnapshot = captureLiveSelectionWithin(last);
          nextBody.insertBefore(last, nextBody.firstChild);
          restoreLiveSelection(selectionSnapshot);
        } else {
          break;
        }
      } else if (splitOversizedBlock(last, body, nextBody)) {
        // Text blocks are split at the actual page boundary even when the page
        // already contains earlier paragraphs. Moving the entire final
        // paragraph whenever there is more than one child creates large blank
        // areas and makes the caret appear to jump to a later sheet too early.
      } else if (body.children.length > 1) {
        // An indivisible paragraph/object that cannot be split at the current
        // boundary is moved as a whole; the next page will then continue it.
        const selectionSnapshot = captureLiveSelectionWithin(last);
        nextBody.insertBefore(last, nextBody.firstChild);
        restoreLiveSelection(selectionSnapshot);
      } else {
        // Keep an indivisible oversized object on this page rather than
        // moving it to one fresh page after another without progress.
        break;
      }
      cleanPlaceholder(body); cleanPlaceholder(nextBody);
      moved++;
      if (!body.children.length) body.appendChild(emptyParagraph());
    }
    return moved;
  }
  function tryPullNextBlock(body, nextBody) {
    // Never pull the next page's empty caret placeholder: doing so would
    // recreate it during cleanup and make the MutationObserver loop forever.
    if (!hasRealContent(nextBody)) return false;
    cleanPlaceholder(nextBody);
    const first = nextBody.firstElementChild;
    if (!first) return false;
    if (first.tagName === 'UL' || first.tagName === 'OL') {
      const existing = body.lastElementChild;
      if (existing && existing.tagName === first.tagName) {
        const item = first.firstElementChild;
        if (!item) return false;
        // Measure with a detached clone first. Moving the live item and then
        // rolling it back can make Chromium collapse a caret inside that item.
        const probe = item.cloneNode(true);
        existing.appendChild(probe);
        const fits = bodyFits(body);
        probe.remove();
        if (!fits) return false;
        const selectionSnapshot = captureLiveSelectionWithin(item);
        existing.appendChild(item);
        if (!first.children.length) first.remove();
        if (first.tagName === 'OL') first.start = orderedListStart(first) + 1;
        restoreLiveSelection(selectionSnapshot);
        return true;
      }
    }
    // Do not move a live editable block just to discover that it does not fit.
    // A speculative move/rollback can detach a selection endpoint and send the
    // caret to the top of the contenteditable page in Chromium.
    const probe = first.cloneNode(true);
    body.appendChild(probe);
    const fits = bodyFits(body);
    probe.remove();
    if (!fits) return false;
    const selectionSnapshot = captureLiveSelectionWithin(first);
    body.appendChild(first);
    restoreLiveSelection(selectionSnapshot);
    return true;
  }
  function pullUnderflow() {
    const pages = Array.from(stack.children).filter(el => el.classList.contains('ww-page'));
    for (let i = 0; i < pages.length - 1; i++) {
      // A deliberately inserted page is a hard page break in both directions.
      if (pages[i].dataset.wwKeepEmpty === '1' ||
          pages[i + 1].dataset.wwKeepEmpty === '1') continue;
      const body = pages[i].querySelector('.ww-page-content');
      const nextBody = pages[i + 1].querySelector('.ww-page-content');
      let guard = 0;
      while (guard++ < 300 && bodyFits(body) && tryPullNextBlock(body, nextBody)) {}
      cleanPlaceholder(body); cleanPlaceholder(nextBody);
    }
  }
  function updatePageCount() {
    const count = bodies().length;
    stack.dataset.pageCount = String(count);
    if (count !== lastPageCount) {
      lastPageCount = count;
      if (bridge) bridge.reportPageCount(count);
    }
  }
  function paginate() {
    if (isPaginating || isLoading) return;
    isPaginating = true;
    try {
      // Process the live page collection, not a snapshot: pushing overflow
      // creates a new page which may itself need to be split several times.
      let page = stack.firstElementChild;
      let guard = 0;
      while (page && guard++ < 1000) {
        const current = page;
        pushOverflow(current);
        page = current.nextElementSibling;
      }
      pullUnderflow();
      // Underflow pulls are only accepted when the previous sheet still fits.
      // A final forward pass makes sure no page was left overflowing.
      page = stack.firstElementChild;
      guard = 0;
      while (page && guard++ < 1000) {
        const current = page;
        pushOverflow(current);
        page = current.nextElementSibling;
      }
      removeEmptyPages();
      bodies().forEach(cleanPlaceholder);
      updateEmptyPlaceholders();
      updatePageCount();
    } finally {
      isPaginating = false;
    }
  }
  function schedulePaginate() {
    if (isLoading || isPaginating || paginateQueued) return;
    paginateQueued = true;
    if (paginationRaf) cancelAnimationFrame(paginationRaf);
    paginationRaf = requestAnimationFrame(() => {
      paginationRaf = 0; paginateQueued = false; paginate();
    });
  }
  function saveSelection() {
    const selection = window.getSelection();
    if (!selection || !selection.rangeCount) return;
    const range = selection.getRangeAt(0);
    // Never overwrite the last editor caret with a browser-level empty range
    // produced when focus moves to a native Qt toolbar/dialog.
    if (range && stack.contains(range.commonAncestorContainer)) savedRange = range.cloneRange();
  }
  function restoreSelection() {
    if (!savedRange || !savedRange.startContainer.isConnected || !savedRange.endContainer.isConnected ||
        !stack.contains(savedRange.commonAncestorContainer)) return false;
    const selection = window.getSelection();
    try { selection.removeAllRanges(); selection.addRange(savedRange); return true; }
    catch (_) { return false; }
  }
  function focusEditorAndRestoreSelection() {
    try { stack.focus({preventScroll:true}); } catch (_) { stack.focus(); }
    return restoreSelection();
  }
  function reportFormattingState(resetWhenNoSelection = false) {
    if (!bridge) return;
    const selection = window.getSelection();
    const inside = !!(selection && selection.rangeCount &&
      stack.contains(selection.getRangeAt(0).commonAncestorContainer));
    if (!inside) {
      if (resetWhenNoSelection) bridge.reportFormattingState(false, false, false);
      return;
    }
    try {
      bridge.reportFormattingState(
        !!document.queryCommandState('bold'),
        !!document.queryCommandState('italic'),
        !!document.queryCommandState('underline')
      );
    } catch (_) {}
  }
  function getSelectionRange() {
    const selection = window.getSelection();
    if (selection && selection.rangeCount && stack.contains(selection.getRangeAt(0).commonAncestorContainer))
      return selection.getRangeAt(0);
    restoreSelection();
    return window.getSelection().rangeCount ? window.getSelection().getRangeAt(0) : null;
  }
  function safeText(value) { return String(value == null ? '' : value); }
  function notifyEdited() {
    if (bridge) bridge.notifyContentChanged();
  }

  function insertWorldObjectLink(objectId, title, range, metadata = {}) {
    const id = parseInt(objectId, 10);
    if (!Number.isFinite(id) || id <= 0 || !range) return false;
    const body = contentBody(range.startContainer);
    if (!body) return false;
    if (range.startContainer === body || !body.contains(range.startContainer)) {
      const paragraph = emptyParagraph();
      const reference = range.startContainer === body
        ? (body.childNodes[range.startOffset] || null) : null;
      body.insertBefore(paragraph, reference);
      range.setStart(paragraph, 0);
      range.collapse(true);
    }
    if (!body.contains(range.startContainer)) return false;
    const link = document.createElement('a');
    link.href = 'writerworld-object://' + id;
    link.dataset.writerWorldObject = String(id);
    link.textContent = safeText(title).trim() || 'Объект мира';
    link.dataset.wwCategory = safeText(metadata && metadata.category).trim() || 'Мир';
    link.dataset.wwDescription = safeText(metadata && metadata.description).trim();
    link.classList.add('ww-world-object-link');
    // A native title tooltip is deliberately not used: it is visually
    // inconsistent with the app and cannot show the object's description.
    link.removeAttribute('title');
    range.deleteContents();
    range.insertNode(link);
    const after = document.createRange();
    after.setStartAfter(link); after.collapse(true);
    const selection = window.getSelection();
    selection.removeAllRanges(); selection.addRange(after);
    saveSelection(); schedulePaginate(); notifyEdited();
    return true;
  }

  window.wwLoadContent = function(content) {
    hideWorldPreview();
    isLoading = true;
    try {
      while (stack.firstChild) stack.removeChild(stack.firstChild);
      let currentPage = createPage();
      let target = currentPage.querySelector('.ww-page-content');
      target.innerHTML = '';
      const parsed = new DOMParser().parseFromString(safeText(content), 'text/html');
      const saved = parsed.querySelector('[data-writer-world-content="1"]');
      const oldPages = parsed.querySelectorAll('.ww-page-content');
      let sourceNodes = [];
      if (saved) sourceNodes = Array.from(saved.childNodes);
      else if (oldPages.length) sourceNodes = Array.from(oldPages).flatMap(el => Array.from(el.childNodes));
      else sourceNodes = Array.from(parsed.body.childNodes);
      const blockTags = new Set([
        'P','DIV','H1','H2','H3','H4','H5','H6','BLOCKQUOTE','UL','OL',
        'TABLE','HR','PRE','SECTION','ARTICLE'
      ]);
      for (const original of sourceNodes) {
        if (original.nodeType === Node.ELEMENT_NODE && ['SCRIPT','STYLE','META','LINK'].includes(original.tagName)) continue;
        if (original.nodeType === Node.TEXT_NODE && !original.textContent.trim()) continue;
        const clone = document.importNode(original, true);
        if (clone.nodeType === Node.ELEMENT_NODE &&
            clone.matches('div[data-ww-manual-page-break="1"],div[data-ww-page-break-after-manual="1"]')) {
          currentPage = createPage(currentPage);
          if (clone.hasAttribute('data-ww-manual-page-break'))
            currentPage.dataset.wwKeepEmpty = '1';
          target = currentPage.querySelector('.ww-page-content');
          continue;
        }
        if (clone.nodeType === Node.ELEMENT_NODE) {
          clone.querySelectorAll('script,iframe,object,embed').forEach(el => el.remove());
          [clone, ...clone.querySelectorAll('*')].forEach(el => {
            Array.from(el.attributes || []).forEach(attr => {
              if (/^on/i.test(attr.name)) el.removeAttribute(attr.name);
              if (attr.name === 'contenteditable') el.removeAttribute(attr.name);
            });
          });
        }
        // QTextEdit and some HTML exporters store inline nodes/text directly
        // under body. Wrap them as paragraphs so every root child participates
        // in page flow and can be moved/split deterministically.
        if (clone.nodeType === Node.TEXT_NODE ||
            (clone.nodeType === Node.ELEMENT_NODE && !blockTags.has(clone.tagName))) {
          const paragraph = document.createElement('p');
          paragraph.appendChild(clone);
          target.appendChild(paragraph);
        } else {
          target.appendChild(clone);
        }
      }
      if (!target.childNodes.length) target.appendChild(emptyParagraph());
    } finally {
      isLoading = false;
    }
    paginate();
    updateEmptyPlaceholders();
    savedRange = null;
  };
  window.wwGetContent = function() {
    const content = document.createElement('div');
    content.dataset.writerWorldContent = '1';
    const pages = Array.from(stack.querySelectorAll(':scope > .ww-page'));
    pages.forEach((page, index) => {
      const isManualPage = page.dataset.wwKeepEmpty === '1';
      const previousIsManualPage = index > 0 &&
        pages[index - 1].dataset.wwKeepEmpty === '1';
      if (isManualPage || previousIsManualPage) {
        const marker = document.createElement('div');
        if (isManualPage) marker.dataset.wwManualPageBreak = '1';
        else marker.dataset.wwPageBreakAfterManual = '1';
        content.appendChild(marker);
      }
      const body = page.querySelector('.ww-page-content');
      for (const child of Array.from(body.childNodes)) content.appendChild(child.cloneNode(true));
    });
    return content.outerHTML;
  };
  window.wwAddEmptyPage = function() {
    const reference = contextMenuTargetPage && contextMenuTargetPage.isConnected
      ? contextMenuTargetPage : stack.lastElementChild;
    if (!reference) return false;
    const page = createPage(reference);
    page.dataset.wwKeepEmpty = '1';
    const body = page.querySelector('.ww-page-content');
    const paragraph = body.querySelector('p') || emptyParagraph();
    if (!paragraph.parentNode) body.appendChild(paragraph);
    try { stack.focus({preventScroll:true}); } catch (_) { stack.focus(); }
    const range = document.createRange();
    range.selectNodeContents(paragraph);
    range.collapse(true);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    saveSelection();
    contextMenuTargetPage = page;
    schedulePaginate();
    notifyEdited();
    page.scrollIntoView({block:'center', behavior:'auto'});
    return true;
  };
  window.wwGetPageCount = () => bodies().length;
  window.wwGetDiagnostics = function() {
    const pages = Array.from(stack.querySelectorAll(':scope > .ww-page'));
    const pageData = pages.map((page, index) => {
      const body = page.querySelector('.ww-page-content');
      const rect = page.getBoundingClientRect();
      const bodyRect = body.getBoundingClientRect();
      return {
        index: index + 1,
        width: Math.round(rect.width), height: Math.round(rect.height),
        top: Math.round(rect.top + window.scrollY),
        contentHeight: Math.round(bodyRect.height),
        contentScrollHeight: Math.round(body.scrollHeight),
        overflow: body.scrollHeight > body.clientHeight + 1,
        characters: body.textContent.length
      };
    });
    const actualGap = pages.length > 1
      ? Math.round(pages[1].getBoundingClientRect().top - pages[0].getBoundingClientRect().bottom)
      : GAP;
    return {
      pageCount: pages.length,
      pageWidth: pages.length ? Math.round(pages[0].getBoundingClientRect().width) : 0,
      pageHeight: pages.length ? Math.round(pages[0].getBoundingClientRect().height) : 0,
      expectedGap: GAP, actualGap,
      overflowPages: pageData.filter(page => page.overflow).length,
      characterCount: pageData.reduce((sum, page) => sum + page.characters, 0),
      pages: pageData
    };
  };
  window.wwSetInlineFormat = function(command, enabled) {
    if (!['bold', 'italic', 'underline'].includes(command)) return false;
    if (!focusEditorAndRestoreSelection()) return false;
    document.execCommand('styleWithCSS', false, true);
    const desired = !!enabled;
    const current = !!document.queryCommandState(command);
    let succeeded = true;
    // Use the toolbar's intended state rather than blindly toggling. This
    // keeps the button and actual selected text in sync after focus changes.
    if (current !== desired) succeeded = document.execCommand(command, false, null);
    saveSelection(); reportFormattingState(); schedulePaginate();
    if (succeeded) notifyEdited();
    return !!succeeded;
  };
  window.wwReportFormattingState = () => reportFormattingState(true);
  window.wwCommand = function(command, value = null) {
    focusEditorAndRestoreSelection();
    document.execCommand('styleWithCSS', false, true);
    const succeeded = document.execCommand(command, false, value);
    saveSelection(); reportFormattingState(); schedulePaginate();
    if (succeeded) notifyEdited();
  };
  function restoreContextMenuRange() {
    if (!contextMenuRange || !contextMenuRange.startContainer.isConnected ||
        !contextMenuRange.endContainer.isConnected || !stack.contains(contextMenuRange.startContainer) ||
        !stack.contains(contextMenuRange.endContainer)) return false;
    const selection = window.getSelection();
    try {
      selection.removeAllRanges();
      selection.addRange(contextMenuRange.cloneRange());
      stack.focus();
      return true;
    } catch (_) { return false; }
  }
  window.wwApplyContextMenuCommand = function(command, value = null) {
    if (!restoreContextMenuRange()) focusEditorAndRestoreSelection();
    document.execCommand('styleWithCSS', false, true);
    let succeeded = false;
    if (command === 'delete') {
      succeeded = document.execCommand('delete', false, null);
    } else if (command === 'fontSizePt') {
      const points = Math.max(6, Math.min(96, Number(value) || 12));
      succeeded = document.execCommand('fontSize', false, '7');
      // Chromium represents execCommand fontSize as <font size="7">.
      // Convert only those editor nodes to an explicit point size.
      stack.querySelectorAll('font[size="7"]').forEach(font => {
        const span = document.createElement('span');
        span.style.fontSize = points + 'pt';
        while (font.firstChild) span.appendChild(font.firstChild);
        font.replaceWith(span);
      });
    } else if (command === 'fontName') {
      succeeded = document.execCommand('fontName', false, String(value || 'Arial'));
    } else if (command === 'foreColor') {
      succeeded = document.execCommand('foreColor', false, String(value || '#202833'));
    } else if (command === 'justifyLeft' || command === 'justifyCenter' ||
               command === 'justifyRight' || command === 'justifyFull') {
      succeeded = document.execCommand(command, false, null);
    } else if (['bold', 'italic', 'underline'].includes(command)) {
      succeeded = document.execCommand(command, false, null);
    }
    const selection = window.getSelection();
    if (selection && selection.rangeCount) contextMenuRange = selection.getRangeAt(0).cloneRange();
    saveSelection(); reportFormattingState(); schedulePaginate();
    if (succeeded || command === 'delete') notifyEdited();
    return !!succeeded;
  };
  window.wwSetList = function(kind, style, start = 1) {
    focusEditorAndRestoreSelection();
    const ordered = kind === 'ordered';
    document.execCommand(ordered ? 'insertOrderedList' : 'insertUnorderedList', false, null);
    const selection = window.getSelection();
    const node = selection && selection.anchorNode ? selection.anchorNode : null;
    const block = node && (node.nodeType === 1 ? node : node.parentElement);
    const list = block ? block.closest(ordered ? 'ol' : 'ul') : null;
    if (list) {
      list.style.listStyleType = style || (ordered ? 'decimal' : 'disc');
      if (ordered) list.start = Math.max(1, parseInt(start, 10) || 1);
    }
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwInsertLink = function(url, text) {
    focusEditorAndRestoreSelection();
    const range = getSelectionRange();
    if (!range) return;
    const link = document.createElement('a');
    link.href = safeText(url).trim();
    link.textContent = text && String(text).trim() ? String(text) : link.href;
    range.deleteContents(); range.insertNode(link);
    const after = document.createRange(); after.setStartAfter(link); after.collapse(true);
    const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(after);
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwInsertImage = function(src, alt = '') {
    focusEditorAndRestoreSelection();
    const range = getSelectionRange();
    if (!range) return;
    const image = document.createElement('img'); image.src = safeText(src); image.alt = safeText(alt);
    range.deleteContents(); range.insertNode(image);
    const after = document.createRange(); after.setStartAfter(image); after.collapse(true);
    const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(after);
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwReplaceContextImage = function(src) {
    if (!contextImage || !contextImage.isConnected) return false;
    contextImage.src = safeText(src);
    contextImage = null;
    schedulePaginate(); notifyEdited();
    return true;
  };
  window.wwDeleteContextImage = function() {
    if (!contextImage || !contextImage.isConnected) return false;
    const image = contextImage;
    const parent = image.parentElement;
    image.remove();
    contextImage = null;
    if (parent && parent.matches('p') && !parent.textContent.trim() &&
        !parent.querySelector('img,table,ul,ol')) parent.innerHTML = '<br>';
    if (parent && parent.isConnected) {
      const range = document.createRange();
      range.selectNodeContents(parent); range.collapse(false);
      const selection = window.getSelection();
      selection.removeAllRanges(); selection.addRange(range);
      saveSelection();
    }
    updateEmptyPlaceholders(); schedulePaginate(); notifyEdited();
    return true;
  };
  window.wwInsertTable = function(rows, columns) {
    focusEditorAndRestoreSelection();
    const table = document.createElement('table');
    for (let r = 0; r < rows; r++) {
      const tr = document.createElement('tr');
      for (let c = 0; c < columns; c++) { const td = document.createElement('td'); td.appendChild(document.createElement('br')); tr.appendChild(td); }
      table.appendChild(tr);
    }
    const range = getSelectionRange();
    if (!range) return;
    range.deleteContents(); range.insertNode(table);
    const after = document.createRange(); after.setStart(table.rows[0].cells[0], 0); after.collapse(true);
    const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(after);
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwSetFontSize = function(points) {
    focusEditorAndRestoreSelection();
    const size = Math.max(6, Math.min(96, Number(points) || 12));
    document.execCommand('styleWithCSS', false, true);
    document.execCommand('fontSize', false, '7');
    stack.querySelectorAll('font[size="7"]').forEach(font => {
      const span = document.createElement('span'); span.style.fontSize = size + 'pt';
      while (font.firstChild) span.appendChild(font.firstChild);
      font.replaceWith(span);
    });
    stack.querySelectorAll('span[style*="font-size: xx-large"]').forEach(span => span.style.fontSize = size + 'pt');
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwApplyParagraphStyle = function(style) {
    focusEditorAndRestoreSelection();
    const tags = {normal:'p', heading1:'h1', heading2:'h2', heading3:'h3', quote:'blockquote'};
    document.execCommand('formatBlock', false, '<' + (tags[style] || 'p') + '>');
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwInsertPageLink = function(pageId, title, description = '') {
    focusEditorAndRestoreSelection();
    const range = getSelectionRange(); if (!range) return;
    const link = document.createElement('a');
    link.href = 'writerworld-page://' + parseInt(pageId, 10);
    link.dataset.writerWorldPage = String(parseInt(pageId, 10));
    link.dataset.wwCategory = 'Страница';
    link.dataset.wwDescription = safeText(description).trim();
    link.textContent = safeText(title);
    range.deleteContents(); range.insertNode(link);
    const after = document.createRange(); after.setStartAfter(link); after.collapse(true);
    const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(after);
    saveSelection(); schedulePaginate(); notifyEdited();
  };
  window.wwInsertWorldObjectLinkAt = function(objectId, title, metadata, x, y) {
    let range = null;
    const px = Number(x), py = Number(y);
    if (Number.isFinite(px) && Number.isFinite(py)) {
      if (document.caretRangeFromPoint) {
        range = document.caretRangeFromPoint(px, py);
      } else if (document.caretPositionFromPoint) {
        const position = document.caretPositionFromPoint(px, py);
        if (position) {
          range = document.createRange();
          range.setStart(position.offsetNode, position.offset);
          range.collapse(true);
        }
      }
    }
    if (range && !stack.contains(range.startContainer)) range = null;
    if (!range) {
      restoreSelection();
      range = getSelectionRange();
    } else {
      const selection = window.getSelection();
      selection.removeAllRanges(); selection.addRange(range);
    }
    return insertWorldObjectLink(objectId, title, range, metadata || {});
  };
  document.addEventListener('selectionchange', () => { saveSelection(); reportFormattingState(); });
  stack.addEventListener('mousedown', saveSelection);
  stack.addEventListener('keyup', reportFormattingState);
  stack.addEventListener('mouseup', reportFormattingState);
  stack.addEventListener('input', () => {
    updateEmptyPlaceholders(); schedulePaginate(); saveSelection(); notifyEdited();
  });
  stack.addEventListener('paste', () => setTimeout(() => { schedulePaginate(); notifyEdited(); }, 0));
  stack.addEventListener('drop', () => setTimeout(() => { schedulePaginate(); notifyEdited(); }, 0));
  stack.addEventListener('compositionend', () => {
    setTimeout(() => { schedulePaginate(); saveSelection(); notifyEdited(); }, 0);
  });
  // External/local image resources load asynchronously after DOM insertion.
  // Their final dimensions can change overflow, so paginate once the resource
  // has settled rather than relying on the initial zero-size placeholder.
  document.addEventListener('load', event => {
    if (event.target && event.target.tagName === 'IMG' && stack.contains(event.target))
      schedulePaginate();
  }, true);
  stack.addEventListener('click', event => {
    const objectLink = event.target.closest('a[data-writer-world-object],a[href^="writerworld-object://"]');
    if (objectLink) {
      event.preventDefault();
      const objectId = parseInt(
        objectLink.dataset.writerWorldObject || objectLink.getAttribute('href').split('//')[1], 10
      );
      if (bridge && Number.isFinite(objectId)) bridge.requestOpenWorldObject(objectId);
      return;
    }
    const link = event.target.closest('a[data-writer-world-page],a[href^="writerworld-page://"]');
    if (!link) return;
    event.preventDefault();
    const pageId = parseInt(link.dataset.writerWorldPage || link.getAttribute('href').split('//')[1], 10);
    if (bridge && Number.isFinite(pageId)) bridge.requestOpenPage(pageId);
  });
  function linkFromTarget(target, selector) {
    const element = target && target.nodeType === Node.ELEMENT_NODE
      ? target : (target ? target.parentElement : null);
    return element ? element.closest(selector) : null;
  }
  function previewableLinkFromTarget(target) {
    return linkFromTarget(
      target,
      'a[data-writer-world-object],a[data-writer-world-page],a[href^="writerworld-object://"],a[href^="writerworld-page://"]'
    );
  }
  function ensureWorldPreview() {
    if (worldPreviewElement) return worldPreviewElement;
    worldPreviewElement = document.createElement('div');
    worldPreviewElement.id = 'ww-world-link-preview';
    worldPreviewElement.setAttribute('role', 'tooltip');
    document.body.appendChild(worldPreviewElement);
    return worldPreviewElement;
  }
  function positionWorldPreview(clientX, clientY) {
    if (!worldPreviewElement || worldPreviewElement.style.display !== 'block') return;
    const margin = 12;
    const rect = worldPreviewElement.getBoundingClientRect();
    let left = clientX + 16;
    let top = clientY + 18;
    if (left + rect.width > window.innerWidth - margin)
      left = Math.max(margin, clientX - rect.width - 16);
    if (top + rect.height > window.innerHeight - margin)
      top = Math.max(margin, clientY - rect.height - 18);
    worldPreviewElement.style.left = `${left}px`;
    worldPreviewElement.style.top = `${top}px`;
  }
  function showWorldPreview(link, clientX, clientY) {
    if (!link || !stack.contains(link)) return;
    const isPage = link.matches('a[data-writer-world-page],a[href^="writerworld-page://"]');
    const preview = ensureWorldPreview();
    preview.replaceChildren();
    const category = document.createElement('div');
    category.className = 'ww-preview-category';
    category.textContent = isPage ? 'СТРАНИЦА' : (link.dataset.wwCategory || 'Мир');
    const title = document.createElement('div');
    title.className = 'ww-preview-title';
    title.textContent = link.textContent || (isPage ? 'Страница' : 'Объект мира');
    const description = document.createElement('p');
    description.className = 'ww-preview-description';
    const rawDescription = link.dataset.wwDescription ||
      (isPage ? 'Предпросмотр недоступен для этой старой ссылки. Перетащите страницу из меню «Страницы» заново.' : 'Описание пока не добавлено.');
    description.textContent = rawDescription.length > 420
      ? rawDescription.slice(0, 417) + '…' : rawDescription;
    const hint = document.createElement('div');
    hint.className = 'ww-preview-hint';
    hint.textContent = isPage
      ? 'Нажмите, чтобы открыть страницу в редакторе'
      : 'Нажмите, чтобы открыть объект в разделе «Мир»';
    preview.append(category, title, description, hint);
    preview.style.display = 'block';
    positionWorldPreview(clientX, clientY);
  }
  function hideWorldPreview() {
    if (worldPreviewTimer) window.clearTimeout(worldPreviewTimer);
    worldPreviewTimer = 0;
    activeWorldPreviewLink = null;
    if (worldPreviewElement) worldPreviewElement.style.display = 'none';
  }
  stack.addEventListener('pointerover', event => {
    const link = previewableLinkFromTarget(event.target);
    if (!link || (event.relatedTarget && link.contains(event.relatedTarget))) return;
    if (worldPreviewTimer) window.clearTimeout(worldPreviewTimer);
    activeWorldPreviewLink = link;
    const x = event.clientX, y = event.clientY;
    worldPreviewTimer = window.setTimeout(() => {
      if (activeWorldPreviewLink === link) showWorldPreview(link, x, y);
    }, 360);
  });
  stack.addEventListener('pointermove', event => {
    if (activeWorldPreviewLink && worldPreviewElement &&
        worldPreviewElement.style.display === 'block')
      positionWorldPreview(event.clientX, event.clientY);
  });
  stack.addEventListener('pointerout', event => {
    const link = previewableLinkFromTarget(event.target);
    if (!link || (event.relatedTarget && link.contains(event.relatedTarget))) return;
    if (link === activeWorldPreviewLink) hideWorldPreview();
  });
  document.addEventListener('contextmenu', event => {
    const target = event.target && event.target.nodeType === Node.ELEMENT_NODE
      ? event.target : (event.target ? event.target.parentElement : null);
    const image = target && target.closest ? target.closest('.ww-page-content img') : null;
    if (image) {
      event.preventDefault();
      event.stopPropagation();
      contextImage = image;
      contextMenuRange = null;
      const source = image.getAttribute('src') || image.currentSrc || image.src || '';
      if (bridge) bridge.requestImageContextMenu(String(source));
      return;
    }
    // Include the complete paper sheet, not only the editable text box. A
    // right-click in the page margins still opens the document menu and puts
    // the caret at the nearest editable edge.
    const page = target && target.closest ? target.closest('.ww-page') : null;
    const body = page ? page.querySelector('.ww-page-content') : null;
    if (!body) return;
    contextMenuTargetPage = page;
    event.preventDefault();
    event.stopPropagation();
    const selection = window.getSelection();
    let range = null;
    if (selection && selection.rangeCount && !selection.isCollapsed) {
      const selectedRange = selection.getRangeAt(0);
      try {
        if (selectedRange.intersectsNode(event.target)) range = selectedRange.cloneRange();
      } catch (_) {}
    }
    if (!range) {
      const bodyRect = body.getBoundingClientRect();
      const safeX = Math.max(bodyRect.left + 1, Math.min(bodyRect.right - 1, event.clientX));
      const safeY = Math.max(bodyRect.top + 1, Math.min(bodyRect.bottom - 1, event.clientY));
      if (document.caretRangeFromPoint) {
        range = document.caretRangeFromPoint(safeX, safeY);
      } else if (document.caretPositionFromPoint) {
        const point = document.caretPositionFromPoint(safeX, safeY);
        if (point) {
          range = document.createRange();
          range.setStart(point.offsetNode, point.offset);
          range.collapse(true);
        }
      }
      if (!range) {
        range = document.createRange();
        range.selectNodeContents(body);
        range.collapse(false);
      }
    }
    if (range && body.contains(range.startContainer) && body.contains(range.endContainer)) {
      contextMenuRange = range.cloneRange();
      contextMenuHasSelection = !range.collapsed && !!range.toString().trim();
      const selectionForMenu = window.getSelection();
      selectionForMenu.removeAllRanges();
      selectionForMenu.addRange(range.cloneRange());
      saveSelection();
      if (bridge) bridge.requestEditorContextMenu(contextMenuHasSelection);
    }
  }, true);
  window.addEventListener('scroll', hideWorldPreview, {passive:true});
  window.addEventListener('resize', schedulePaginate, {passive:true});
  document.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
      event.preventDefault(); if (bridge) bridge.notifyContentChanged();
    }
    if (event.key === 'Enter' || event.key === 'Backspace' || event.key === 'Delete')
      setTimeout(schedulePaginate, 0);
  }, true);
  if (window.qt && window.qt.webChannelTransport) {
    new QWebChannel(qt.webChannelTransport, channel => {
      bridge = channel.objects.writerBridge;
      if (bridge) bridge.reportPageCount(bodies().length);
    });
  }
  window.wwSchedulePaginate = schedulePaginate;
})();
</script>
</body>
</html>'''


class EditorBridge(QObject):
    contentChanged = Signal()
    pageOpened = Signal(int)
    worldObjectOpened = Signal(int)
    pageCountChanged = Signal(int)
    formattingStateChanged = Signal(bool, bool, bool)
    imageContextMenuRequested = Signal(str)
    editorContextMenuRequested = Signal(bool)

    @Slot()
    def notifyContentChanged(self) -> None:
        self.contentChanged.emit()

    @Slot(int)
    def requestOpenPage(self, page_id: int) -> None:
        self.pageOpened.emit(int(page_id))

    @Slot(int)
    def requestOpenWorldObject(self, object_id: int) -> None:
        self.worldObjectOpened.emit(int(object_id))

    @Slot(int)
    def reportPageCount(self, count: int) -> None:
        self.pageCountChanged.emit(int(count))

    @Slot(bool, bool, bool)
    def reportFormattingState(self, bold: bool, italic: bool, underline: bool) -> None:
        self.formattingStateChanged.emit(bool(bold), bool(italic), bool(underline))

    @Slot(str)
    def requestImageContextMenu(self, source: str) -> None:
        self.imageContextMenuRequested.emit(str(source or ""))

    @Slot(bool)
    def requestEditorContextMenu(self, has_selection: bool) -> None:
        self.editorContextMenuRequested.emit(bool(has_selection))


class PagedWebEngineView(QWebEngineView):
    """Single editing host containing independently laid-out A4 pages."""

    def __init__(self, db, page_open_requested: Signal, parent=None):
        super().__init__(parent)
        self.db = db
        self.page_open_requested = page_open_requested
        self.setObjectName("pagedHtmlEditorView")
        self.setAcceptDrops(True)
        # Context menus are requested by the DOM bridge so selection/caret
        # information is captured before a native QMenu steals focus.
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.refresh_theme()
        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, False)

    def refresh_theme(self) -> None:
        """Theme the complete editor canvas while keeping A4 paper readable."""
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        dark = bool(app.property("writerWorldDarkTheme")) if app else False
        if dark:
            canvas = "#20252B"
            paper_edge = "#687482"
            selection = "#53677D"
            scrollbar_track = "#272C33"
            scrollbar_thumb = "#596371"
            scrollbar_hover = "#788494"
        else:
            canvas = "#E5E5E5"
            paper_edge = "#B8B8B8"
            selection = "#D5D5D5"
            scrollbar_track = "#D9D9D9"
            scrollbar_thumb = "#ADADAD"
            scrollbar_hover = "#858585"
        self.setStyleSheet(
            f"QWebEngineView#pagedHtmlEditorView {{ border: none; background: {canvas}; }}"
        )
        self.page().setBackgroundColor(QColor(canvas))
        from ..theme import current_accent_color
        values = {
            "--workspace": canvas,
            "--paper-edge": paper_edge,
            "--ww-accent": current_accent_color().name(),
            "--selection": selection,
            "--scrollbar-track": scrollbar_track,
            "--scrollbar-thumb": scrollbar_thumb,
            "--scrollbar-thumb-hover": scrollbar_hover,
        }
        assignments = ";".join(
            f"root.style.setProperty({json.dumps(name)}, {json.dumps(value)})"
            for name, value in values.items()
        )
        self.page().runJavaScript(
            f"(() => {{ const root = document.documentElement; {assignments}; }})();"
        )
        self.update()

    def show_editor_context_menu(self, has_selection: bool) -> None:
        """Show a categorized word-processor menu using the DOM-captured range."""
        menu = QMenu(self)

        add_empty_page_action = menu.addAction("Добавить пустую страницу")
        menu.addSeparator()

        history = menu.addMenu("История изменений")
        undo_action = history.addAction("Отменить")
        undo_action.setShortcut("Ctrl+Z")
        redo_action = history.addAction("Повторить")
        redo_action.setShortcut("Ctrl+Y")
        menu.addSeparator()

        clipboard = menu.addMenu("Буфер обмена")
        cut_action = clipboard.addAction("Вырезать")
        copy_action = clipboard.addAction("Копировать")
        paste_action = clipboard.addAction("Вставить")
        clipboard.addSeparator()
        select_all_action = clipboard.addAction("Выделить всё")
        cut_action.setEnabled(bool(has_selection))
        copy_action.setEnabled(bool(has_selection))

        formatting = menu.addMenu("Форматирование")
        bold_action = formatting.addAction("Полужирный")
        bold_action.setShortcut("Ctrl+B")
        italic_action = formatting.addAction("Курсив")
        italic_action.setShortcut("Ctrl+I")
        underline_action = formatting.addAction("Подчёркнутый")
        underline_action.setShortcut("Ctrl+U")

        font_menu = formatting.addMenu("Шрифт")
        font_actions = {}
        for family in ("Arial", "Calibri", "Segoe UI", "Georgia", "Times New Roman", "Verdana", "Consolas"):
            action = font_menu.addAction(family)
            font_actions[action] = family

        size_menu = formatting.addMenu("Размер шрифта")
        size_actions = {}
        for points in (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72):
            action = size_menu.addAction(f"{points} пт")
            size_actions[action] = points

        color_action = formatting.addAction("Цвет текста…")
        alignment_menu = formatting.addMenu("Выравнивание")
        alignment_actions = {}
        for label, icon_key, command in (
            ("По левому краю", "align_left", "justifyLeft"),
            ("По центру", "align_center", "justifyCenter"),
            ("По правому краю", "align_right", "justifyRight"),
            ("По ширине", "align_justify", "justifyFull"),
        ):
            action = alignment_menu.addAction(_alignment_menu_icon(icon_key), label)
            alignment_actions[action] = command

        delete_action = menu.addAction("Удалить")
        delete_action.setEnabled(bool(has_selection))
        chosen = menu.exec(QCursor.pos())
        if chosen is None:
            return

        web_actions = QWebEnginePage.WebAction
        if chosen == add_empty_page_action:
            self.page().runJavaScript("window.wwAddEmptyPage();")
        elif chosen == undo_action:
            self.page().triggerAction(web_actions.Undo)
        elif chosen == redo_action:
            self.page().triggerAction(web_actions.Redo)
        elif chosen == cut_action:
            self.page().triggerAction(web_actions.Cut)
        elif chosen == copy_action:
            self.page().triggerAction(web_actions.Copy)
        elif chosen == paste_action:
            self.page().triggerAction(web_actions.Paste)
        elif chosen == select_all_action:
            self.page().triggerAction(web_actions.SelectAll)
        elif chosen == bold_action:
            self.page().runJavaScript("window.wwApplyContextMenuCommand('bold');")
        elif chosen == italic_action:
            self.page().runJavaScript("window.wwApplyContextMenuCommand('italic');")
        elif chosen == underline_action:
            self.page().runJavaScript("window.wwApplyContextMenuCommand('underline');")
        elif chosen in font_actions:
            self.page().runJavaScript(
                f"window.wwApplyContextMenuCommand('fontName', {json.dumps(font_actions[chosen])});"
            )
        elif chosen in size_actions:
            self.page().runJavaScript(
                f"window.wwApplyContextMenuCommand('fontSizePt', {int(size_actions[chosen])});"
            )
        elif chosen == color_action:
            from .dialogs import StudioColorDialog
            app = QApplication.instance()
            initial = QColor(str(app.property("writerWorldTextColor") or "#25313E")) if app else QColor("#25313E")
            color = StudioColorDialog.get_color(initial, self, "Цвет текста")
            if color.isValid():
                self.page().runJavaScript(
                    f"window.wwApplyContextMenuCommand('foreColor', {json.dumps(color.name())});"
                )
        elif chosen in alignment_actions:
            command = alignment_actions[chosen]
            self.page().runJavaScript(
                f"window.wwApplyContextMenuCommand({json.dumps(command)});"
            )
        elif chosen == delete_action:
            self.page().runJavaScript("window.wwApplyContextMenuCommand('delete');")

    def show_image_context_menu(self, source: str) -> None:
        """Show the compact three-action menu for an image in the document."""
        from .dialogs import StudioFileDialog, StudioMessageDialog

        menu = QMenu(self)
        change_action = menu.addAction("Поменять изображение…")
        copy_action = menu.addAction("Скопировать путь")
        delete_action = menu.addAction("Удалить")
        chosen = menu.exec(QCursor.pos())
        if chosen is change_action:
            path, _ = StudioFileDialog.get_open_file_name(
                self, "Поменять изображение", "",
                "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)",
            )
            if not path:
                return
            try:
                stored_path = self.db.add_asset(path) if self.db else path
            except Exception as exc:
                StudioMessageDialog.warning(
                    self, "Не удалось заменить изображение", str(exc)
                )
                return
            self.page().runJavaScript(
                f"window.wwReplaceContextImage({json.dumps(str(stored_path), ensure_ascii=False)});"
            )
        elif chosen is copy_action:
            value = str(source or "").strip()
            url = QUrl(value)
            if url.isLocalFile():
                value = url.toLocalFile()
            elif not url.scheme() and value and self.db:
                value = str(self.db.resolve_asset_path(value))
            QApplication.clipboard().setText(value)
        elif chosen is delete_action:
            self.page().runJavaScript("window.wwDeleteContextImage();")

    @staticmethod
    def page_id_from_mime(mime) -> int | None:
        if not mime.hasFormat(PAGE_MIME_TYPE):
            return None
        if mime.hasFormat(PAGE_NODE_TYPE_MIME):
            node_type = bytes(mime.data(PAGE_NODE_TYPE_MIME)).decode("ascii", errors="ignore")
            if node_type != "page":
                return None
        try:
            return int(bytes(mime.data(PAGE_MIME_TYPE)).decode("ascii").strip())
        except (TypeError, ValueError, UnicodeDecodeError):
            return None

    def _valid_page_drop(self, event) -> tuple[int, dict] | None:
        page_id = self.page_id_from_mime(event.mimeData())
        if page_id is None or self.db is None:
            return None
        row = self.db.get_page(page_id)
        if not row or row.get("node_type") != "page":
            return None
        return page_id, row

    def _valid_world_object_drop(self, event) -> tuple[int, dict] | None:
        mime = event.mimeData()
        if not mime.hasFormat(WORLD_OBJECT_MIME_TYPE) or self.db is None:
            return None
        try:
            object_id = int(bytes(mime.data(WORLD_OBJECT_MIME_TYPE)).decode("ascii").strip())
        except (TypeError, ValueError, UnicodeDecodeError):
            return None
        if object_id <= 0:
            return None
        row = self.db.get_world_object(object_id)
        if not row:
            return None
        return object_id, row

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._valid_page_drop(event) or self._valid_world_object_drop(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if self._valid_page_drop(event) or self._valid_world_object_drop(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        item = self._valid_page_drop(event)
        if item:
            page_id, row = item
            title = json.dumps(str(row.get("title", "Страница")), ensure_ascii=False)
            description = json.dumps(_page_preview_text(str(row.get("content") or "")), ensure_ascii=False)
            self.page().runJavaScript(
                f"window.wwInsertPageLink({int(page_id)}, {title}, {description});"
            )
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        world_item = self._valid_world_object_drop(event)
        if not world_item:
            super().dropEvent(event)
            return
        object_id, row = world_item
        title = json.dumps(str(row.get("name", "Объект мира")), ensure_ascii=False)
        category = next(
            (item for item in self.db.list_categories()
             if int(item.get("id", 0)) == int(row.get("category_id") or 0)),
            None,
        )
        preview_metadata = {
            "category": str(category.get("name") or "Мир") if category else "Мир",
            "description": str(
                row.get("short_description") or row.get("description") or ""
            ).strip(),
        }
        metadata_json = json.dumps(preview_metadata, ensure_ascii=False)
        position = event.position()
        # QWebEngineView reports event positions in widget coordinates while
        # caretRangeFromPoint expects CSS viewport coordinates. Convert using
        # the editor's current document zoom so links land under the pointer.
        zoom = max(0.1, float(self.zoomFactor()))
        x = max(0.0, float(position.x()) / zoom)
        y = max(0.0, float(position.y()) / zoom)
        self.page().runJavaScript(
            f"window.wwInsertWorldObjectLinkAt({int(object_id)}, {title}, "
            f"{metadata_json}, {x:.2f}, {y:.2f});"
        )
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()


class PaginatedDocumentWidget(QWidget):
    """Qt host for a Chromium contenteditable document with real A4 sheet flow."""

    content_changed = Signal()
    formatting_state_changed = Signal(bool, bool, bool)
    page_open_requested = Signal(int)
    world_object_open_requested = Signal(int)
    page_count_changed = Signal(int)

    def __init__(self, db, page_id: int, initial_html: str = "", parent=None):
        super().__init__(parent)
        self.db = db
        self.page_id = int(page_id)
        self._ready = False
        self._save_in_flight = False
        self._save_again = False
        self._save_callbacks = []
        self._last_saved_html = initial_html or ""
        self.view = PagedWebEngineView(db, self.page_open_requested, self)
        self.text = self.view  # compatibility name used by the old editor host
        self.bridge = EditorBridge(self)
        self.channel = QWebChannel(self.view.page())
        self.channel.registerObject("writerBridge", self.bridge)
        self.view.page().setWebChannel(self.channel)
        self.bridge.contentChanged.connect(self.content_changed.emit)
        self.bridge.formattingStateChanged.connect(self.formatting_state_changed.emit)
        self.bridge.pageOpened.connect(self.page_open_requested.emit)
        self.bridge.worldObjectOpened.connect(self.world_object_open_requested.emit)
        self.bridge.pageCountChanged.connect(self.page_count_changed.emit)
        self.bridge.imageContextMenuRequested.connect(self.view.show_image_context_menu)
        self.bridge.editorContextMenuRequested.connect(self.view.show_editor_context_menu)
        self.view.loadFinished.connect(self._on_loaded)

        from PySide6.QtWidgets import QVBoxLayout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.view)

        self._initial_html = initial_html or ""
        base_url = QUrl.fromLocalFile(str(Path(db.path).parent.resolve()) + "/")
        self.view.setHtml(EDITOR_HTML, base_url)

    def _on_loaded(self, ok: bool) -> None:
        if not ok:
            self.content_changed.emit()
            return
        payload = json.dumps(self._initial_html, ensure_ascii=False)

        def loaded(_result=None) -> None:
            self._ready = True
            self.view.refresh_theme()
            self.run_js("window.wwReportFormattingState();")
            self.content_changed.emit()

        self.view.page().runJavaScript(f"window.wwLoadContent({payload}); window.wwGetPageCount();", loaded)

    def run_js(self, expression: str, callback=None) -> None:
        if not self._ready:
            if callback:
                callback(None)
            return
        # QWebEnginePage.runJavaScript has a callback overload whose PySide6
        # 6.12 type annotation is Callable[..., Any]. Passing Python None as an
        # explicit second argument makes Shiboken attempt an invalid
        # isinstance(None, Callable[..., Any]) check (and emits:
        # "FIXME qt_isinstance(None, collections.abc.Callable[...])").
        # When no callback is needed, use the one-argument overload instead.
        if callback is None:
            self.view.page().runJavaScript(expression)
        else:
            self.view.page().runJavaScript(expression, callback)

    def refresh_formatting_state(self) -> None:
        self.run_js("window.wwReportFormattingState();")

    def get_content(self, callback) -> None:
        self.run_js("window.wwGetContent()", callback)

    def save_content(self, callback=None) -> None:
        if callback:
            self._save_callbacks.append(callback)
        if self._save_in_flight:
            self._save_again = True
            return
        self._save_in_flight = True

        def complete(content) -> None:
            try:
                if isinstance(content, str) and self.db and self.db.get_page(self.page_id):
                    if content != self._last_saved_html:
                        self.db.update_page(self.page_id, content=content)
                        self._last_saved_html = content
            finally:
                self._save_in_flight = False
                if self._save_again:
                    self._save_again = False
                    # Coalesce all intervening requests into one latest DOM read.
                    self.save_content()
                    return
                callbacks, self._save_callbacks = self._save_callbacks, []
                for waiter in callbacks:
                    waiter()

        self.get_content(complete)

    def diagnostics(self, callback=None) -> None:
        self.run_js("window.wwGetDiagnostics()", callback)

    def refresh_theme(self) -> None:
        self.view.refresh_theme()

    def set_zoom(self, factor: float) -> None:
        self.view.setZoomFactor(max(0.35, min(1.25, float(factor))))

    def page_count(self, callback=None) -> None:
        self.run_js("window.wwGetPageCount()", callback)

    def apply_command(self, command: str, value: str | None = None) -> None:
        encoded = "null" if value is None else json.dumps(str(value), ensure_ascii=False)
        self.run_js(f"window.wwCommand({json.dumps(command)}, {encoded});")

    def apply_formatting_action(self, command: str, enabled: bool) -> None:
        if command not in {"bold", "italic", "underline"}:
            return
        self.run_js(
            f"window.wwSetInlineFormat({json.dumps(command)}, {str(bool(enabled)).lower()});"
        )

    def apply_option(self, name: str, value) -> None:
        if name == "font_family":
            self.apply_command("fontName", str(value))
        elif name == "font_size":
            self.run_js(f"window.wwSetFontSize({max(6, min(96, int(value)))});")
        elif name == "alignment":
            commands = {"left":"justifyLeft", "center":"justifyCenter", "right":"justifyRight", "justify":"justifyFull"}
            self.apply_command(commands.get(str(value), "justifyLeft"))
        elif name == "paragraph_style":
            self.run_js(f"window.wwApplyParagraphStyle({json.dumps(str(value))});")

    def apply_action(self, action: str, value: str | None = None) -> None:
        if action == "bold":
            self.apply_command("bold")
        elif action == "italic":
            self.apply_command("italic")
        elif action == "underline":
            self.apply_command("underline")
        elif action == "bullet" or action.startswith("bullet:"):
            style = action.partition(":")[2] or "disc"
            self.run_js(f"window.wwSetList('unordered', {json.dumps(style)});")
        elif action == "numbered" or action.startswith("numbered:"):
            kind = action.partition(":")[2] or "decimal"
            start = 1
            style = kind
            if kind.startswith("start:"):
                try: start = max(1, int(kind.split(":", 1)[1]))
                except ValueError: start = 1
                style = "decimal"
            self.run_js(f"window.wwSetList('ordered', {json.dumps(style)}, {start});")
        elif action == "link":
            self._insert_hyperlink_dialog()
        elif action == "image" and value:
            self.run_js(f"window.wwInsertImage({json.dumps(value, ensure_ascii=False)}, '');")
        elif action == "table":
            self.run_js("window.wwInsertTable(3, 3);")
        elif action == "text_color" and value:
            self.apply_command("foreColor", value)
        elif action == "quote":
            self.apply_option("paragraph_style", "quote")

    def _insert_hyperlink_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Вставить ссылку")
        form = QFormLayout(dialog)
        title_edit = QLineEdit(dialog)
        title_edit.setPlaceholderText("Текст ссылки")
        url_edit = QLineEdit(dialog)
        url_edit.setPlaceholderText("https://example.com")
        form.addRow("Название", title_edit)
        form.addRow("URL", url_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Вставить")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title, url = title_edit.text().strip(), url_edit.text().strip()
        if not url:
            return
        self.run_js(
            f"window.wwInsertLink({json.dumps(url, ensure_ascii=False)}, {json.dumps(title or url, ensure_ascii=False)});"
        )

    def flush_and_close(self, callback=None) -> None:
        self.save_content(callback)
