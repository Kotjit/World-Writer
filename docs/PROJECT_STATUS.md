# Writer World — Project Status

_Last updated: 2026-11-27_

## 1. Product definition

Writer World is intended to be a fully autonomous, offline desktop application for writing and worldbuilding. The core idea is to combine several workflows that are often split between separate tools:

- writing a manuscript;
- keeping a structured reference database for the fictional world;
- arranging entities and their relationships on a visual board;
- building a map and connecting places or objects.

The product is intended for three overlapping audiences: authors, game developers/screenwriters, and worldbuilders/RPG creators.

## 2. Main application areas

### Pages
A manuscript editor designed around A4 pages.

Previously reviewed project materials described:
- a QWebEngineView/Chromium-based editor;
- A4 pages represented in the DOM;
- HTML serialized into SQLite as page content;
- autosave.

### World
A structured database of world elements, including characters, locations, objects, organizations, and other entity types.

### Board
A visual workspace containing cards and connections between them.

### Map
A workspace for placing map markers and describing relationships between locations.

### Tools
A home for additional writing/worldbuilding utilities.

## 3. Technical baseline from previously reviewed materials

The previously inspected project documentation described this stack:

- Python 3.12; package metadata specified Python >=3.11.
- PySide6 and Qt WebEngine.
- SQLite.
- Local .storyproj projects and locally stored resources.
- A4 editor hosted in QWebEngineView, with DOM pages and HTML persistence.

The previously reviewed README described A4 dimensions of 794 × 1123 CSS pixels and 36 px spacing. These values are historical documentation, not a fresh verification of the current source.

The current source tree has not yet been imported into this GitHub repository, so implementation details and current version must be revalidated against the latest project archive.

## 4. Known issues and requested changes

The following items were reported during development. Their current status has not yet been verified in the latest source build.

### Editor
- Pressing Enter does not create the expected paragraph indentation. The exact desired behavior still needs clarification: first-line indent, whole-paragraph indent, or paragraph spacing.
- Hyperlink creation should include a separate Name/Title field so that the displayed link text does not have to be the raw URL.

### Board
- The Delete key does not delete the currently selected object. The user explicitly expects deletion through Delete to work.
- Do not implement deletion through Delete in a way that risks removing content while typing in text fields; selection and focus behavior should be checked.

### World
- In each category, the context menu opened with right-click should include Create object.

### Map
Requested map improvements:
- Connect markers with colored lines.
- Let the user choose the line color.
- Allow creating a connection through the right-click context menu.
- Each connection should have a color, a name, and an optional link to an item in the World section.
- Hovering a marker should show its name, color information, and linked World item when one exists.
- Add a Show all names toggle so all marker labels can remain visible.

### Images in cards
- A visual issue was reported when adding a new image to a card: after the everything saved notification, two images appear in the same position.
- Root cause is unknown and needs reproduction.

### Theme
- The light theme was reported to appear pink.
- A diagnostic file was discussed, but no verified diagnostic result is available here. Treat this as unresolved.

### Startup screen
- A simplified startup screen was reportedly introduced around version 0.3.28, but the result has not been confirmed against the latest build.

## 5. Product decisions already made

- The application is intended to be fully offline and standalone.
- The initial product should serve all three audience groups rather than focusing exclusively on novelists.
- The first settings screen is planned to contain basic graphics and audio settings. Control remapping is not currently planned.
- No final public license has been selected for this repository yet.

## 6. Repository migration status

- GitHub repository: https://github.com/Kotjit/World-Writer
- Default branch: main
- Repository visibility: public
- Repository was confirmed empty before this documentation migration.
- This documentation is the first migration step.
- Source code, assets, tests, and build configuration have not yet been imported or audited here.

## 7. Immediate next steps

1. Import the latest authoritative source archive.
2. Verify the current version and actual project structure.
3. Add an appropriate .gitignore for Python, Qt, local project data, caches, build output, and secrets.
4. Reconcile this issue list with the actual implementation and mark each item as open, fixed, or not reproducible.
5. Add setup/build instructions and a test baseline.
6. Decide on a repository license before inviting external contributions or accepting reuse.
