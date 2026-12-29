"""
CommonsFolio Policy-Safe Curation & Bulk Category Engine.
Provides live Wikimedia Commons category autocomplete, existence checks,
keyword suggestions, non-destructive wikitext category injection/removal,
Dry-Run live diff previews, and circuit-broken 1-by-1 API edits.
"""

import re
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from core.commons_explorer import COMMONS_API_URL, USER_AGENT

_FORBIDDEN_CAT_CHARS_RE = re.compile(r"[#<>\[\]|\{\}]")
_UNCAT_TEMPLATE_RE = re.compile(
    r"(?:\n|^)\{\{\s*(?:[Uu]ncategorized|[Uu]ncat|[Cc]ategorize|[Cc]at\s+needed)[^}]*\}\}\s*(?=\n|$)",
    re.MULTILINE,
)
_CATEGORY_LINK_RE = re.compile(r"\[\[\s*[Cc]ategory\s*:\s*([^\]|]+?)(?:\|[^\]]*)?\]\]")

_SUGGEST_STOPWORDS = {
    "at", "in", "on", "of", "the", "and", "for", "with", "from", "to", "by", "during",
    "beside", "near", "event", "photo", "image", "img", "vid", "file", "jpg", "jpeg",
    "png", "webp", "tiff", "webm", "ogv", "session", "annual", "conference", "day",
}

SAFETY_STOP_CODES = {
    "blocked",
    "autoblocked",
    "globalblock",
    "ratelimited",
    "abusefilter-disallowed",
    "abusefilter-warning",
    "spamblacklist",
    "titleblacklist-forbidden",
    "captcha",
    "readonly",
    "permissiondenied",
    "assertuserfailed",
    "hookaborted",
}


class CurationSafetyError(Exception):
    """Raised when auth, block status, read-only wiki, or policy forbids an edit."""


def normalize_categories(raw_categories: Any) -> List[str]:
    """Parses comma/newline/list categories cleanly and strips Category: / [[...]]."""
    if isinstance(raw_categories, str):
        raw_list = re.split(r"[\n,;]+", raw_categories)
    elif isinstance(raw_categories, list):
        raw_list = [str(x) for x in raw_categories]
    else:
        return []

    seen = set()
    cleaned_out: List[str] = []
    for entry in raw_list:
        c = re.sub(r"^\[\[|\]\]$", "", str(entry or "").strip())
        c = re.sub(r"^Category\s*:\s*", "", c, flags=re.IGNORECASE)
        c = c.split("|", 1)[0]
        c = c.replace("_", " ")
        c = _FORBIDDEN_CAT_CHARS_RE.sub("", c)
        c = re.sub(r"\s+", " ", c).strip()
        if c and c.lower() not in seen:
            seen.add(c.lower())
            cleaned_out.append(c)
    return cleaned_out


def normalize_file_titles(raw_titles: Any, max_items: int = 50) -> List[str]:
    """Normalizes Wikimedia Commons File: titles safely up to `max_items`."""
    if not isinstance(raw_titles, list):
        return []
    seen = set()
    out: List[str] = []
    for raw in raw_titles:
        s = str(raw or "").strip()
        if not s or len(s) > 255:
            continue
        if not s.lower().startswith("file:"):
            s = f"File:{s}"
        if s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
        if len(out) >= max_items:
            break
    return out


