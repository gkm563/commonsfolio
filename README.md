<div align="center">

<p align="center">
  <img src="public/logo.png" alt="CommonsFolio Wikimedia Emblem" width="144" height="144" />
</p>

# CommonsFolio

### Wikimedia Commons Contributor Portfolio, Views, Streaks & Cross-Wiki Impact Explorer

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)
[![Wikimedia Toolforge](https://img.shields.io/badge/Wikimedia-Toolforge%20Live-990000.svg?style=for-the-badge&logo=wikipedia&logoColor=white)](https://commonsfolio.toolforge.org)
[![Wikimedia GitLab](https://img.shields.io/badge/Wikimedia-GitLab%20Repo-FC6D26.svg?style=for-the-badge&logo=gitlab&logoColor=white)](https://gitlab.wikimedia.org/toolforge-repos/commonsfolio)
[![Lead Developer](https://img.shields.io/badge/Author-Gautam%20Kumar%20Maurya-0052cc.svg?style=for-the-badge&logo=wikipedia)](https://meta.wikimedia.org/wiki/User:Gkm563)

</div>

---

## Why CommonsFolio?

Wikimedia Commons' native `Special:ListFiles/<Username>` only lists recent uploads chronologically without topic counts, views, streaks, deleted-file context, or export tools. **CommonsFolio** turns any contributor's username into a fast, crash-safe analytics & portfolio dashboard:

- **Account Identity, Tenure & File Totals**: Instant User ID, account join date & Commons tenure (`XTools` + MediaWiki API), **Total Created Files**, **Live Files**, **Deleted Files**, and **Commons + Global Wikimedia Contributions**.
- **Image Views & Cross-Wiki Usage (`POST /api/impact-stats`)**: Combines MediaWiki `prop=globalusage` with parallel **Wikimedia Mediarequests (`agent=user`, 24-month window)** to display per-image views, cross-wiki embeds, and an automatic **Impact Spotlight**.
- **Upload Streaks & Peak Activity**: Computes **Highest Daily Streak**, **Current Streak**, **Active Upload Days**, and **Peak Upload Day** in real time.
- **Quality & Topic Breakdown**: Tracks **Featured / Quality / Valued** assessments and strips noisy license/maintenance tags (`CC-Zero`, `CC-BY`, `Self-published work`, `Missing SDC`) so real event & subject categories stand out with percentages and **1-click MediaWiki `wikitable` export**.
- **Top Commons Sample Contributors & Recent 10 Searches**: Quick access to renowned Commons photographers (`Gkm563`, `Suyash.dwivedi`, `Poco a poco`, `Basile Morin`, `Kallerna`, `Tuxyso`, `Martin Falbisoner`) plus `localStorage`-saved recent searches.
- **Multi-Field Search & Exports**: Live highlighted search across Title, Categories, and Description; Grid or Table view; export MediaWiki `<gallery>`, CSV, JSON, or shareable `?user=...&cat=...` URLs.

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

## Wikimedia Toolforge & Deployment

- **Toolforge**: Live at [`https://commonsfolio.toolforge.org`](https://commonsfolio.toolforge.org) via PEP 3333 WSGI `app` / `application` in `app.py` (`webservice python3.13`), `Procfile`, `toolinfo.json`, and `.gitlab-ci.yml`.
- **GitLab**: Hosted at [`https://gitlab.wikimedia.org/toolforge-repos/commonsfolio`](https://gitlab.wikimedia.org/toolforge-repos/commonsfolio).
- **Vercel Mirror**: Configured via `vercel.json` and `public/index.html`.

## Attribution & License

- **Author**: Gautam Kumar Maurya ([User:Gkm563](https://meta.wikimedia.org/wiki/User:Gkm563))
- **License**: [MIT License](LICENSE)
