"""Pure portfolio & upload streak analytics helpers for CommonsFolio."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional


def _parse_iso_day(raw_ts: Any) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp or YYYY-MM-DD prefix into a UTC date."""
    if not isinstance(raw_ts, str):
        return None
    day_str = raw_ts.strip()[:10]
    if len(day_str) != 10:
        return None
    try:
        return datetime.strptime(day_str, "%Y-%m-%d")
    except ValueError:
        return None


def compute_upload_streak(
    timestamps: Iterable[str],
    reference_day: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute highest consecutive upload day streak, active streak, and active days."""
    day_counts: Counter = Counter()
    for ts in timestamps or ():
        parsed = _parse_iso_day(ts)
        if parsed is not None:
            day_counts[parsed] += 1

    if not day_counts:
        return {
            "active_days": 0,
            "highest_streak_days": 0,
            "highest_streak_start": "",
            "highest_streak_end": "",
            "current_streak_days": 0,
            "peak_day": "",
            "peak_day_uploads": 0,
        }

    sorted_days = sorted(day_counts.keys())
    best_len = 1
    best_start = sorted_days[0]
    best_end = sorted_days[0]

    run_len = 1
    run_start = sorted_days[0]
    for idx in range(1, len(sorted_days)):
        prev_day = sorted_days[idx - 1]
        cur_day = sorted_days[idx]
        if (cur_day - prev_day) == timedelta(days=1):
            run_len += 1
        else:
            run_len = 1
            run_start = cur_day
        if run_len > best_len or (run_len == best_len and cur_day > best_end):
            best_len = run_len
            best_start = run_start
            best_end = cur_day

    today = (reference_day or datetime.now(timezone.utc).replace(tzinfo=None)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    yesterday = today - timedelta(days=1)
    latest_day = sorted_days[-1]
    current_streak = 0
    if latest_day in (today, yesterday):
        cursor = latest_day
        day_set = set(sorted_days)
        while cursor in day_set:
            current_streak += 1
            cursor -= timedelta(days=1)

    peak_day_dt, peak_uploads = max(day_counts.items(), key=lambda kv: (kv[1], kv[0]))

    return {
        "active_days": len(sorted_days),
        "highest_streak_days": best_len,
        "highest_streak_start": best_start.strftime("%Y-%m-%d"),
        "highest_streak_end": best_end.strftime("%Y-%m-%d"),
        "current_streak_days": current_streak,
        "peak_day": peak_day_dt.strftime("%Y-%m-%d"),
        "peak_day_uploads": peak_uploads,
    }


def summarize_portfolio(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate storage, format, resolution, license, camera, campaign, GPS, and topic stats."""
    if not items:
        return {
            "total_files": 0,
            "total_bytes": 0,
            "total_megabytes": 0.0,
            "high_res_4k_count": 0,
            "assessed_count": 0,
            "geotagged_count": 0,
            "geotagged_pct": 0.0,
            "with_description_count": 0,
            "description_coverage_pct": 0.0,
            "formats": {},
            "licenses": {},
            "cameras": {},
            "campaigns": {},
            "years": {},
            "top_topics": [],
            "streak": compute_upload_streak([]),
        }

    formats: Counter = Counter()
    licenses: Counter = Counter()
    cameras: Counter = Counter()
    campaigns: Counter = Counter()
    years: Counter = Counter()
    topics: Counter = Counter()
    timestamps: List[str] = []
    total_bytes = 0
    high_res_count = 0
    assessed_count = 0
    geotagged_count = 0
    described_count = 0

    for item in items:
        if not isinstance(item, dict):
            continue
        size = item.get("size") or 0
        if isinstance(size, (int, float)) and size > 0:
            total_bytes += int(size)

        width = item.get("width") or 0
        height = item.get("height") or 0
        mp = item.get("megapixels") or 0
        if (isinstance(width, (int, float)) and width >= 3840) or (
            isinstance(height, (int, float)) and height >= 2160
        ) or (isinstance(mp, (int, float)) and mp >= 8.0):
            high_res_count += 1

        if item.get("assessments"):
            assessed_count += 1

        if item.get("has_gps") or (item.get("latitude") is not None and item.get("longitude") is not None):
            geotagged_count += 1

        desc = (item.get("description") or "").strip()
        if desc:
            described_count += 1

        fmt = (item.get("mime_short") or "FILE").strip().upper()
        formats[fmt] += 1

        lic = (item.get("license") or "").strip()
        if lic:
            licenses[lic] += 1

        cam = (item.get("camera") or "").strip()
        if cam:
            cameras[cam] += 1

        for camp in item.get("campaigns") or []:
            if isinstance(camp, str) and camp.strip():
                campaigns[camp.strip()] += 1

        yr = str(item.get("upload_year") or "").strip()
        if yr:
            years[yr] += 1

        ts = item.get("timestamp")
        if isinstance(ts, str) and ts:
            timestamps.append(ts)

        for cat in item.get("topic_categories") or []:
            if isinstance(cat, str) and cat.strip():
                topics[cat.strip()] += 1

    count = len(items)
    return {
        "total_files": count,
        "total_bytes": total_bytes,
        "total_megabytes": round(total_bytes / (1024 * 1024), 2),
        "high_res_4k_count": high_res_count,
        "assessed_count": assessed_count,
        "geotagged_count": geotagged_count,
        "geotagged_pct": round((geotagged_count / count) * 100, 1) if count else 0.0,
        "with_description_count": described_count,
        "description_coverage_pct": round((described_count / count) * 100, 1) if count else 0.0,
        "formats": dict(formats.most_common()),
        "licenses": dict(licenses.most_common(10)),
        "cameras": dict(cameras.most_common(10)),
        "campaigns": dict(campaigns.most_common(10)),
        "years": dict(sorted(years.items(), reverse=True)),
        "top_topics": [{"name": k, "count": v} for k, v in topics.most_common(12)],
        "streak": compute_upload_streak(timestamps),
    }