def apply_categories_to_wikitext(
    wikitext: str,
    add_categories: List[str],
    remove_categories: Optional[List[str]] = None,
    strip_uncat: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    """
    Pure wikitext transformer that adds missing categories, optionally removes
    specified categories, and strips {{Uncategorized}} when adding real categories.
    """
    orig = wikitext or ""
    to_remove = {c.lower() for c in normalize_categories(remove_categories or [])}
    to_add = [c for c in normalize_categories(add_categories) if c.lower() not in to_remove]

    existing_matches = list(_CATEGORY_LINK_RE.finditer(orig))
    existing_lower = {re.sub(r"\s+", " ", m.group(1).replace("_", " ")).strip().lower() for m in existing_matches}

    updated = orig
    removed_list: List[str] = []
    if to_remove:
        def _strip_match(m):
            cat_name = re.sub(r"\s+", " ", m.group(1).replace("_", " ")).strip()
            if cat_name.lower() in to_remove:
                removed_list.append(cat_name)
                return ""
            return m.group(0)

        updated = _CATEGORY_LINK_RE.sub(_strip_match, updated)
        updated = re.sub(r"\n{3,}", "\n\n", updated)

    remaining_lower = {
        re.sub(r"\s+", " ", m.group(1).replace("_", " ")).strip().lower()
        for m in _CATEGORY_LINK_RE.finditer(updated)
    }

    added_list: List[str] = []
    for cat in to_add:
        if cat.lower() not in remaining_lower:
            added_list.append(cat)
            remaining_lower.add(cat.lower())

    uncat_stripped = False
    if added_list and strip_uncat:
        before_uncat = updated
        updated = _UNCAT_TEMPLATE_RE.sub("\n", updated)
        uncat_stripped = updated != before_uncat

    if added_list:
        cat_lines = "\n".join(f"[[Category:{c}]]" for c in added_list)
        base = updated.rstrip()
        if base:
            updated = f"{base}\n{cat_lines}\n"
        else:
            updated = f"{cat_lines}\n"

    changed = updated.strip() != orig.strip()
    return updated, {
        "changed": changed,
        "added": added_list,
        "removed": removed_list,
        "already_present": [c for c in to_add if c.lower() in existing_lower],
        "uncat_stripped": uncat_stripped,
    }


def _new_commons_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT})
    return s


def search_commons_categories(prefix: str, limit: int = 12, session: Optional[requests.Session] = None) -> List[str]:
    """Autocompletes real Commons categories via prefix and Category namespace search."""
    clean = re.sub(r"^Category\s*:\s*", "", (prefix or "").strip(), flags=re.IGNORECASE).strip()
    if len(clean) < 2:
        return []
    cap = max(1, min(25, int(limit or 12)))
    sess = session or _new_commons_session()
    seen = set()
    merged: List[str] = []

    def _add(name: str):
        norm = re.sub(r"^Category\s*:\s*", "", str(name or "").strip(), flags=re.IGNORECASE).strip()
        if norm and norm.lower() not in seen and len(merged) < cap:
            seen.add(norm.lower())
            merged.append(norm)

    try:
        r1 = sess.get(
            COMMONS_API_URL,
            params={"action": "query", "list": "allcategories", "acprefix": clean, "aclimit": cap, "format": "json"},
            timeout=10,
        )
        if r1.ok:
            for c in (r1.json().get("query") or {}).get("allcategories") or []:
                if c.get("*"):
                    _add(c["*"])
    except Exception:
        pass

    if len(merged) < cap:
        try:
            r2 = sess.get(
                COMMONS_API_URL,
                params={"action": "query", "list": "search", "srsearch": clean, "srnamespace": 14, "srlimit": cap, "format": "json"},
                timeout=10,
            )
            if r2.ok:
                for h in (r2.json().get("query") or {}).get("search") or []:
                    if h.get("title"):
                        _add(h["title"])
        except Exception:
            pass

    return merged


def check_categories_exist(raw_categories: Any, session: Optional[requests.Session] = None) -> Dict[str, List[str]]:
    """Checks which Commons categories already exist vs are red-links (missing)."""
    cats = normalize_categories(raw_categories)
    if not cats:
        return {"existing": [], "missing": []}
    sess = session or _new_commons_session()
    existing: List[str] = []
    missing: List[str] = []
    for i in range(0, len(cats), 50):
        chunk = cats[i : i + 50]
        r = sess.get(
            COMMONS_API_URL,
            params={"action": "query", "titles": "|".join(f"Category:{c}" for c in chunk), "format": "json"},
            timeout=12,
        )
        r.raise_for_status()
        pages = (r.json().get("query") or {}).get("pages") or {}
        for page in pages.values():
            clean = re.sub(r"^Category\s*:\s*", "", page.get("title") or "", flags=re.IGNORECASE).strip()
            if not clean:
                continue
            if "missing" in page:
                missing.append(clean)
            else:
                existing.append(clean)
    return {"existing": existing, "missing": missing}


