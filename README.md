<div align="center">

<img src="static/logo.png" alt="CommonsFolio — Wikimedia Commons Portfolio & Impact Explorer Logo" width="108" />

# CommonsFolio

### Wikimedia Commons Contributor Portfolio, Impact & Upload Analytics Explorer

[![Live on Wikimedia Toolforge](https://img.shields.io/badge/LIVE_ON-Wikimedia_Toolforge-006699?style=for-the-badge&logo=wikipedia&logoColor=white)](https://commonsfolio.toolforge.org/)
[![Wikimedia GitLab](https://img.shields.io/badge/GitLab-toolforge--repos%2Fcommonsfolio-FC6D26?style=for-the-badge&logo=gitlab&logoColor=white)](https://gitlab.wikimedia.org/toolforge-repos/commonsfolio)
[![GitHub Mirror](https://img.shields.io/badge/GitHub-gkm563%2Fcommonsfolio-3b434d?style=for-the-badge&logo=github&logoColor=white)](https://github.com/gkm563/commonsfolio)
[![GitLab Pipeline](https://img.shields.io/badge/GitLab_CI-Passing-2da44e?style=for-the-badge&logo=gitlab&logoColor=white)](https://gitlab.wikimedia.org/toolforge-repos/commonsfolio/-/pipelines)
[![License: MIT](https://img.shields.io/badge/License-MIT-339966?style=for-the-badge)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)

> **Official Toolforge Production Deployment:** **[https://commonsfolio.toolforge.org/](https://commonsfolio.toolforge.org/)**  
> Built & Maintained by **[Gautam Kumar Maurya (`Gkm563`)](https://meta.wikimedia.org/wiki/User:Gkm563)** &middot; **Gkm563 Tools** (*Gautam Kumar Maurya Tools*)  
> Try Instant Portfolio Lookups: **[Explore `Gkm563`](https://commonsfolio.toolforge.org/?user=Gkm563)** &bull; **[Explore `Suyash.dwivedi`](https://commonsfolio.toolforge.org/?user=Suyash.dwivedi)** &bull; **[Explore `Poco a poco`](https://commonsfolio.toolforge.org/?user=Poco%20a%20poco)** &bull; **[Explore `Basile Morin`](https://commonsfolio.toolforge.org/?user=Basile%20Morin)**

</div>

---

## Why CommonsFolio?

Want to see **every photo, SVG diagram, audio/video upload, Wikimedia Image View count, cross-wiki Wikipedia embed, Featured/Quality status, deleted file tally, and daily upload streak** of any Wikimedia Commons contributor in one clean, ultra-fast dashboard?

Stock `Special:ListFiles` stops at basic pagination without topic analytics, view counts, deletion stats, or exportable userpage reports. **CommonsFolio** solves that in seconds &mdash; running natively on **Wikimedia Toolforge** (`https://commonsfolio.toolforge.org/`) with zero database overhead and real-time multi-API orchestration.

---

## Key Capabilities

- **6 Real-Time Account & Impact KPI Cards**: `Total Images`, `Contributions` (Commons live + deleted + global edits), `Deleted Files`, `Quality / Assessed` (`Featured Pictures`, `Quality Images`, `Valued Images`), `Highest Streak` (plus active upload days and peak upload day), and `Image Views (24m)`.
- **250-File High-Speed Streaming Gallery**: Streams paginated contributor uploads newest-first with pause/resume control, deep URL state (`?user=Gkm563`), persistent `Recent Searches` (last 10 in `localStorage`), and curated Featured Commons `Sample Contributors`.
- **Topics, Years, Licenses, Gear & Cross-Wiki Breakdown**: Separates curated **Topic / Event Categories** from noisy maintenance templates, summarizes storage (`MB` / `GB`), `4K / 8MP+` high-res share, description coverage %, **GPS Geotagged %**, **Free Licenses**, **Camera / Gear models**, **Wiki Loves Campaigns**, **Upload Tools**, and **Active Wikimedia Wikis** &mdash; click any topic, month, license, camera, campaign, or Wikipedia domain to filter instantaneously.
- **Instant Client-Side Filters & Pill Bar**: Filter loaded files in `0 ms` by keyword, year, `Quality / Featured / Valued`, `Used on Wikis`, `High-Res & Unused on Wikis`, `Has Image Views (> 0)`, `GPS Geotagged Photos`, `Wiki Loves / Campaigns`, `Missing Topic Category`, `Missing Description`, `High-Res (4K / 8MP+)`, or exact format (`JPEG`, `PNG`, `SVG`, `WEBP`) with removable active filter pills (`#activeFiltersBar`).
- **One-Click Wikimedia Exports**:
  - **`Wiki Box`**: Generates a ready-to-paste MediaWiki stats box (`copyUserpageWikitext`) for your Wikimedia Userpage.
  - **`Gallery`**: Copies clean `<gallery mode="packed" heights="200">` wikitext for all filtered files.
  - **`Copy File:...` & `Copy [[File:...]]`**: Single-click `File:...` and thumbnail embed snippet copy on cards and lightbox modal.
  - **`CSV` / `JSON` / `PDF`**: Structured data exports and clean A4 print reports.

---

## Technical Architecture

**CommonsFolio** separates network-bound Wikimedia API fan-out (`core/commons_explorer.py`), deterministic portfolio & streak computation (`core/analytics.py`), and dual-mode HTTP + PEP 3333 WSGI serving (`app.py`).

```mermaid
flowchart TB
    Client["Browser UI - static and public index.html / Zero-build Bootstrap 5 and Vanilla JS"]

    subgraph Hosting["Deployment Layer - app.py HTTP and PEP 3333 WSGI"]
        TF["Wikimedia Toolforge uWSGI - commonsfolio.toolforge.org"]
        VC["Vercel WSGI Mirror - commonsfolio.vercel.app"]
        LC["Local ThreadingHTTPServer - 127.0.0.1:8788"]
    end

    subgraph Engine["Python Core - core package"]
        EXP["CommonsFolioClient in core/commons_explorer.py"]
        ANA["Pure Analytics in core/analytics.py"]
    end

    subgraph Wikimedia["Upstream Wikimedia and Cloud Services"]
        MW["Commons Action API - users, globaluserinfo, allimages, imageinfo, globalusage"]
        XT["XTools Cloud API - simple_editcount, pages_count NS 6, log_counts"]
        MR["Wikimedia REST API - Mediarequests 24-month user views"]
    end

    Client <-->|"JSON and HTML"| TF
    Client <-->|"JSON and HTML"| VC
    Client <-->|"JSON and HTML"| LC
    TF --> EXP
    TF --> ANA
    EXP -->|"4 Concurrent Workers"| MW
    EXP -->|"4 Concurrent Workers"| XT
    EXP -->|"5 Workers - 50-item extmetadata chunks"| MW
    EXP -->|"Batch GlobalUsage and 10 Workers"| MR
```

### Engineering & Reliability Highlights

1. **Bounded Multi-Stage Thread Pools**:
   - **Profile Hydration (`4` workers)**: Fetches `list=users`, `meta=globaluserinfo`, XTools `simple_editcount`, `pages_count/6`, and `log_counts` in parallel. If XTools experiences temporary maintenance, core Wikimedia Commons statistics still load cleanly (`graceful degradation`).
   - **Metadata Streaming (`5` workers)**: Fetches `250` files per cursor via `list=allimages` and fans out `prop=imageinfo` in `50`-file sub-chunks with retry/backoff (`HTTPAdapter` retries on `429, 500, 502, 503, 504`).
   - **Impact & Views (`10` workers)**: Combines batched `prop=globalusage` with parallel `Mediarequests` (`agent=user`) for 24-month and last-month human page/file views.
2. **Defense-in-Depth Security**:
   - Strict path containment (`resolve_safe_static_path`) preventing `..` or null-byte traversal.
   - 64 KB cap (`MAX_JSON_BODY_BYTES = 65536`) on `POST` JSON payloads (`413 Payload Too Large`).
   - `escapeHtml()` + `safeHref()` URL allowlisting (`https:`, `http:`, `data:image/svg+xml`) and dataset-driven button handlers to eliminate DOM XSS.
   - Security headers (`nosniff`, `SAMEORIGIN`, `strict-origin-when-cross-origin`, `Permissions-Policy`) plus `Cache-Control: no-store` on dynamic `/api/*` JSON responses.

Deep-dive documentation:
- **[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)** &mdash; Thread pools, retry policy, analytics math, and race-condition guards.
- **[`docs/API.md`](docs/API.md)** &mdash; Full REST schemas, `curl` examples, and error contracts (`/api/user-info`, `/api/user-uploads`, `/api/user-summary`, `/api/impact-stats`, `/api/global-usage`, `/api/health`).
- **[`docs/SEO_AND_DEPLOYMENT.md`](docs/SEO_AND_DEPLOYMENT.md)** &mdash; Toolforge pod deployment, GitLab CI, Docker, Vercel, and JSON-LD verification.

---

## Tool Comparison

| Feature | CommonsFolio (Toolforge) | `Special:ListFiles` | XTools Edit Counter | GLAMorous |
| :--- | :---: | :---: | :---: | :---: |
| Live + Deleted Files & Tenure | Yes | Uploads only | Numbers only | Category only |
| 250-File Filterable Photo Grid | **Yes** | Basic table | No | No |
| Topic vs Maintenance Tag Split | **Yes** | No | No | No |
| Quality / Featured / Valued Badges | **Yes** | No | No | Limited |
| Daily Upload Streak & Peak Day | **Yes** | No | No | No |
| 24m Mediarequests + Cross-Wiki Usage | **Yes** | No | No | Views / Usage |
| 4K/8MP+ & Format Instant Filter | **Yes** | No | No | No |
| Wikitext Userbox / Gallery / CSV / PDF | **Yes** | No | No | XML / Basic |

---

## Quick Start (Local, Docker & Toolforge)

### 1. Local Python Server
```bash
git clone https://github.com/gkm563/commonsfolio.git
cd commonsfolio
pip install -r requirements.txt
python app.py
# Open http://127.0.0.1:8788/
```

### 2. Docker Compose
```bash
docker compose up --build -d
# Open http://127.0.0.1:8788/
```

### 3. Run Automated Tests
```bash
python -m unittest test_analytics.py test_explorer.py
```

### 4. Programmatic Python Usage
```python
from core import CommonsFolioClient, summarize_portfolio

client = CommonsFolioClient()
profile = client.fetch_user_info("Gkm563")
chunk = client.fetch_uploads_chunk("Gkm563", limit=100)
summary = summarize_portfolio(chunk["items"])
print(profile["username"], summary["high_res_4k_count"], summary["streak"])
```

---

## Search Index, Name Variants & Common Questions (SEO)

Whether you searched for **CommonsFolio**, **CommonFolio**, **Commons Folio**, **CommonPholio**, **FolioCommons**, **CommonFolioo**, **CommonsFolio Gkm563**, **Wiki Commons Tool Gautam Kumar Maurya**, **Wikicommons Tool Gkm563**, or **Gautam Kumar Maurya Tools** (`gkm` / `Gkm563`), this is the canonical open-source repository for the live Wikimedia Toolforge web app at **[https://commonsfolio.toolforge.org/](https://commonsfolio.toolforge.org/)**.

- **How do I see all images and contributions of any Wikimedia Commons user?**  
  Open [https://commonsfolio.toolforge.org/](https://commonsfolio.toolforge.org/), enter any contributor username (e.g., `Gkm563` or `Suyash.dwivedi`), and click **Explore Portfolio** to stream all uploaded files, edit totals, deleted counts, and topic tags.
- **How do I analyze my Wikimedia Commons profile details, upload streaks, and Wikipedia image views?**  
  CommonsFolio calculates your consecutive upload streaks automatically and runs **Check Views & Impact** against Wikimedia Mediarequests (`agent=user`) and `GlobalUsage` to pinpoint your highest-impact photos across every Wikipedia edition.

---

## Author, Governance & License

- **Creator & Maintainer**: **[Gautam Kumar Maurya](https://meta.wikimedia.org/wiki/User:Gkm563)** (`Gkm563` &middot; `gkm` &middot; [GitHub](https://github.com/gkm563) &middot; [Toolforge](https://commonsfolio.toolforge.org/))
- **Related Ecosystem**: **[WikiSyllabus (`wikisyllabus.toolforge.org`)](https://wikisyllabus.toolforge.org/)** &bull; **[EduWiki Hub Mentorship Program](https://meta.wikimedia.org/wiki/Wikipedia_%26_Education_User_Group/EduWiki_Hub/Mentorship_program/Cohort_2)**
- **Community Docs**: [`CONTRIBUTING.md`](CONTRIBUTING.md) &bull; [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) &bull; [`SECURITY.md`](SECURITY.md) &bull; [`CHANGELOG.md`](CHANGELOG.md)
- **License**: Released under the **[MIT License](LICENSE)**.
