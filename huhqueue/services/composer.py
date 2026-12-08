"""Composer v2 service: one call that tells a person (or an agent) everything about a draft before they schedule it.

`preflight()` runs the same per-network validation as `/api/validate`, and adds for every selected channel:
- counters as the network counts them (X weighted: links 23, emoji 2; Meta/TikTok UTF-16; YouTube bytes), the limit,
  hashtags against the network's hard cap and the house style;
- for issues we can repair, a ready-to-apply `fix` (the new caption, or the option to set), so the UI shows a
  one-click "Fix" next to the problem and an agent can apply the same patch.

`schedule_many()` is the bulk "same post at several times" action. The duplicate guard still applies: a media file or
topic is never posted twice to one channel, so repeating a media post should use a recurring automation instead
(the answer says so per time).
"""
from __future__ import annotations

from ..connectors.base import HASHTAG_RE, MENTION_RE, count_hashtags, split_thread, utf16_len
from . import posts as posts_svc
from .unfurl import first_url

MAX_CHANNELS = 50
MAX_MEDIA = 35
MAX_TIMES = 20
MAX_TEXT = 100_000
HARD_HASHTAGS = {"instagram": 30, "tiktok": 100, "youtube": 60}
PostError = posts_svc.PostError


def _bad(msg: str):
    raise PostError(400, msg)


def _str_list(v, name: str, cap: int) -> list[str]:
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) and 0 < len(x) <= 200 for x in v):
        _bad(f"'{name}' must be a list of ids")
    if len(v) > cap:
        _bad(f"'{name}' takes at most {cap} items")
    return v


def check_payload(payload) -> dict:
    """400 for wrong JSON types (never a 500), capped lists. Returns the payload."""
    if not isinstance(payload, dict):
        _bad("Send a JSON object")
    for k in ("caption", "topic_key", "campaign", "timezone", "scheduled_at", "when", "note"):
        v = payload.get(k)
        if v is not None and not isinstance(v, str):
            _bad(f"'{k}' must be a string")
    if len(payload.get("caption") or "") > MAX_TEXT:
        _bad("The caption is too long")
    _str_list(payload.get("channel_ids"), "channel_ids", MAX_CHANNELS)
    _str_list(payload.get("media_ids"), "media_ids", MAX_MEDIA)
    _str_list(payload.get("tags"), "tags", 50)
    if payload.get("options") is not None and not isinstance(payload["options"], dict):
        _bad("'options' must be an object")
    chans = payload.get("channels")
    if chans is not None:
        if not isinstance(chans, list) or len(chans) > MAX_CHANNELS:
            _bad(f"'channels' must be a list of at most {MAX_CHANNELS} objects")
        for c in chans:
            if not isinstance(c, dict) or not isinstance(c.get("channel_id"), str):
                _bad("Each entry in 'channels' needs a 'channel_id' string")
            if c.get("caption") is not None and not isinstance(c["caption"], str):
                _bad("'channels[].caption' must be a string")
            if c.get("options") is not None and not isinstance(c["options"], dict):
                _bad("'channels[].options' must be an object")
            if c.get("media_ids") is not None:
                _str_list(c["media_ids"], "channels[].media_ids", MAX_MEDIA)
    return payload


def counter(provider: str, options: dict | None = None):
    """(length function, how it counts) for a network."""
    if provider == "x":
        from ..connectors.x import weighted_len
        return weighted_len, "x_weighted"
    if provider == "youtube":
        return (lambda t: len((t or "").encode("utf-8"))), "bytes"
    if provider in ("linkedin", "linkedin_page"):
        return (lambda t: len(t or "")), "chars"
    return utf16_len, "utf16"


def limit_for(core, provider: str, options: dict) -> int:
    conn = core.connector(provider)
    if provider == "x" and (options or {}).get("long_post"):
        from ..connectors.x import LONG_TEXT_LIMIT
        return LONG_TEXT_LIMIT
    return int(conn.caption_limit)


def trim_to(text: str, limit: int, length=len, ellipsis: str = "\u2026") -> str:
    """Longest prefix that fits with an ellipsis, cut at a word boundary when one is close."""
    text = text or ""
    if length(text) <= limit:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if length(text[:mid].rstrip() + ellipsis) <= limit:
            lo = mid
        else:
            hi = mid - 1
    cut = text[:lo]
    sp = max(cut.rfind(" "), cut.rfind("\n"))
    if sp >= max(1, lo - 40):
        cut = cut[:sp]
    return cut.rstrip() + ellipsis


def keep_hashtags(text: str, keep: int) -> str:
    """Drop every hashtag after the first `keep`, tidying the spaces they leave behind."""
    import re
    n = 0

    def sub(m):
        nonlocal n
        n += 1
        return m.group(0) if n <= keep else ""
    out = HASHTAG_RE.sub(sub, text or "")
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"[ \t]+\n", "\n", out)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def counters(core, ch, caption: str, options: dict) -> dict:
    length, how = counter(ch.provider, options)
    lim = limit_for(core, ch.provider, options)
    n = length(caption or "")
    house = int(core.prefs().get("hashtag_limit", 5))
    tags = count_hashtags(caption)
    hard = HARD_HASHTAGS.get(ch.provider)
    return {"chars": n, "limit": lim, "remaining": lim - n, "over": n > lim, "counting": how,
            "hashtags": tags, "hashtag_limit": hard, "house_hashtag_limit": house,
            "mentions": len(MENTION_RE.findall(caption or ""))}