def suggest_categories_for_text(raw_text: str, limit: int = 10, session: Optional[requests.Session] = None) -> List[str]:
    """Extracts meaningful keywords from selected filenames/descriptions to suggest Commons categories."""
    text = re.sub(r"\.[a-z0-9]{2,5}\b", " ", str(raw_text or ""), flags=re.IGNORECASE)
    text = re.sub(r"[#<>\[\]|\{\}/\\:_,;()]+", " ", text)
    tokens = [
        t.strip() for t in text.split()
        if len(t.strip()) >= 3 and t.strip().lower() not in _SUGGEST_STOPWORDS and not t.strip().isdigit()
    ]
    queries: List[str] = []
    if len(tokens) >= 2:
        queries.append(f"{tokens[0]} {tokens[1]}")
    for tok in tokens:
        if tok not in queries and len(queries) < 4:
            queries.append(tok)
    m_yr = re.search(r"\b([A-Za-z]{2,12}\s+20\d{2})\b", text)
    if m_yr and m_yr.group(1) not in queries:
        queries.insert(0, m_yr.group(1))

    sess = session or _new_commons_session()
    seen = set()
    suggestions: List[str] = []
    for q in queries[:4]:
        for cat in search_commons_categories(q, limit=5, session=sess):
            low = cat.lower()
            if any(skip in low for skip in ("missing sdc", "cc-", "self-published", "uploaded with")):
                continue
            if low not in seen:
                seen.add(low)
                suggestions.append(cat)
                if len(suggestions) >= limit:
                    return suggestions
    return suggestions


def preview_bulk_category_edits(
    raw_titles: List[str],
    add_categories: Any,
    remove_categories: Any = None,
    session: Optional[requests.Session] = None,
) -> Dict[str, Any]:
    """
    Fetches live wikitext for selected Commons files and builds a non-destructive
    dry-run diff preview without touching any wiki pages.
    """
    titles = normalize_file_titles(raw_titles, max_items=40)
    add_cats = normalize_categories(add_categories)
    rem_cats = normalize_categories(remove_categories or [])
    if not titles:
        raise ValueError("Select at least one Wikimedia Commons file.")
    if not add_cats and not rem_cats:
        raise ValueError("Enter at least one category to add or remove.")

    sess = session or _new_commons_session()
    cat_status = check_categories_exist(add_cats, session=sess) if add_cats else {"existing": [], "missing": []}

    pages_by_title: Dict[str, Dict[str, Any]] = {}
    norm_map: Dict[str, str] = {}
    for i in range(0, len(titles), 25):
        chunk = titles[i : i + 25]
        r = sess.get(
            COMMONS_API_URL,
            params={
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions",
                "rvprop": "content|ids|timestamp",
                "rvslots": "main",
                "format": "json",
            },
            timeout=20,
        )
        r.raise_for_status()
        q = r.json().get("query") or {}
        for n in q.get("normalized") or []:
            if "from" in n and "to" in n:
                norm_map[n["from"].lower()] = n["to"]
        for page in (q.get("pages") or {}).values():
            t = page.get("title") or ""
            if t:
                pages_by_title[t.lower()] = page

    results: List[Dict[str, Any]] = []
    will_update = 0
    already_ok = 0
    missing_pages = 0

    for t in titles:
        resolved = norm_map.get(t.lower(), t)
        page = pages_by_title.get(resolved.lower())
        if not page or "missing" in page:
            missing_pages += 1
            results.append({"title": t, "action": "MISSING_PAGE", "changed": False, "added": [], "removed": [], "uncat_stripped": False})
            continue
        revs = page.get("revisions") or []
        rev = revs[0] if revs else {}
        content = ((rev.get("slots") or {}).get("main") or {}).get("*") or rev.get("*") or ""
        new_wt, meta = apply_categories_to_wikitext(content, add_cats, rem_cats, strip_uncat=True)
        if meta["changed"]:
            will_update += 1
            action = "WILL_UPDATE"
        else:
            already_ok += 1
            action = "NO_CHANGE"
        results.append({
            "title": page.get("title") or resolved,
            "pageid": page.get("pageid"),
            "revid": rev.get("revid"),
            "basetimestamp": rev.get("timestamp") or "",
            "action": action,
            "changed": meta["changed"],
            "added": meta["added"],
            "removed": meta["removed"],
            "uncat_stripped": meta["uncat_stripped"],
            "preview_tail": "\n".join(new_wt.strip().splitlines()[-6:]),
        })

    return {
        "total": len(results),
        "will_update_count": will_update,
        "no_change_count": already_ok,
        "missing_count": missing_pages,
        "categories_existing": cat_status["existing"],
        "categories_missing": cat_status["missing"],
        "items": results,
    }


