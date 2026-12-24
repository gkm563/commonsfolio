# CommonsFolio REST API Reference

Base URL (Production Toolforge): `https://commonsfolio.toolforge.org`  
Local Development: `http://127.0.0.1:8788`

All `/api/*` responses include `Cache-Control: no-store` and `Content-Type: application/json; charset=utf-8`.

---

## 1. Health Check

### `GET /api/health` (also `/healthz`)

```bash
curl -s https://commonsfolio.toolforge.org/api/health
```

**Response (`200 OK`)**
```json
{
  "status": "healthy",
  "service": "CommonsFolio",
  "app": "CommonsFolio"
}
```

---

## 2. Contributor Profile Metadata

### `GET /api/user-info?user=<username>`

Normalizes Commons usernames (`User:` prefixes and underscores handled automatically) and concurrently queries Wikimedia Commons + GlobalUserInfo + XTools.

```bash
curl -s "https://commonsfolio.toolforge.org/api/user-info?user=Gkm563"
```

**Parameters**
- `user` (required): Wikimedia Commons username (e.g. `Gkm563`, `Suyash.dwivedi`). Invalid characters return `400 Bad Request`.

**Response (`200 OK`)**
```json
{
  "success": true,
  "user": {
    "username": "Gkm563",
    "userid": 14177423,
    "registration": "2025-11-12T10:00:00Z",
    "tenure_text": "1 yr 1 mo",
    "total_contributions": 3695,
    "global_editcount": 4459,
    "total_files_created": 1896,
    "deleted_files": 24,
    "live_files_estimate": 1872,
    "thanks_received": 5,
    "groups": ["*", "user", "autoconfirmed"]
  }
}
```

---

## 3. Stream Paginated Contributor Uploads

### `GET /api/user-uploads?user=<username>&continue=<cursor>&limit=<1..250>`

Streams contributor uploads newest-first with normalized categories, maintenance vs topic tag separation, EXIF timestamps, dimensions, megapixels, and assessment badges (`featured`, `quality`, `valued`).

```bash
curl -s "https://commonsfolio.toolforge.org/api/user-uploads?user=Gkm563&limit=25"
```

**Parameters**
- `user` (required): Wikimedia Commons username.
- `limit` (optional, default `200`, max `250`): Number of uploads per cursor chunk.
- `continue` (optional): Cursor returned as `next_continue` from previous call.

**Response (`200 OK`)**
```json
{
  "success": true,
  "username": "Gkm563",
  "count": 25,
  "has_more": true,
  "next_continue": "20261219100000|Example_File.jpg",
  "items": [
    {
      "title": "File:IIT BHU Lecture Hall 01.jpg",
      "short_title": "IIT BHU Lecture Hall 01.jpg",
      "timestamp": "2026-12-19T10:00:00Z",
      "upload_date": "2026-12-19",
      "upload_year": "2026",
      "date_taken": "2026-12-19 09:30:00",
      "width": 1600,
      "height": 1200,
      "megapixels": 1.92,
      "size": 123456,
      "mime_short": "JPEG",
      "assessments": ["quality"],
      "topic_categories": ["IIT BHU"],
      "categories": ["Self-published work", "CC-Zero", "IIT BHU"]
    }
  ]
}
```

---

## 4. One-Call Profile & Recent Portfolio Summary

### `GET /api/user-summary?user=<username>&sample=<1..250>`

Combines `fetch_user_info` and `summarize_portfolio` over up to `250` recent uploads (default `100`) into one JSON payload for dashboards, badges, and external CLI scripts.

```bash
curl -s "https://commonsfolio.toolforge.org/api/user-summary?user=Gkm563&sample=100"
```

**Response (`200 OK`)**
```json
{
  "success": true,
  "user": { "username": "Gkm563" },
  "sample_count": 100,
  "has_more": true,
  "summary": {
    "total_files": 100,
    "total_megabytes": 248.4,
    "high_res_4k_count": 34,
    "assessed_count": 4,
    "description_coverage_pct": 98.0,
    "formats": { "JPEG": 98, "PNG": 2 },
    "top_topics": [{ "name": "NASI 2026", "count": 42 }],
    "streak": {
      "active_days": 14,
      "highest_streak_days": 5,
      "current_streak_days": 2,
      "peak_day": "2026-12-19",
      "peak_day_uploads": 31
    }
  }
}
```

---

## 5. Views & Cross-Wiki Impact Analytics

### `POST /api/impact-stats` (also `POST /api/global-usage`)

Computes 24-month human Wikimedia Mediarequests views (`agent=user`), last-month views, and global Wikipedia/Wikimedia page embeds.

- **Body Limit**: Maximum **64 KB** (`413 Payload Too Large` if exceeded).
- **Recommended Batch Size**: Up to **40** files per request.

```bash
curl -s -X POST https://commonsfolio.toolforge.org/api/impact-stats \
  -H "Content-Type: application/json" \
  -d '{"items":[{"title":"File:Raghuvir Yadav.jpg","url":"https://upload.wikimedia.org/wikipedia/commons/8/87/Raghuvir_Yadav.jpg"}]}'
```

**Response (`200 OK`)**
```json
{
  "success": true,
  "impact": {
    "File:Raghuvir Yadav.jpg": {
      "usage_count": 2,
      "wiki_count": 2,
      "views_24m": 1550,
      "views_last_month": 350,
      "usages": [
        { "wiki": "en.wikipedia.org", "title": "Raghuvir Yadav", "url": "https://en.wikipedia.org/wiki/Raghuvir_Yadav" }
      ]
    }
  }
}
```

---

## 6. Error Responses

| Status | Meaning | Example |
| :--- | :--- | :--- |
| `400` | Invalid username or malformed JSON | `{"success": false, "error": "Invalid Wikimedia username."}` |
| `404` | Unknown API or static route | `{"success": false, "error": "Not Found"}` |
| `405` | Unsupported HTTP verb | `{"success": false, "error": "Method Not Allowed"}` |
| `413` | POST body exceeds 64 KB cap | `{"success": false, "error": "Request body exceeds 64 KB limit."}` |
| `502` | Upstream Wikimedia/XTools failure | `{"success": false, "error": "Could not fetch user profile from Wikimedia Commons."}` |