def fixes_for(core, ch, issue: dict, caption: str, options: dict) -> list[dict]:
    code = issue.get("code") or ""
    conn = core.connector(ch.provider)
    length, _ = counter(ch.provider, options)
    out: list[dict] = []
    if code == "caption_too_long":
        lim = limit_for(core, ch.provider, options)
        if ch.provider == "youtube":
            lim = min(lim, 5000)
        out.append({"kind": "caption", "label": f"Trim to {lim} characters", "caption": trim_to(caption, lim, length)})
        caps = conn.capabilities or {}
        if caps.get("threads"):
            parts = split_thread(caption, int(caps.get("thread_limit") or lim), length)
            if len(parts) > 1:
                out.append({"kind": "thread", "label": f"Split into a thread of {len(parts)}", "caption": parts[0],
                            "thread": parts[1:]})
    elif code in ("too_many_hashtags", "brand_hashtags"):
        keep = HARD_HASHTAGS.get(ch.provider, 30) if code == "too_many_hashtags" else int(core.prefs().get("hashtag_limit", 5))
        out.append({"kind": "caption", "label": f"Keep the first {keep} hashtags", "caption": keep_hashtags(caption, keep)})
    elif code == "title_required" and (caption or "").strip():
        first = (caption.strip().splitlines() or [""])[0].strip().replace("<", "").replace(">", "")
        out.append({"kind": "option", "label": "Use the first line as the title", "key": "yt_title", "value": first[:100]})
    elif code == "title_too_long" and ch.provider == "youtube":
        out.append({"kind": "option", "label": "Shorten the title to 100", "key": "yt_title",
                    "value": trim_to(str(options.get("yt_title") or ""), 100)})
    elif code == "angle_brackets_title":
        out.append({"kind": "option", "label": "Remove < and >", "key": "yt_title",
                    "value": str(options.get("yt_title") or "").replace("<", "").replace(">", "")})
    elif code == "feed_needs_image":
        out.append({"kind": "option", "label": "Post it as a Reel", "key": "ig_type", "value": "reel"})
    elif code == "collaborators_story":
        out.append({"kind": "option", "label": "Remove collaborators", "key": "collaborators", "value": ""})
    for f in out:
        f["channel_id"] = ch.id
    return out


def preflight(core, payload: dict) -> dict:
    check_payload(payload)
    refs = payload.get("channel_ids") or []
    out: dict = {}
    errors = warnings = 0
    with core.db.session() as s:
        chans = posts_svc.resolve_channels(s, refs) if refs else []
        per = {c.get("channel_id"): c for c in payload.get("channels") or []}
        base = posts_svc.load_media(s, payload.get("media_ids") or [])
        for ch in chans:
            spec = per.get(ch.id, {})
            medias = posts_svc.load_media(s, spec["media_ids"]) if spec.get("media_ids") is not None else base
            cap = spec.get("caption") if spec.get("caption") is not None else (payload.get("caption") or "")
            opts = posts_svc._merge_options(core, ch, {**(payload.get("options") or {}), **(spec.get("options") or {})})
            issues = posts_svc.validate_one(core, ch, cap, medias, opts, payload.get("topic_key") or "",
                                            exclude_target_id=payload.get("target_id") if isinstance(payload.get("target_id"), str) else None)
            for i in issues:
                i["fixes"] = fixes_for(core, ch, i, cap, opts)
            e = sum(1 for i in issues if i["level"] == "error")
            w = sum(1 for i in issues if i["level"] == "warning")
            errors, warnings = errors + e, warnings + w
            out[ch.id] = {"channel_id": ch.id, "provider": ch.provider, "username": ch.username,
                          "custom_caption": spec.get("caption") is not None, "counters": counters(core, ch, cap, opts),
                          "issues": issues, "errors": e, "warnings": w}
    link = first_url(payload.get("caption") or "")
    return {"ok": errors == 0 and bool(out), "errors": errors, "warnings": warnings, "channels": out,
            "link": link or None, "checked": len(out)}


def schedule_many(core, payload: dict, source: str, approval_by: str | None) -> dict:
    """The same post (with its per-network variants) at several custom times: one post per time."""
    check_payload(payload)
    times = payload.get("times")
    if not isinstance(times, list) or not times or not all(isinstance(t, str) and t.strip() for t in times):
        _bad("'times' must be a non-empty list of date-times")
    if len(times) > MAX_TIMES:
        _bad(f"'times' takes at most {MAX_TIMES} date-times")
    if len(set(times)) != len(times):
        _bad("Each time can only be used once")
    if not payload.get("channel_ids"):
        _bad("Pick at least one channel ('channel_ids')")
    results = []
    for at in times:
        body = {**payload, "when": "custom", "scheduled_at": at}
        body.pop("times", None)
        try:
            r = posts_svc.create_post(core, body, source=source, approval_by=approval_by)
            results.append({"at": at, "ok": True, "post_id": r["id"], "targets": [t["id"] for t in r["targets"]],
                            "notes": r.get("notes") or []})
        except PostError as e:
            hint = (" Use Repeat (a recurring post) to post the same media again on purpose."
                    if e.status == 409 and "uplicate" in e.message else "")
            results.append({"at": at, "ok": False, "status": e.status, "error": e.message + hint, "issues": e.issues or {}})
    ok = sum(1 for r in results if r["ok"])
    return {"scheduled": ok, "failed": len(results) - ok, "results": results}