def _authenticate_edit_session(
    auth_mode: str,
    oauth_token: str = "",
    bot_username: str = "",
    bot_password: str = "",
) -> Tuple[requests.Session, Dict[str, Any]]:
    """Authenticates ephemerally in RAM (never stored on disk) and enforces safety checks."""
    sess = _new_commons_session()
    mode = (auth_mode or "oauth2").strip().lower()
    if mode == "oauth2":
        tok = (oauth_token or "").strip()
        if not tok:
            raise CurationSafetyError("OAuth 2.0 access token is required.")
        sess.headers.update({"Authorization": f"Bearer {tok}"})
    elif mode == "botpassword":
        u = (bot_username or "").strip()
        p = (bot_password or "").strip()
        if not u or not p:
            raise CurationSafetyError("BotPassword username and password are required.")
        if "@" not in u:
            raise CurationSafetyError(
                "Use a BotPassword username containing '@' (e.g. Gkm563@BotName) from Special:BotPasswords — never your main password."
            )
        r_tok = sess.get(
            COMMONS_API_URL,
            params={"action": "query", "meta": "tokens", "type": "login", "format": "json"},
            timeout=15,
        )
        r_tok.raise_for_status()
        ltok = ((r_tok.json().get("query") or {}).get("tokens") or {}).get("logintoken")
        if not ltok:
            raise CurationSafetyError("Could not retrieve MediaWiki login token.")
        r_lg = sess.post(
            COMMONS_API_URL,
            data={"action": "login", "lgname": u, "lgpassword": p, "lgtoken": ltok, "format": "json"},
            timeout=15,
        )
        r_lg.raise_for_status()
        lg = r_lg.json().get("login") or {}
        if lg.get("result") != "Success":
            raise CurationSafetyError(f"Login failed: {lg.get('reason') or lg.get('result')}")
    else:
        raise CurationSafetyError(f"Unsupported auth mode '{mode}'.")

    r_ui = sess.get(
        COMMONS_API_URL,
        params={
            "action": "query",
            "meta": "userinfo|siteinfo",
            "uiprop": "groups|rights|blockinfo|hasmsg",
            "assert": "user",
            "format": "json",
        },
        timeout=15,
    )
    r_ui.raise_for_status()
    payload = r_ui.json()
    if "error" in payload:
        raise CurationSafetyError(payload["error"].get("info") or "Authentication failed.")
    general = (payload.get("query") or {}).get("general") or {}
    if general.get("readonly"):
        raise CurationSafetyError("Wikimedia Commons is currently read-only. Editing halted.")
    ui = (payload.get("query") or {}).get("userinfo") or {}
    if ui.get("anon") is not None:
        raise CurationSafetyError("Account session is not logged in.")
    if ui.get("blockid"):
        raise CurationSafetyError(f"Account is blocked ({ui.get('blockreason', 'check account')}). Halted.")
    if "edit" not in (ui.get("rights") or []):
        raise CurationSafetyError("Token/BotPassword lacks 'edit' permission (grant 'Edit existing pages').")

    r_csrf = sess.get(
        COMMONS_API_URL,
        params={"action": "query", "meta": "tokens", "type": "csrf", "assert": "user", "format": "json"},
        timeout=15,
    )
    r_csrf.raise_for_status()
    csrf = ((r_csrf.json().get("query") or {}).get("tokens") or {}).get("csrftoken")
    if not csrf:
        raise CurationSafetyError("Could not obtain CSRF token from Wikimedia Commons.")

    return sess, {
        "username": ui.get("name"),
        "csrf_token": csrf,
        "had_unread_msg": bool(ui.get("messages")),
    }


