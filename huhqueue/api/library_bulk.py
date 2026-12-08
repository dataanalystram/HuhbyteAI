"""Library bulk actions: one endpoint for many media items at once, plus a usage check and a zip download.

  POST /api/media/bulk            delete (to the trash, undoable), restore, tag, untag, set_tags, move (folder)
  GET  /api/media/bulk-usage      how many of the selected items are used, and how many in unsent posts
  GET  /api/media/bulk-download   the selected files as one .zip

Rules: `ids` is a list of strings (400 otherwise), at most MAX_IDS. An id that does not exist, or is already in the
trash, answers `not_found` for that id only, so nobody can probe what exists. A teammate never sees posts on channels
they have no access to: usage is counted on visible channels only, and an item used by an unsent post on a channel
they can't see is refused (`in_use`) even with force. Media in a post that is being sent right now is never deleted.
"""
from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from starlette.background import BackgroundTask

from .. import actions as reg
from ..actions import B, S, SA, Action
from ..core import utcnow
from ..models import Channel, Media
from ..services.media_trash import UNDO_SECONDS, purge_due

MAX_IDS = 500
MAX_TAGS = 50
ZIP_MAX_BYTES = 2 * 1024 ** 3     # refuse a download bigger than 2 GB (build it in a temp file, never in memory)
ACTIONS = ("delete", "restore", "tag", "untag", "set_tags", "move")
UNSENT = {"draft", "pending_approval", "scheduled", "sending", "processing", "needs_action", "failed"}
IN_FLIGHT = {"sending", "processing"}
FORCE_ROLES = {"owner", "admin", "editor"}


def _bad(msg: str, code: int = 400):
    raise HTTPException(code, msg)


def parse_ids(raw, csv: bool = False) -> list[str]:
    """`ids` from a JSON body (a list; anything else is a 400) or, with csv=True, a comma-separated query string."""
    if csv and isinstance(raw, str):
        raw = [x for x in (p.strip() for p in raw.split(",")) if x]
    if not isinstance(raw, list) or not raw:
        _bad("Send the media ids as 'ids': [...]")
    if any(not isinstance(x, str) or not x or len(x) > 64 for x in raw):
        _bad("Every id must be a non-empty string")
    ids = list(dict.fromkeys(raw))
    if len(ids) > MAX_IDS:
        _bad(f"At most {MAX_IDS} media items per bulk action")
    return ids


