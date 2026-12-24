# CommonsFolio Technical Architecture

**CommonsFolio** (`https://commonsfolio.toolforge.org/`) is engineered by **Gautam Kumar Maurya (`Gkm563`)** as a stateless, high-concurrency WSGI + vanilla browser analytics platform built specifically for **Wikimedia Toolforge** reliability and sub-second portfolio exploration.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    U["Contributor / GLAM Reviewer"] -->|"HTTPS GET /"| TF["Wikimedia Toolforge uWSGI / Vercel WSGI / Local 8788"]
    TF -->|"Static HTML and Assets"| UI["Single-Page Explorer UI"]
    UI -->|"GET /api/user-info"| API1["app.py WSGI Router"]
    UI -->|"GET /api/user-uploads"| API1
    UI -->|"GET /api/user-summary"| API1
    UI -->|"POST /api/impact-stats"| API1

    API1 --> C["core/commons_explorer.py"]
    API1 --> AN["core/analytics.py"]

    C -->|"4 Concurrent Threads"| MWU["Commons API: users and globaluserinfo"]
    C -->|"4 Concurrent Threads"| XTU["XTools: editcount, pages_count, log_counts"]
    C -->|"250-File Cursor and 5 Threads"| MWI["Commons API: allimages and imageinfo"]
    C -->|"Batched GlobalUsage and 10 Threads"| MED["Wikimedia REST API Mediarequests"]
```

---

## 2. Backend Concurrency & Fault-Isolation Model

Wikimedia Commons hosts accounts with anywhere from **5 uploads** to **500,000+ uploads**. Fetching everything sequentially would block Toolforge workers for minutes. CommonsFolio avoids timeouts with a bounded fan-out design in `core/commons_explorer.py`:

| Stage | Thread Pool | Batch Size | Upstream Endpoints | Failure Mode |
| :--- | :--- | :--- | :--- | :--- |
| **Account Enrichment** | `4` workers | 1 user | `list=users`, `meta=globaluserinfo`, XTools `simple_editcount`, `pages_count`, `log_counts` | Graceful fallback: if XTools returns 429/5xx or times out, Commons core edit counts and registration still render. |
| **Upload Streaming** | `5` workers | `250` items/request (`50` per `prop=imageinfo` chunk) | `list=allimages` + parallel `prop=imageinfo` (`extmetadata`) | Partial chunk safety + HTTPAdapter retry/backoff (`total=3`, backoff `0.4s`) on `429, 500, 502, 503, 504`. |
| **Impact & Views** | `10` workers | `40` files/batch | Batched `prop=globalusage` (`50` titles/call) + per-file `Mediarequests` (`agent=user`, 24-month window) | Zero-crash fallback: missing view metrics default safely and never block gallery rendering. |

### Wikimedia-Polite Request Etiquette
- Custom compliant `User-Agent`: `CommonsFolio/1.2 (https://commonsfolio.toolforge.org/; gkmwin563@gmail.com)`
- Connection pooling (`requests.Session` + `HTTPAdapter(pool_connections=16, pool_maxsize=16)`).
- Respectful cursor-based streaming with user-controlled pause/abort (`fetchAbortToken` + `AbortController`).

---

## 3. Pure Analytics Engine (`core/analytics.py`)

`core/analytics.py` isolates deterministic data aggregation from network I/O so both backend summaries (`GET /api/user-summary`) and automated unit tests stay fast and reproducible:

- `compute_upload_streak(timestamps, reference_day=None)`: Calculates `active_days`, `highest_streak_days`, exact streak date range, `current_streak_days` (UTC today/yesterday anchored), and `peak_day_uploads`.
- `summarize_portfolio(items)`: Computes total megabytes, `high_res_4k_count` (`>=3840w`, `>=2160h`, or `>=8MP`), `assessed_count`, `description_coverage_pct`, MIME breakdown, year distribution, top topics, and nested streak metrics.

---

## 4. Serving Topology & Path Resolution

`app.py` exports a unified PEP 3333 WSGI callable (`app` / `application`) alongside a local `ThreadingHTTPServer`:

- **Wikimedia Toolforge**: Served via Toolforge Python Kubernetes webservice (`uWSGI` loading `app:application` from `public/` / `static/`).
- **Vercel Serverless Mirror**: Served via `vercel.json` routing to `app.py` and `public/`.
- **Local Workstation**: Run `python app.py` -> binds `http://127.0.0.1:8788/`.

---

## 5. Security & Race-Condition Hardening

1. **Path Traversal Prevention (`resolve_safe_static_path`)**: Decodes URLs, rejects null bytes (`\x00`), `.` and `..` segments, and verifies `os.path.realpath(candidate).startswith(real_root + os.sep)`.
2. **Input & Payload Bounds**: Strictly validates Commons usernames (`normalize_username`) and caps `POST` JSON bodies at **64 KB (`MAX_JSON_BODY_BYTES = 65536`)**, returning HTTP `413 Payload Too Large` cleanly.
3. **XSS-Safe Rendering**: Every Commons filename, caption, category tag, and wiki URL is passed through `escapeHtml()` and `safeHref()` (`https:` / `http:` / `data:image/svg+xml` allowlist). Interactive copy/filter controls read `dataset.*` attributes rather than inline string interpolation.
4. **Hardened HTTP Headers**: Every response sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`. Dynamic `/api/*` JSON sets `Cache-Control: no-store`; static SEO/image assets set `Cache-Control: public, max-age=3600`.
5. **Client Fetch Cancellation**: Switching usernames mid-stream aborts inflight HTTP calls via `AbortController` and bumps `fetchAbortToken` so stale responses never mutate the active portfolio.