def apply_category_batch_to_commons(
    raw_titles: List[str],
    add_categories: Any,
    remove_categories: Any = None,
    auth_mode: str = "oauth2",
    oauth_token: str = "",
    bot_username: str = "",
    bot_password: str = "",
    delay_sec: float = 2.0,
) -> Dict[str, Any]:
    """
    Applies category updates 1-by-1 cleanly to selected Commons files (max 25 per API call)
    with assert=user, maxlag=5, conflict-safe basetimestamp, and auto-uncat cleanup.
    """
    titles = normalize_file_titles(raw_titles, max_items=25)
    add_cats = normalize_categories(add_categories)
    rem_cats = normalize_categories(remove_categories or [])
    if not titles:
        raise ValueError("Select at least one Wikimedia Commons file.")
    if not add_cats and not rem_cats:
        raise ValueError("Specify at least one category to add or remove.")

    sess, ctx = _authenticate_edit_session(
        auth_mode=auth_mode,
        oauth_token=oauth_token,
        bot_username=bot_username,
        bot_password=bot_password,
    )

    preview = preview_bulk_category_edits(titles, add_cats, rem_cats, session=sess)
    results: List[Dict[str, Any]] = []
    edited_count = 0
    skipped_count = 0
    error_count = 0
    halted_reason = ""

    # Fetch full wikitext map once per batch cleanly
    pages_content: Dict[str, Tuple[str, str]] = {}
    for i in range(0, len(titles), 25):
        chunk = titles[i : i + 25]
        r = sess.get(
            COMMONS_API_URL,
            params={
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions",
                "rvprop": "content|timestamp",
                "rvslots": "main",
                "format": "json",
            },
            timeout=20,
        )
        r.raise_for_status()
        for page in ((r.json().get("query") or {}).get("pages") or {}).values():
            t = page.get("title") or ""
            revs = page.get("revisions") or []
            rev = revs[0] if revs else {}
            wt = ((rev.get("slots") or {}).get("main") or {}).get("*") or rev.get("*") or ""
            if t and "missing" not in page:
                pages_content[t.lower()] = (wt, rev.get("timestamp") or "")

    summary_parts = []
    if add_cats:
        summary_parts.append(" ".join(f"+[[Category:{c}]]" for c in add_cats[:4]))
    if rem_cats:
        summary_parts.append(" ".join(f"-[[Category:{c}]]" for c in rem_cats[:4]))
    edit_summary = f"CommonsFolio curation: {' '.join(summary_parts)}"

    first_edit_done = False
    for entry in preview["items"]:
        title = entry["title"]
        if not entry["changed"]:
            skipped_count += 1
            results.append({"title": title, "status": "SKIPPED", "added": [], "removed": []})
            continue

        cur_wt, base_ts = pages_content.get(title.lower(), ("", ""))
        if not cur_wt:
            skipped_count += 1
            results.append({"title": title, "status": "SKIPPED_MISSING", "added": [], "removed": []})
            continue

        new_wt, meta = apply_categories_to_wikitext(cur_wt, add_cats, rem_cats, strip_uncat=True)
        if not meta["changed"]:
            skipped_count += 1
            results.append({"title": title, "status": "SKIPPED", "added": [], "removed": []})
            continue

        if first_edit_done and delay_sec > 0:
            time.sleep(max(1.5, float(delay_sec)))

        edit_data: Dict[str, Any] = {
            "action": "edit",
            "format": "json",
            "title": title,
            "text": new_wt,
            "summary": edit_summary,
            "nocreate": 1,
            "assert": "user",
            "maxlag": 5,
            "token": ctx["csrf_token"],
        }
        if base_ts:
            edit_data["basetimestamp"] = base_ts

        r_ed = sess.post(COMMONS_API_URL, data=edit_data, timeout=25)
        r_ed.raise_for_status()
        ed_payload = r_ed.json()
        first_edit_done = True

        if "error" in ed_payload:
            err = ed_payload["error"]
            code = err.get("code", "")
            info = err.get("info", "Edit error")
            if code in SAFETY_STOP_CODES:
                halted_reason = f"Safety stop ({code}): {info}"
                results.append({"title": title, "status": "SAFETY_STOP", "error": halted_reason})
                error_count += 1
                break
            error_count += 1
            results.append({"title": title, "status": "ERROR", "error": f"{code}: {info}"})
            continue

        ed_res = ed_payload.get("edit") or {}
        if ed_res.get("result") == "Success":
            edited_count += 1
            results.append({
                "title": title,
                "status": "EDITED",
                "newrevid": ed_res.get("newrevid"),
                "added": meta["added"],
                "removed": meta["removed"],
                "uncat_stripped": meta["uncat_stripped"],
                "url": f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
            })
        else:
            error_count += 1
            results.append({"title": title, "status": "FAILED", "error": str(ed_res)})

    return {
        "username": ctx["username"],
        "edited_count": edited_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
        "halted_reason": halted_reason,
        "items": results,
    }