def parse_tags(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [x for x in raw.split(",")]
    if not isinstance(raw, list) or any(not isinstance(x, str) for x in raw):
        _bad("'tags' must be a list of strings")
    tags = sorted({x.strip().lower()[:40] for x in raw if x.strip()})
    if len(tags) > MAX_TAGS:
        _bad(f"At most {MAX_TAGS} tags")
    return tags


def clean_folder(raw) -> str:
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        _bad("'folder' must be a string ('' = no folder)")
    return "/".join(x.strip() for x in raw.split("/") if x.strip())[:200]


def _who(request: Request):
    return getattr(request.state, "user", None)


def _visible(s, who) -> set | None:
    if not who or not who.restricted():
        return None
    return {c for (c,) in s.execute(select(Channel.id)) if who.channel_role(c) != "none"}


def usage_for(s, mid: str, visible: set | None) -> dict:
    """Uses of one item, split by what the caller may see. Hidden uses are counted, never described."""
    from .pro_content import media_usage
    u = media_usage(s, mid)
    seen = [p for p in u["posts"] if visible is None or p["channel_id"] in visible]
    hidden = [p for p in u["posts"] if not (visible is None or p["channel_id"] in visible)]
    return {"uses": len(seen) + len(u["ideas"]), "unsent": sum(1 for p in seen if p["status"] in UNSENT),
            "scheduled": sum(1 for p in seen if p["status"] == "scheduled"),
            "in_flight": any(p["status"] in IN_FLIGHT for p in u["posts"]),
            "hidden_unsent": any(p["status"] in UNSENT for p in hidden),
            "posts": [{"id": p["id"], "status": p["status"], "channel_id": p["channel_id"]} for p in seen][:20]}


def add_library_bulk_routes(app: FastAPI, core) -> None:
    def live(s, mid: str) -> Media | None:
        m = s.get(Media, mid)
        return m if m and not m.deleted_at else None

    @app.get("/api/media/bulk-usage", tags=["media"])
    def media_bulk_usage(request: Request, ids: str = ""):
        """For the delete confirm: how many items exist, are used, and are used in posts that haven't gone out yet."""
        wanted = parse_ids(ids, csv=True)
        with core.db.session() as s:
            vis = _visible(s, _who(request))
            items, missing = [], 0
            for mid in wanted:
                if not live(s, mid):
                    missing += 1
                    continue
                u = usage_for(s, mid, vis)
                items.append({"id": mid, "uses": u["uses"], "unsent": u["unsent"], "scheduled": u["scheduled"],
                              "blocked": u["in_flight"] or u["hidden_unsent"]})
        return {"count": len(items), "not_found": missing, "used": sum(1 for i in items if i["uses"]),
                "in_unsent_posts": sum(1 for i in items if i["unsent"]),
                "in_scheduled_posts": sum(1 for i in items if i["scheduled"]),
                "blocked": sum(1 for i in items if i["blocked"]), "items": items}

    @app.post("/api/media/bulk", tags=["media"])
    def media_bulk(request: Request, payload: dict = Body(...)):
        if not isinstance(payload, dict):
            _bad("Send a JSON object")
        action = payload.get("action")
        if action not in ACTIONS:
            _bad(f"'action' must be one of: {', '.join(ACTIONS)}")
        ids = parse_ids(payload.get("ids"))
        force = payload.get("force", False)
        if not isinstance(force, bool):
            _bad("'force' must be true or false")
        tags = parse_tags(payload.get("tags", payload.get("tag")))
        if action in ("tag", "untag") and not tags:
            _bad("Send the tags to add or remove as 'tags': [...]")
        if action == "move" and "folder" not in payload:
            _bad("Send the folder to move to as 'folder' ('' = no folder)")
        folder = clean_folder(payload.get("folder")) if action == "move" else ""
        who = _who(request)
        now = utcnow()
        try:
            purge_due(core, now)   # keep the trash short even when the worker is off
        except Exception:  # noqa: BLE001 - housekeeping must never fail the request
            pass
        results = []
        with core.db.session() as s:
            vis = _visible(s, who)
            for mid in ids:
                m = s.get(Media, mid)
                if action == "restore":
                    if not m or not m.deleted_at:
                        results.append({"id": mid, "ok": False, "error": "not_found"})
                        continue
                    m.deleted_at = None
                    results.append({"id": mid, "ok": True})
                    continue
                if not m or m.deleted_at:
                    results.append({"id": mid, "ok": False, "error": "not_found"})
                    continue
                if action == "delete":
                    u = usage_for(s, mid, vis)
                    if u["in_flight"]:
                        results.append({"id": mid, "ok": False, "error": "publishing",
                                        "message": "A post using this file is being published right now"})
                        continue
                    if u["hidden_unsent"]:
                        results.append({"id": mid, "ok": False, "error": "in_use", "message": "Used in posts you can't edit"})
                        continue
                    if u["unsent"] and not force:
                        results.append({"id": mid, "ok": False, "error": "in_use", "unsent": u["unsent"],
                                        "message": f"Used in {u['unsent']} post(s) that haven't gone out - delete with force"})
                        continue
                    if u["unsent"] and who and who.role not in FORCE_ROLES:
                        results.append({"id": mid, "ok": False, "error": "in_use",
                                        "message": "Only editors can delete files that posts still use"})
                        continue
                    m.deleted_at = now
                    results.append({"id": mid, "ok": True, "was_used": u["uses"]})
                elif action in ("tag", "untag", "set_tags"):
                    cur = set(m.tags or [])
                    new = cur | set(tags) if action == "tag" else (cur - set(tags) if action == "untag" else set(tags))
                    m.tags = sorted(new)
                    results.append({"id": mid, "ok": True, "tags": m.tags})
                elif action == "move":
                    m.folder = folder
                    results.append({"id": mid, "ok": True, "folder": folder})
        ok = [r["id"] for r in results if r["ok"]]
        out = {"ok": len(ok) == len(results), "action": action, "count": len(ok), "failed": len(results) - len(ok),
               "results": results}
        if action == "delete" and ok:
            out["undo"] = {"action": "restore", "ids": ok, "seconds": UNDO_SECONDS}
        return out

    @app.get("/api/media/bulk-download", tags=["media"])
    def media_bulk_download(ids: str = ""):
        """The selected files as one zip (stored, not recompressed). Missing or trashed ids are left out."""
        wanted = parse_ids(ids, csv=True)
        with core.db.session() as s:
            rows = [m for m in (s.get(Media, mid) for mid in wanted) if m and not m.deleted_at]
            files = [(m.filename or m.stored_name, core.settings.media_dir / m.stored_name) for m in rows]
        files = [(n, p) for n, p in files if p.is_file()]
        if not files:
            raise HTTPException(404, "None of those files exist")
        if sum(p.stat().st_size for _, p in files) > ZIP_MAX_BYTES:
            _bad("That selection is over 2 GB - download fewer files at a time")
        fd, tmp = tempfile.mkstemp(prefix=".zip-out-", suffix=".zip", dir=core.settings.media_dir)
        os.close(fd)
        used: set[str] = set()
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
                for name, path in files:
                    z.write(path, _unique(Path(name).name or path.name, used))
        except Exception:
            Path(tmp).unlink(missing_ok=True)
            raise
        return FileResponse(tmp, media_type="application/zip", filename="huhbyteai-media.zip",
                            background=BackgroundTask(lambda: Path(tmp).unlink(missing_ok=True)))


def _unique(name: str, used: set) -> str:
    """photo.jpg, photo (2).jpg, ... so two files with one name both land in the zip."""
    base, dot, ext = name.rpartition(".")
    if not dot:
        base, ext = name, ""
    cand, n = name, 1
    while cand.lower() in used:
        n += 1
        cand = f"{base} ({n}).{ext}" if ext else f"{base} ({n})"
    used.add(cand.lower())
    return cand


MEDIA_IDS = {**SA, "description": f"media ids, at most {MAX_IDS}"}
for _a in (
    Action("media.bulk", "Bulk actions on library media: delete (undoable for 10 min), restore, tag, untag, set tags, "
           "move to a folder", "POST", "/api/media/bulk",
           {"action": {"type": "string", "enum": list(ACTIONS)}, "ids": MEDIA_IDS, "tags": SA,
            "folder": {**S, "description": "move: folder path, '' = no folder"},
            "force": {**B, "description": "delete: also delete files used in posts that haven't gone out"}},
           ("action", "ids"), "write", "destructive",
           examples=("tag these 12 images #launch", "move the selected files to launches/2026", "delete all unused videos"),
           group="media", ui="Library › select › bulk bar"),
    Action("media.bulk_usage", "How many of the selected media items are used (and in unsent posts) before a bulk delete",
           "GET", "/api/media/bulk-usage", {"ids": {**S, "description": "comma-separated media ids"}}, ("ids",),
           group="media", ui="Library › select › Delete (confirm)"),
    Action("media.bulk_download", "Download the selected media as a .zip", "GET", "/api/media/bulk-download",
           {"ids": {**S, "description": "comma-separated media ids"}}, ("ids",), group="media", ui="Library › select › Download",
           mcp=False),
):
    reg.register(_a)
