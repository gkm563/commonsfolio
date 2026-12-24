# Changelog

All notable changes to **CommonsFolio** (`https://commonsfolio.toolforge.org/`) are documented in this file.

## [1.2.0] - 2026-12-24

### Added
- Dedicated `core/analytics.py` engine for upload streak calculation and portfolio aggregation.
- `GET /api/user-summary` endpoint returning live account stats and upload velocity metadata.
- Active filter pill bar (`#activeFiltersBar`) with one-click filter clearing.
- File format and high-resolution (`4K+ / 8MP+`) instant client-side filtering.
- One-click `File:...` title copy shortcut in gallery cards and lightbox modal.
- Deep technical `docs/ARCHITECTURE.md`, `docs/API.md`, and `docs/SEO_AND_DEPLOYMENT.md` guides.
- Repository hygiene files (`.gitattributes`, `.editorconfig`, GitHub issue and PR templates).

### Changed
- Added `Cache-Control: no-store` header on dynamic `/api/*` JSON responses.
- Upgraded `README.md` with Wikimedia Toolforge-first hero banner, Mermaid architecture diagram, and SEO reference matrix.

## [1.1.0] - 2026-12-23

### Added
- Custom CommonsFolio emblem logo, favicon suite (`16x16`, `32x32`, `180x180`), and web app manifest.
- Topic, Year, Month, and Wiki impact breakdown inside the analytics drawer (`#analyticsDrawer`).
- Persistent local `Recent Searches` history (last 10 usernames) and featured Wikimedia Commons sample contributors.
- Deep SEO stack: `robots.txt`, `sitemap.xml`, `humans.txt`, `llms.txt`, and JSON-LD `@graph`.
- Toolforge WSGI deployment (`toolinfo.json`, `.gitlab-ci.yml`) alongside Vercel mirror (`vercel.json`).

## [1.0.0] - 2026-12-21

### Added
- Initial release of CommonsFolio by Gautam Kumar Maurya (`Gkm563`).
- Fast `250`-item streaming uploads explorer with `5`-worker `imageinfo` metadata enrichment.
- Account KPI dashboard (`Total Images`, `Contributions`, `Deleted Files`, `Quality / Assessed`, `Highest Streak`, `Image Views`).
- `POST /api/impact-stats` combining Wikimedia `Mediarequests` (`agent=user`) and `GlobalUsage`.
- Wikitext gallery / user-box export and A4 print stylesheet.
