"""
CommonsFolio Wikimedia Commons Client.
Fetches a contributor's profile (User ID, tenure, contributions, deleted files
via MediaWiki + XTools APIs), fast parallel upload batches (`list=allimages` +
`prop=imageinfo`), cross-wiki usage (`prop=globalusage`), and real Wikimedia
Mediarequests image view analytics (`agent=user`, 24-month window).
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import html
import re
from typing import Any, Dict, List, Optional
import urllib.parse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
XTOOLS_API_BASE = "https://xtools.wmcloud.org/api/user"
MEDIAREQ_BASE = "https://wikimedia.org/api/rest_v1/metrics/mediarequests/per-file/all-referers/user"

USER_AGENT = (
    "CommonsFolio/1.1 "
    "(https://commonsfolio.toolforge.org; https://meta.wikimedia.org/wiki/User:Gkm563) "
    f"python-requests/{requests.__version__}"
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_INVALID_USER_CHARS_RE = re.compile(r"[#<>\[\]|\{\}/]")

# Noisy maintenance/license categories de-emphasized in topic chips (still searchable)
_MAINTENANCE_CAT_PREFIXES = (
    "cc-by",
    "cc-zero",
    "cc0",
    "gfdl",
    "self-published work",
    "creative commons",
    "pd-",
    "pages using ",
    "files ",
    "media ",
    "images ",
    "all ",
    "wikidata",
    "structured data",
    "missing sdc",
    "taken with ",
    "uploaded ",
    "quality images",
    "featured pictures",
    "valued images",
    "license ",
    "items with ",
)


def normalize_username(raw_user: str) -> str:
    """Normalizes and validates a Wikimedia Commons username."""
    clean = (raw_user or "").strip()
    clean = re.sub(r"^User\s*:\s*", "", clean, flags=re.IGNORECASE).strip()
    clean = clean.replace("_", " ")
    if not clean or len(clean) > 85 or _INVALID_USER_CHARS_RE.search(clean):
        raise ValueError("Enter a valid Wikimedia Commons username (e.g. Gkm563).")
    return clean[0].upper() + clean[1:] if len(clean) > 1 else clean.upper()


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    stripped = _HTML_TAG_RE.sub(" ", str(raw))
    unescaped = html.unescape(stripped)
    return re.sub(r"\s+", " ", unescaped).strip()


def _is_maintenance_category(cat_name: str) -> bool:
    low = cat_name.lower().strip()
    if any(low.startswith(p) for p in _MAINTENANCE_CAT_PREFIXES):
        return True
    if "missing sdc" in low or "uploaded with" in low or "taken on " in low:
        return True
    return False


def _parse_categories(raw_pipe_cats: str) -> List[str]:
    if not raw_pipe_cats:
        return []
    seen = set()
    out: List[str] = []
    for part in str(raw_pipe_cats).split("|"):
        c = part.strip()
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out


def _parse_assessments(raw_assessments: str) -> List[str]:
    if not raw_assessments:
        return []
    out: List[str] = []
    for part in str(raw_assessments).split("|"):
        val = part.strip().lower()
        if val and val not in out:
            out.append(val)
    return out


def _extract_camera_and_campaigns(all_cats: List[str], raw_license: str = "") -> Dict[str, Any]:
    """Extracts camera gear, upload tool, Wiki Loves campaigns, and fallback license from Commons categories."""
    camera = ""
    upload_tool = ""
    campaigns: List[str] = []
    seen_camp = set()
    inferred_license = (raw_license or "").strip()

    for cat in all_cats:
        low = cat.lower().strip()
        if not camera and low.startswith("taken with "):
            camera = cat[11:].strip()
        elif not upload_tool and low.startswith("uploaded with "):
            upload_tool = cat[14:].strip()
        elif not upload_tool and "commons event uploader" in low:
            upload_tool = "Commons Event Uploader"
        elif "wiki loves " in low or "wiki science competition" in low or "wikisource loves" in low:
            camp_name = re.sub(r"\s+in\s+[A-Z].*$", "", cat).strip()
            if camp_name and camp_name.lower() not in seen_camp:
                seen_camp.add(camp_name.lower())
                campaigns.append(camp_name)
        elif not inferred_license:
            if low.startswith("cc-by-sa-"):
                inferred_license = "CC BY-SA " + cat[9:].strip()
            elif low.startswith("cc-by-"):
                inferred_license = "CC BY " + cat[6:].strip()
            elif low in ("cc-zero", "cc0"):
                inferred_license = "CC0 1.0"

    return {
        "camera": camera,
        "upload_tool": upload_tool,
        "campaigns": campaigns,
        "license": inferred_license,
    }


def _parse_float_coord(raw_val: Any, min_v: float, max_v: float) -> Optional[float]:
    if raw_val is None or raw_val == "":
        return None
    try:
        num = round(float(str(raw_val).strip()), 6)
        if min_v <= num <= max_v:
            return num
    except (TypeError, ValueError):
        return None
    return None


def _mime_short(mime: str) -> str:
    m = (mime or "").lower()
    if "jpeg" in m or "jpg" in m:
        return "JPEG"
    if "png" in m:
        return "PNG"
    if "webp" in m:
        return "WEBP"
    if "tiff" in m:
        return "TIFF"
    if "svg" in m:
        return "SVG"
    if "pdf" in m:
        return "PDF"
    if "webm" in m or "ogg" in m or "video" in m:
        return "MEDIA"
    return (mime.split("/")[-1].upper() if "/" in m else "FILE")[:8]


def _format_tenure(iso_reg: str) -> str:
    """Computes human-readable tenure on Wikimedia Commons from ISO registration timestamp."""
    if not iso_reg:
        return ""
    try:
        reg_dt = datetime.strptime(iso_reg[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        now_dt = datetime.now(timezone.utc)
        days = max(0, (now_dt - reg_dt).days)
        years, rem_days = divmod(days, 365)
        months = rem_days // 30
        if years >= 1:
            return f"{years} yr{'s' if years > 1 else ''}" + (f" {months} mo" if months else "")
        if months >= 1:
            return f"{months} mo{'s' if months > 1 else ''}"
        return f"{days} day{'s' if days != 1 else ''}"
    except Exception:
        return ""


class CommonsUserExplorer:
    """Thread-safe, retry-hardened client for CommonsFolio portfolio, impact, and views."""

    def __init__(self, api_url: str = COMMONS_API_URL):
        self.api_url = api_url
        self.session = requests.Session()
        retry = Retry(
            total=3,
            connect=2,
            read=2,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=12, pool_maxsize=12)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _api_get_json(self, url: str, params: Optional[Dict[str, Any]] = None, timeout: int = 20) -> Dict[str, Any]:
        resp = self.session.get(url, params=params, timeout=timeout)
        resp.raise_for_status()
        try:
            payload = resp.json()
        except ValueError as exc:
            raise RuntimeError("Wikimedia returned an unexpected non-JSON response.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Wikimedia returned an invalid response structure.")
        if "error" in payload:
            err = payload["error"]
            raise RuntimeError(err.get("info") or err.get("code") or "Wikimedia API error.")
        return payload

    def _optional_get_json(self, url: str, params: Optional[Dict[str, Any]] = None, timeout: int = 6) -> Optional[Dict[str, Any]]:
        try:
            resp = self.session.get(url, params=params, timeout=timeout)
            if not resp.ok:
                return None
            data = resp.json()
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def fetch_user_info(self, raw_username: str) -> Dict[str, Any]:
        username = normalize_username(raw_username)
        payload = self._api_get_json(
            self.api_url,
            params={
                "action": "query",
                "list": "users",
                "ususers": username,
                "usprop": "editcount|registration|groups",
                "format": "json",
            },
            timeout=15,
        )
        users = (payload.get("query") or {}).get("users") or []
        if not users:
            raise ValueError(f"User '{username}' not found on Wikimedia Commons.")
        u = users[0]
        if u.get("missing") is not None or u.get("invalid") is not None:
            raise ValueError(f"User '{username}' does not exist on Wikimedia Commons.")

        canon = u.get("name") or username
        encoded_user = urllib.parse.quote(canon, safe="")

        # Enrich concurrently with global edits/wikis + XTools deleted/live/log stats (non-fatal if unavailable)
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_global = pool.submit(
                self._optional_get_json,
                self.api_url,
                {
                    "action": "query",
                    "meta": "globaluserinfo",
                    "guiuser": canon,
                    "guiprop": "editcount|groups|merged",
                    "format": "json",
                },
                6,
            )
            f_simple = pool.submit(
                self._optional_get_json,
                f"{XTOOLS_API_BASE}/simple_editcount/commons.wikimedia.org/{encoded_user}",
                None,
                7,
            )
            f_pages = pool.submit(
                self._optional_get_json,
                f"{XTOOLS_API_BASE}/pages_count/commons.wikimedia.org/{encoded_user}/6",
                None,
                7,
            )
            f_logs = pool.submit(
                self._optional_get_json,
                f"{XTOOLS_API_BASE}/log_counts/commons.wikimedia.org/{encoded_user}",
                None,
                7,
            )
            global_res = f_global.result()
            simple_res = f_simple.result()
            pages_res = f_pages.result()
            logs_res = f_logs.result()

        reg_full = u.get("registration") or ""
        reg_date = reg_full[:10]
        commons_edits = int(u.get("editcount") or 0)
        global_info = (global_res or {}).get("query", {}).get("globaluserinfo") or {}
        global_edits = global_info.get("editcount")
        home_wiki = global_info.get("home") or ""
        merged_accounts = global_info.get("merged") or []
        active_wikis = [
            {
                "wiki": m.get("wiki", ""),
                "url": m.get("url", ""),
                "editcount": int(m.get("editcount") or 0),
            }
            for m in merged_accounts
            if isinstance(m, dict) and int(m.get("editcount") or 0) > 0 and m.get("wiki")
        ]
        active_wikis.sort(key=lambda w: w["editcount"], reverse=True)
        registered_wikis_count = len(merged_accounts) if isinstance(merged_accounts, list) else 0

        live_edits = (simple_res or {}).get("live_edit_count")
        deleted_edits = (simple_res or {}).get("deleted_edit_count")
        if live_edits is not None and deleted_edits is not None:
            total_contribs = int(live_edits) + int(deleted_edits)
        else:
            total_contribs = commons_edits

        ns6 = ((pages_res or {}).get("counts") or {}).get("6") or {}
        total_files_created = ns6.get("count")
        deleted_files = ns6.get("deleted")
        live_files_est = (
            max(0, int(total_files_created) - int(deleted_files or 0))
            if total_files_created is not None
            else None
        )

        log_counts = (logs_res or {}).get("log_counts") or {}
        upload_logs = log_counts.get("upload-upload")
        overwrite_logs = log_counts.get("upload-overwrite")
        thanks_received = log_counts.get("thanks-thank")
        move_logs = log_counts.get("move-move")

        return {
            "username": canon,
            "userid": u.get("userid"),
            "editcount": commons_edits,
            "total_contributions": total_contribs,
            "deleted_edits": deleted_edits,
            "global_editcount": global_edits,
            "home_wiki": home_wiki,
            "active_wikis_count": len(active_wikis),
            "registered_wikis_count": registered_wikis_count,
            "top_wikis": active_wikis[:8],
            "total_files_created": total_files_created,
            "deleted_files": deleted_files,
            "live_files_estimate": live_files_est,
            "upload_logs": upload_logs,
            "overwrite_logs": overwrite_logs,
            "move_logs": move_logs,
            "thanks_received": thanks_received,
            "registration": reg_date,
            "tenure_text": _format_tenure(reg_date),
            "groups": [g for g in (u.get("groups") or []) if g not in ("*", "user")],
            "user_page_url": f"https://commons.wikimedia.org/wiki/User:{canon.replace(' ', '_')}",
            "list_files_url": f"https://commons.wikimedia.org/wiki/Special:ListFiles/{canon.replace(' ', '_')}",
        }

    def _enrich_metadata_batch(self, titles_chunk: List[str], thumb_width: int) -> Dict[str, Dict[str, Any]]:
        if not titles_chunk:
            return {}
        try:
            payload = self._api_get_json(
                self.api_url,
                params={
                    "action": "query",
                    "titles": "|".join(titles_chunk),
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiextmetadatafilter": "ImageDescription|Categories|DateTimeOriginal|Assessments|LicenseShortName|GPSLatitude|GPSLongitude",
                    "iiurlwidth": thumb_width,
                    "format": "json",
                },
                timeout=22,
            )
        except Exception:
            return {}

        pages = (payload.get("query") or {}).get("pages") or {}
        enriched: Dict[str, Dict[str, Any]] = {}
        for page in pages.values():
            title = page.get("title") or ""
            infos = page.get("imageinfo") or []
            if not title:
                continue
            ii = infos[0] if infos else {}
            ext = ii.get("extmetadata") or {}
            enriched[title] = {
                "pageid": page.get("pageid"),
                "thumburl": ii.get("thumburl") or "",
                "extmetadata": ext,
            }
        return enriched

    def fetch_uploads_chunk(
        self,
        raw_username: str,
        gaicontinue: str = "",
        limit: int = 250,
        thumb_width: int = 360,
    ) -> Dict[str, Any]:
        username = normalize_username(raw_username)
        safe_limit = max(20, min(500, int(limit or 250)))
        safe_thumb = max(160, min(640, int(thumb_width or 360)))

        params: Dict[str, Any] = {
            "action": "query",
            "list": "allimages",
            "aiuser": username,
            "aisort": "timestamp",
            "aidir": "descending",
            "ailimit": safe_limit,
            "aiprop": "url|timestamp|size|mime",
            "format": "json",
        }
        if gaicontinue:
            params["aicontinue"] = gaicontinue

        payload = self._api_get_json(self.api_url, params=params, timeout=25)
        raw_imgs = (payload.get("query") or {}).get("allimages") or []
        next_cont = (payload.get("continue") or {}).get("aicontinue") or ""

        titles = [
            f"File:{img['name']}" if not str(img.get("title") or "").startswith("File:") else img["title"]
            for img in raw_imgs
            if img.get("title") or img.get("name")
        ]
        chunks = [titles[i : i + 50] for i in range(0, len(titles), 50)]
        enriched_map: Dict[str, Dict[str, Any]] = {}
        if len(chunks) == 1:
            enriched_map.update(self._enrich_metadata_batch(chunks[0], safe_thumb))
        elif chunks:
            with ThreadPoolExecutor(max_workers=min(5, len(chunks))) as pool:
                for batch_res in pool.map(lambda ch: self._enrich_metadata_batch(ch, safe_thumb), chunks):
                    enriched_map.update(batch_res)

        items: List[Dict[str, Any]] = []
        for img in raw_imgs:
            title = img.get("title") or f"File:{img.get('name', '')}"
            if not title or title == "File:":
                continue
            extra = enriched_map.get(title, {})
            ext = extra.get("extmetadata") or {}
            raw_cats = (ext.get("Categories") or {}).get("value") or ""
            all_cats = _parse_categories(raw_cats)
            topic_cats = [c for c in all_cats if not _is_maintenance_category(c)]
            desc_raw = (ext.get("ImageDescription") or {}).get("value") or ""
            desc_clean = _clean_html_text(desc_raw)
            date_orig = _clean_html_text((ext.get("DateTimeOriginal") or {}).get("value") or "")
            assessments = _parse_assessments((ext.get("Assessments") or {}).get("value") or "")
            raw_lic = _clean_html_text((ext.get("LicenseShortName") or {}).get("value") or "")
            parsed_extra = _extract_camera_and_campaigns(all_cats, raw_lic)
            lat = _parse_float_coord((ext.get("GPSLatitude") or {}).get("value"), -90.0, 90.0)
            lon = _parse_float_coord((ext.get("GPSLongitude") or {}).get("value"), -180.0, 180.0)

            ts = img.get("timestamp") or ""
            width = int(img.get("width") or 0)
            height = int(img.get("height") or 0)
            size_bytes = int(img.get("size") or 0)
            mime = img.get("mime") or ""
            short_title = re.sub(r"^File:", "", title, flags=re.IGNORECASE)

            items.append({
                "pageid": extra.get("pageid") or title,
                "title": title,
                "short_title": short_title,
                "description": desc_clean,
                "categories": all_cats,
                "topic_categories": topic_cats,
                "assessments": assessments,
                "license": parsed_extra["license"],
                "camera": parsed_extra["camera"],
                "upload_tool": parsed_extra["upload_tool"],
                "campaigns": parsed_extra["campaigns"],
                "latitude": lat,
                "longitude": lon,
                "has_gps": lat is not None and lon is not None,
                "timestamp": ts,
                "upload_date": ts[:10],
                "upload_year": ts[:4] if len(ts) >= 4 and ts[:4].isdigit() else "",
                "date_taken": date_orig[:19],
                "width": width,
                "height": height,
                "megapixels": round((width * height) / 1_000_000, 2) if width and height else 0.0,
                "size": size_bytes,
                "mime": mime,
                "mime_short": _mime_short(mime),
                "url": img.get("url") or "",
                "thumburl": extra.get("thumburl") or img.get("url") or "",
                "descriptionurl": img.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
            })

        return {
            "username": username,
            "count": len(items),
            "items": items,
            "next_continue": next_cont,
            "has_more": bool(next_cont),
        }

    def _fetch_global_usage_batch(self, titles_chunk: List[str]) -> Dict[str, Dict[str, Any]]:
        if not titles_chunk:
            return {}
        try:
            payload = self._api_get_json(
                self.api_url,
                params={
                    "action": "query",
                    "titles": "|".join(titles_chunk),
                    "prop": "globalusage",
                    "gulimit": 100,
                    "guprop": "url|namespace",
                    "format": "json",
                },
                timeout=18,
            )
        except Exception:
            return {}

        pages = (payload.get("query") or {}).get("pages") or {}
        out: Dict[str, Dict[str, Any]] = {}
        for page in pages.values():
            title = page.get("title") or ""
            if not title:
                continue
            usages = page.get("globalusage") or []
            wikis = sorted({u.get("wiki", "") for u in usages if u.get("wiki")})
            out[title] = {
                "usage_count": len(usages),
                "wiki_count": len(wikis),
                "usages": [
                    {
                        "wiki": u.get("wiki", ""),
                        "title": u.get("title", ""),
                        "url": u.get("url", ""),
                    }
                    for u in usages[:12]
                ],
            }
        return out

    def fetch_global_usage(self, raw_titles: List[str]) -> Dict[str, Dict[str, Any]]:
        """Fetches cross-wiki usage counts & links for up to 100 File titles safely."""
        clean_titles: List[str] = []
        seen = set()
        for t in (raw_titles or []):
            s = str(t or "").strip()
            if not s:
                continue
            if not s.lower().startswith("file:"):
                s = f"File:{s}"
            if len(s) > 255 or s in seen:
                continue
            seen.add(s)
            clean_titles.append(s)
            if len(clean_titles) >= 100:
                break

        if not clean_titles:
            return {}

        chunks = [clean_titles[i : i + 25] for i in range(0, len(clean_titles), 25)]
        results: Dict[str, Dict[str, Any]] = {}
        if len(chunks) == 1:
            results.update(self._fetch_global_usage_batch(chunks[0]))
        else:
            with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
                for batch_res in pool.map(self._fetch_global_usage_batch, chunks):
                    results.update(batch_res)
        return results

    def _fetch_single_file_views(self, file_url: str, start_ymd: str, end_ymd: str) -> Dict[str, int]:
        """Fetches 24-month human image views via Wikimedia Mediarequests API."""
        if not file_url:
            return {"views_24m": 0, "views_last_month": 0}
        try:
            parsed = urllib.parse.urlparse(file_url)
            if parsed.netloc not in ("upload.wikimedia.org", "") or "/commons/" not in parsed.path:
                return {"views_24m": 0, "views_last_month": 0}
            enc_path = urllib.parse.quote(parsed.path, safe="")
            resp = self.session.get(
                f"{MEDIAREQ_BASE}/{enc_path}/monthly/{start_ymd}/{end_ymd}",
                timeout=8,
            )
            if resp.status_code == 404 or not resp.ok:
                return {"views_24m": 0, "views_last_month": 0}
            items = (resp.json() or {}).get("items") or []
            total = sum(int(m.get("requests") or 0) for m in items)
            last_m = int(items[-1].get("requests") or 0) if items else 0
            return {"views_24m": total, "views_last_month": last_m}
        except Exception:
            return {"views_24m": 0, "views_last_month": 0}

    def fetch_impact_stats(self, raw_items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """
        Fetches cross-wiki usage (`globalusage`) AND 24-month Wikimedia image views
        (`mediarequests` user traffic) concurrently for up to 40 files cleanly.
        """
        normalized: List[Dict[str, str]] = []
        seen = set()
        for entry in (raw_items or []):
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title") or "").strip()
            url = str(entry.get("url") or "").strip()
            if not title:
                continue
            if not title.lower().startswith("file:"):
                title = f"File:{title}"
            if len(title) > 255 or title in seen:
                continue
            seen.add(title)
            normalized.append({"title": title, "url": url})
            if len(normalized) >= 40:
                break

        if not normalized:
            return {}

        now_dt = datetime.now(timezone.utc)
        end_ymd = now_dt.strftime("%Y%m%d00")
        start_ymd = (now_dt - timedelta(days=730)).replace(day=1).strftime("%Y%m%d00")

        titles = [x["title"] for x in normalized]
        gu_chunks = [titles[i : i + 25] for i in range(0, len(titles), 25)]

        gu_map: Dict[str, Dict[str, Any]] = {}
        views_map: Dict[str, Dict[str, int]] = {}

        with ThreadPoolExecutor(max_workers=10) as pool:
            gu_futures = [pool.submit(self._fetch_global_usage_batch, ch) for ch in gu_chunks]
            view_futures = {
                x["title"]: pool.submit(self._fetch_single_file_views, x["url"], start_ymd, end_ymd)
                for x in normalized
            }
            for f in gu_futures:
                gu_map.update(f.result())
            for title, f in view_futures.items():
                views_map[title] = f.result()

        combined: Dict[str, Dict[str, Any]] = {}
        for title in titles:
            gu = gu_map.get(title, {"usage_count": 0, "wiki_count": 0, "usages": []})
            vw = views_map.get(title, {"views_24m": 0, "views_last_month": 0})
            combined[title] = {
                **gu,
                **vw,
            }
        return combined


CommonsFolioClient = CommonsUserExplorer
