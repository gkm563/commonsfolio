<div align="center">

<p align="center">
  <img src="public/logo.png" alt="CommonsFolio Wikimedia Commons Portfolio &amp; Analytics Logo" width="144" height="144" />
</p>

# CommonsFolio

### Wikimedia Commons Profile Viewer, Upload Analytics, Image Views, Streaks & Cross-Wiki Impact Explorer

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)
[![Toolcounter Views](https://toolcounter.toolforge.org/badge.php?tool=commonsfolio&page=index)](https://toolcounter.toolforge.org/dashboard.php?tool=commonsfolio)
[![Python Version](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Wikimedia Toolforge](https://img.shields.io/badge/Wikimedia-Toolforge%20Live-990000.svg?style=for-the-badge&logo=wikipedia&logoColor=white)](https://commonsfolio.toolforge.org)
[![Wikimedia GitLab](https://img.shields.io/badge/Wikimedia-GitLab%20Repo-FC6D26.svg?style=for-the-badge&logo=gitlab&logoColor=white)](https://gitlab.wikimedia.org/toolforge-repos/commonsfolio)
[![Lead Developer](https://img.shields.io/badge/Developer-Gautam%20Kumar%20Maurya%20(Gkm563)-0052cc.svg?style=for-the-badge&logo=wikipedia)](https://meta.wikimedia.org/wiki/User:Gkm563)
[![Vercel Mirror](https://img.shields.io/badge/Live%20Mirror-Vercel-000000.svg?style=for-the-badge&logo=vercel&logoColor=white)](https://commonsfolio.vercel.app)

</div>

---

## Overview

**CommonsFolio** (*Gautam Kumar Maurya Tools* / *Gkm563 Tools*) is a fast, open-source **Wikimedia Commons profile viewer and contributor portfolio analyzer** hosted on **Wikimedia Toolforge** ([commonsfolio.toolforge.org](https://commonsfolio.toolforge.org)) with a serverless mirror on Vercel ([commonsfolio.vercel.app](https://commonsfolio.vercel.app)).

Built to solve the limitations of native `Special:ListFiles`, **CommonsFolio** lets anyone look up any Wikimedia Commons username (`User:Gkm563`, `User:Suyash.dwivedi`, `User:Poco a poco`, `User:Basile Morin`, etc.) and immediately inspect:

- **Account Identity & Tenure**: Exact **User ID**, join date, human-readable **Commons tenure**, and user groups.
- **Total Created, Live & Deleted Files**: Real-time upload streaming (`list=allimages`) combined with **XTools** File-namespace counts (`deleted` files, total creations, upload logs).
- **Commons & Global Contributions**: Combined live + deleted Commons edits plus cross-wiki **Global Wikimedia edit count**.
- **Quality / Featured / Valued Assessments (`FI / QI / VI`)**: Live badge counters and one-click quality filtering.
- **Highest Upload Streak & Peak Activity**: Automatic calculation of **longest daily upload streak**, **current streak**, **active upload days**, and **peak single-day uploads**.
- **Per-Image Wikimedia Views & Cross-Wiki Usage (`POST /api/impact-stats`)**: Combines MediaWiki `prop=globalusage` with parallel **Wikimedia Mediarequests (`agent=user`, 24-month window)** to reveal exact image views, top Wikipedia pages embedding each file, and an automatic **Impact Spotlight**.
- **Topic, Year, Month & Storage Insights**: Noise-filtered **Topic / Event Breakdown**, **Year & 12-Month Timeline**, **Top Wikis Filter**, **Metadata Health %**, **Total Storage Footprint (MB/GB)**, and one-click curation fixes (`Missing Topic Category`, `Missing Description`).
- **One-Click Wikimedia Exports**: Copy MediaWiki `<gallery>`, sortable Topic `wikitable`, **Userpage Stats Box (`Wiki Box`)**, **A4 Print / PDF Portfolio Report**, CSV, JSON, and shareable `?user=...&cat=...` URLs.

*(Also searched by contributors as: **Commons Folio**, **CommonFolio**, **Commonfolioo**, **CommonPholio**, **CommonsPholio**, **FolioCommons**, **CommonsFolio GKM**, **CommonsFolio Gkm563**, **Wiki Commons Profile Viewer**, and **Gautam Kumar Maurya Commons Tool**.)*

---

## Comparison With Existing Wikimedia Tools

| Tool | User Profile + Deleted Files | Upload Streaks | Per-Image Views (`Mediarequests`) | Topic Breakdown + Exports | Speed & UX |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CommonsFolio** (`commonsfolio.toolforge.org`) | **Yes** (User ID, Tenure, Live & Deleted) | **Yes** (Longest, Current, Peak Day) | **Yes** (24-month views + GlobalUsage) | **Yes** (Topics, Years, Months, Wiki Box, PDF, CSV) | Fast parallel batches, Light/Dark UI |
| `Special:ListFiles` | Partial (no deleted count or tenure) | No | No | No | Plain chronological table |
| `XTools` | Yes | No | No | No | Stats-only, no gallery/topic search |
| `GLAMorous` | Category-based (not user-first) | No | No | Usage only | Older HTML form |
| `PetScan` | Complex query setup | No | No | Raw output | Power-user oriented |

---

## Architecture

```mermaid
flowchart LR
    U["Contributor Username / Share URL (?user=...)"] --> A["CommonsFolio Web UI (Light & Dark + SEO)"]
    A --> B["/api/user-info (Parallel MediaWiki users + globaluserinfo + XTools)"]
    A --> C["/api/user-uploads (250-item allimages + 5-worker imageinfo batches)"]
    A --> D["/api/impact-stats (Batched globalusage + 10-worker Mediarequests)"]
    B --> E["6-KPI Header + Tenure + Deleted Files"]
    C --> F["Instant Search, Streaks, Topic/Year/Month Analytics & PDF/Wikitext Exports"]
    D --> G["Per-Image 24m Views + Top Wikis + Impact Spotlight"]
```

---

## Author & Gautam Kumar Maurya (`Gkm563`) Tools

**CommonsFolio** is designed and maintained by **Gautam Kumar Maurya** ([Meta-Wiki `User:Gkm563`](https://meta.wikimedia.org/wiki/User:Gkm563) · [Commons `User:Gkm563`](https://commons.wikimedia.org/wiki/User:Gkm563) · [GitHub `@gkm563`](https://github.com/gkm563)), Wikimedia developer from Prayagraj, India.

Other Wikimedia tools by **Gautam Kumar Maurya (`Gkm563 Tools`)**:
- **[WikiSyllabus](https://wikisyllabus.toolforge.org/)** — Map academic syllabi, PDFs, photos, and course URLs to multilingual Wikipedia & Wikimedia resources ([GitLab](https://gitlab.wikimedia.org/toolforge-repos/wikisyllabus)).

---

## Quick Start & Deployment

### Local Setup

```bash
git clone https://gitlab.wikimedia.org/toolforge-repos/commonsfolio.git
cd commonsfolio
python -m venv venv
source venv/bin/activate  # Windows PowerShell: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:8788/`.

### Automated Tests

```bash
python test_explorer.py
```

### Docker

```bash
docker compose up -d
```

### Wikimedia Toolforge

- Entrypoint: `app.py` (`app` / `application` WSGI callable for `webservice python3.13`)
- Metadata: [`toolinfo.json`](toolinfo.json), [`Procfile`](Procfile), [`.gitlab-ci.yml`](.gitlab-ci.yml)

---

## REST API Reference

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/api/health` | `GET` | Health check (`{"status": "healthy", "service": "CommonsFolio"}`) |
| `/api/user-info?user=<username>` | `GET` | Account ID, join date, tenure, live/deleted files, contributions & global edits |
| `/api/user-uploads?user=<username>&limit=250&continue=<cursor>` | `GET` | Progressive 250-item upload batch with descriptions, topic categories & assessments |
| `/api/impact-stats` | `POST` | JSON `{"items":[{"title":"File:...","url":"..."}]}` -> GlobalUsage + 24m Mediarequests views |
| `/api/global-usage` | `POST` | JSON `{"titles":["File:..."]}` -> Cross-wiki GlobalUsage lookup |

---

## Frequently Asked Questions (FAQ)

- **How can I see all images, contributions, and deleted files of a Wikimedia Commons user?**
  Enter the username in CommonsFolio (`https://commonsfolio.toolforge.org/`) and click **Explore Portfolio**. CommonsFolio combines MediaWiki `list=allimages` with XTools file counts to show live files, created files, deleted files, and total contributions.
- **How do I check how many views a Wikimedia Commons photo gets?**
  CommonsFolio automatically checks the top batch and lets you scan additional 40-photo batches via **Check Views & Impact (Next 40)** using the official Wikimedia Mediarequests API (`agent=user`, 24-month window).
- **Can I export my Wikimedia Commons portfolio for scholarships or userpages?**
  Yes — use **Gallery**, **Wiki Box**, **Copy Wiki Table**, **CSV**, **JSON**, or **PDF** (A4 print layout).

---

## License

Open-source software licensed under the [MIT License](LICENSE).
