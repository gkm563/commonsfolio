# CommonsFolio

> **Fast, clean Wikimedia Commons contributor portfolio, topic/category breakdown, year timeline, and cross-wiki usage impact explorer.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Toolforge Ready](https://img.shields.io/badge/Wikimedia-Toolforge%20Ready-3366cc.svg)](https://commonsfolio.toolforge.org)

---

## Why CommonsFolio?

Wikimedia Commons' native `Special:ListFiles/<Username>` only lists recent uploads chronologically without topic counts, description search, or export tools. **CommonsFolio** turns any contributor's username into a fast, searchable, crash-safe portfolio dashboard:

- **Bulk Progressive Fetching (200 per batch)**: Streams all uploads for any Wikimedia Commons user (`User:Gkm563`, etc.) with `Pause / Resume` and automatic API retry resilience.
- **Topic & Event Breakdown**: Filters out noisy maintenance/license tags (`Self-published work`, `CC-BY...`, `Missing SDC`) to surface real event & subject category counts with share bars and a **1-click MediaWiki `wikitable` export**.
- **Year-by-Year Upload Timeline**: Shows uploads grouped by year and lets you filter any year in one click.
- **Cross-Wiki Usage Impact (`GlobalUsage`)**: Check which uploaded photos are actively embedded across Wikipedia and Wikimedia sister projects (`Used on X wikis`).
- **Smart Curation Filters**: Quickly find **Featured / Quality / Valued** images, files **Missing Topic Category**, or files **Missing Description**.
- **Multi-Field Instant Search & Exports**: Live highlighted search across Title, Categories, and Description; Grid or Table view; export MediaWiki `<gallery>`, CSV, JSON, or shareable `?user=...&cat=...` URLs.

---

## Quick Start (Local)

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:8788/`.

## Automated Tests

```bash
python test_explorer.py
```

## Wikimedia Toolforge & Vercel Deployment

- **Toolforge**: Exposes PEP 3333 WSGI `app` / `application` in `app.py` (`webservice python3.13`), `Procfile`, `toolinfo.json`, and `.gitlab-ci.yml`.
- **Vercel**: Includes `vercel.json`, `api/index.py`, and `public/index.html`.

## Attribution & License

- **Author**: Gautam Kumar Maurya ([User:Gkm563](https://meta.wikimedia.org/wiki/User:Gkm563))
- **License**: [MIT License](LICENSE)
