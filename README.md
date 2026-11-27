# Writer World

**Writer World** is a planned offline writing and worldbuilding studio for Windows. It brings manuscript writing, structured world notes, visual relationship boards, and maps into one local application.

## Product direction

- Fully offline, standalone desktop application.
- Local-first projects and resources; no mandatory account or cloud service.
- A4 manuscript editor.
- World database for characters, locations, objects, organizations, and other entities.
- Visual board for cards and relationships.
- Map workspace for locations and connections.

The intended audiences are:
1. Fiction writers and authors.
2. Game developers and screenwriters.
3. Worldbuilders and tabletop/RPG creators.

## Current status

The project is in active development. This repository is being used to centralize project documentation and, later, the source code.

See:
- [Project status and known issues](docs/PROJECT_STATUS.md)
- [Product strategy and monetization](docs/PRODUCT_STRATEGY.md)
- [Roadmap](docs/ROADMAP.md)

**Important:** The source code has not yet been added to this repository. Technical details in the project documents reflect previously reviewed project materials and conversation notes; they are not a fresh audit of the current working tree.

## Technology (previously reviewed project materials)

- Python 3.12 (project metadata previously specified Python >=3.11)
- PySide6 and Qt WebEngine
- SQLite
- HTML/DOM-based A4 page editor hosted in QWebEngineView
- Local .storyproj project files and local resources

These details should be checked against the current source archive before being treated as the definitive implementation state.

## Development notes

This repository currently contains documentation only. No license has been selected yet. Until a license is added, do not assume that the code or other repository contents are licensed for reuse.
