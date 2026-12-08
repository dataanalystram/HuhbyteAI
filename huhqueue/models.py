"""SQLite schema (SQLAlchemy 2.0). Constraints, keys and indexes are documented in docs/DATABASE.md."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text
from sqlalchemy import DateTime as _SADateTime
from sqlalchemy import UniqueConstraint, text
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UTCDateTime(TypeDecorator):
    """DATETIME stored as naive UTC ("YYYY-MM-DD HH:MM:SS.ffffff"). An aware value is converted to UTC first, so a
    datetime with an offset can never be written (or compared) as if it were UTC. Reads stay naive UTC."""
    impl = _SADateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if isinstance(value, datetime) and value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value


DateTime = UTCDateTime   # every DateTime column below is UTC-normalised


class JSONList(TypeDecorator):
    """A JSON array column: None is stored as [] (never JSON null), so the CHECK json_type(...) = 'array' holds."""
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return [] if value is None else value

    def coerce_compared_value(self, op, value):   # LIKE '%"tag"%' compares text, not a JSON document
        return self.impl.coerce_compared_value(op, value)


class JSONDict(TypeDecorator):
    """A JSON object column: None is stored as {} (never JSON null), so the CHECK json_type(...) = 'object' holds."""
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return {} if value is None else value

    def coerce_compared_value(self, op, value):   # LIKE '%"tag"%' compares text, not a JSON document
        return self.impl.coerce_compared_value(op, value)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # stored as naive UTC


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


class Base(DeclarativeBase):
    pass


class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ch"))
    provider: Mapped[str] = mapped_column(String, index=True)
    external_id: Mapped[str] = mapped_column(String)
    username: Mapped[str] = mapped_column(String, default="")
    display_name: Mapped[str] = mapped_column(String, default="")
    avatar_url: Mapped[str] = mapped_column(Text, default="")
    access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    token_obtained_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    scopes: Mapped[str] = mapped_column(Text, default="")
    # active | needs_reconnect | disconnected
    status: Mapped[str] = mapped_column(String, default="active")
    status_detail: Mapped[str] = mapped_column(Text, default="")
    timezone: Mapped[str] = mapped_column(String, default="Europe/Dublin")
    daily_limit: Mapped[int] = mapped_column(Integer, default=2)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    # the network rate-limited this account: the worker publishes nothing here before this time (naive UTC)
    rate_limited_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    meta: Mapped[dict] = mapped_column(JSONDict, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    slots: Mapped[list["Slot"]] = relationship(back_populates="channel", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("provider", "external_id", name="uq_channel_provider_ext"),)


class Slot(Base):
    """A recurring posting time for a channel: weekday 0=Mon..6=Sun, time HH:MM in the channel timezone."""
    __tablename__ = "slots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    time: Mapped[str] = mapped_column(String)  # "HH:MM"
    channel: Mapped[Channel] = relationship(back_populates="slots")


class Media(Base):
    __tablename__ = "media"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("md"))
    filename: Mapped[str] = mapped_column(String)
    stored_name: Mapped[str] = mapped_column(String)        # file on disk inside media dir
    public_token: Mapped[str] = mapped_column(String, default=lambda: secrets.token_urlsafe(24))
    mime: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)               # image | video
    size: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    jpeg_name: Mapped[str | None] = mapped_column(String, nullable=True)  # JPEG copy for Instagram
    alt_text: Mapped[str] = mapped_column(Text, default="")
    endcard_name: Mapped[str | None] = mapped_column(String, nullable=True)  # video + "Follow @" end card
    sha256: Mapped[str] = mapped_column(String, default="", index=True)    # content hash, for dedup
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)   # seconds (videos)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Post(Base):
    """What you write once in the composer. Fans out into one PostTarget per channel."""
    __tablename__ = "posts"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("po"))
    caption: Mapped[str] = mapped_column(Text, default="")
    media_ids: Mapped[list] = mapped_column(JSONList, default=list)
    tags: Mapped[list] = mapped_column(JSONList, default=list)
    note: Mapped[str] = mapped_column(Text, default="")
    # stable key for "the same story" (e.g. "2026-10-22-gpt6-preview"); never posted twice to one channel
    topic_key: Mapped[str] = mapped_column(String, default="", index=True)
    campaign: Mapped[str] = mapped_column(String, default="", index=True)  # free-text campaign label for filters
    source: Mapped[str] = mapped_column(String, default="ui")  # ui | api | cli
    idea_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    targets: Mapped[list["PostTarget"]] = relationship(back_populates="post", cascade="all, delete-orphan")


TARGET_STATUSES = ("draft", "pending_approval", "scheduled", "sending", "processing", "needs_action", "sent", "failed", "cancelled")


class PostTarget(Base):
    __tablename__ = "post_targets"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("pt"))
    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))   # ix_post_targets_queue
    caption_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_override: Mapped[list | None] = mapped_column(JSON, nullable=True)
    options: Mapped[dict] = mapped_column(JSONDict, default=dict)
    # queue (flows into slots) | custom (pinned time) | now | draft
    schedule_mode: Mapped[str] = mapped_column(String, default="queue")
    prioritized: Mapped[bool] = mapped_column(Boolean, default=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String, default="draft")   # ix_post_targets_due / _sent lead with status
    override_rate_limit: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    provider_state: Mapped[dict] = mapped_column(JSONDict, default=dict)
    external_id: Mapped[str] = mapped_column(String, default="")
    permalink: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    insights: Mapped[dict] = mapped_column(JSONDict, default=dict)
    insights_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # when an agent token needs human approval, the requested schedule waits here
    approval: Mapped[dict] = mapped_column(JSONDict, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    post: Mapped[Post] = relationship(back_populates="targets")
    channel: Mapped[Channel] = relationship()

    @property
    def caption(self) -> str:
        return self.caption_override if self.caption_override is not None else (self.post.caption if self.post else "")

    @property
    def media_list(self) -> list:
        return self.media_override if self.media_override is not None else (self.post.media_ids if self.post else [])


class PublishAttempt(Base):
    """One call to a network's publish (or the poll that finished it): the post's delivery log."""
    __tablename__ = "publish_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[str] = mapped_column(ForeignKey("post_targets.id", ondelete="CASCADE"), index=True)
    channel_id: Mapped[str] = mapped_column(String)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # started | published | processing | inbox | retry | failed | auth | unconfirmed | interrupted
    outcome: Mapped[str] = mapped_column(String, default="started")
    error_code: Mapped[str] = mapped_column(String, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    retry_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Event(Base):
    """Timeline + notifications ("Sending...", "Sent", "Failed: ...")."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String, default="info")  # info | success | warning | error
    kind: Mapped[str] = mapped_column(String, default="log")
    message: Mapped[str] = mapped_column(Text)
    target_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    channel_id: Mapped[str | None] = mapped_column(String, nullable=True)
    notify: Mapped[bool] = mapped_column(Boolean, default=False)
    read: Mapped[bool] = mapped_column(Boolean, default=False)


class Idea(Base):
    __tablename__ = "ideas"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("id"))
    title: Mapped[str] = mapped_column(String, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    column: Mapped[str] = mapped_column(String, default="unassigned")
    tags: Mapped[list] = mapped_column(JSONList, default=list)
    media_ids: Mapped[list] = mapped_column(JSONList, default=list)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class OAuthState(Base):
    __tablename__ = "oauth_states"
    state: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String)
    code_verifier: Mapped[str] = mapped_column(String, default="")
    redirect_uri: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class KV(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)


class FollowerSnapshot(Base):
    """One row per channel per day (UTC date): the follower total that day, for audience-growth charts (Reports)."""
    __tablename__ = "follower_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String, index=True)          # YYYY-MM-DD (UTC)
    followers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    media_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String, default="profile")   # profile | backfill | manual
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (UniqueConstraint("channel_id", "day", name="uq_follower_snapshot_day"),)


class StorySnapshot(Base):
    """A story's metrics saved while it is live. Networks drop story insights after 24 h, so the worker reads every live
    story every 2 h and keeps the last numbers here for good (Insights > Stories)."""
    __tablename__ = "story_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String, index=True)
    media_type: Mapped[str] = mapped_column(String, default="")
    media_url: Mapped[str] = mapped_column(Text, default="")
    thumbnail_url: Mapped[str] = mapped_column(Text, default="")
    permalink: Mapped[str] = mapped_column(Text, default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    metrics: Mapped[dict] = mapped_column(JSONDict, default=dict)
    reads: Mapped[int] = mapped_column(Integer, default=0)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (UniqueConstraint("channel_id", "external_id", name="uq_story_snapshot"),)


class Comment(Base):
    """Community inbox: comments pulled from the networks' official comment APIs."""
    __tablename__ = "comments"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("cm"))
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String)
    parent_external_id: Mapped[str | None] = mapped_column(String, nullable=True)
    media_external_id: Mapped[str] = mapped_column(String, default="")
    media_permalink: Mapped[str] = mapped_column(Text, default="")
    media_caption: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String, default="")
    text: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    like_count: Mapped[int] = mapped_column(Integer, default=0)
    is_own: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String, default="open")  # open | replied | resolved
    kind: Mapped[str] = mapped_column(String, default="comment")  # comment | mention (a post that tagged us)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    assignee: Mapped[str] = mapped_column(String, default="")
    synced_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # inbox v2: status also takes "spam"; "closed" in the API = "resolved" here
    assignee_id: Mapped[str | None] = mapped_column(String, nullable=True, default=None)  # teammate (FK users, SET NULL); assignee = display name
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    sentiment: Mapped[str | None] = mapped_column(String, nullable=True)  # positive | neutral | negative (local lexicon)
    has_question: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)          # hidden on the network
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("channel_id", "external_id", name="uq_comment_ext"),)


class ApiToken(Base):
    """Personal API tokens for the CLI / pipeline. Only a SHA-256 hash is stored."""
    __tablename__ = "api_tokens"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("tk"))
    name: Mapped[str] = mapped_column(String, default="")
    token_hash: Mapped[str] = mapped_column(String, unique=True)
    prefix: Mapped[str] = mapped_column(String, default="")
    # read | write | publish | comments | admin   (see huhqueue/security.py SCOPES)
    scopes: Mapped[list] = mapped_column(JSONList, default=lambda: ["read", "write"])
    # MCP tool allow-list; empty = every tool the scopes permit
    tools: Mapped[list] = mapped_column(JSONList, default=list)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    rate_per_min: Mapped[int] = mapped_column(Integer, default=60)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    """Every request made with an API token (agents, MCP, CLI) and every approval decision."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String, default="")        # token name / "ui"
    token_id: Mapped[str | None] = mapped_column(String, nullable=True)
    tool: Mapped[str] = mapped_column(String, default="")         # MCP tool name, if any
    method: Mapped[str] = mapped_column(String, default="")
    path: Mapped[str] = mapped_column(String, default="")
    status: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[str] = mapped_column(Text, default="")


# =====================================================================================  Pro features (all free)
# Media library columns live on Media itself (title, tags, folder, phash, deleted_at) - see below.
Media.title = mapped_column(String, default="")              # type: ignore[attr-defined]
Media.tags = mapped_column(JSONList, default=list)               # type: ignore[attr-defined]
Media.folder = mapped_column(String, default="")  # type: ignore[attr-defined]
Media.phash = mapped_column(String, default="")              # type: ignore[attr-defined]
Media.deleted_at = mapped_column(DateTime, nullable=True)     # type: ignore[attr-defined]
ApiToken.expires_at = mapped_column(DateTime, nullable=True)  # type: ignore[attr-defined]
ApiToken.allowed_origins = mapped_column(JSONList, default=list)  # type: ignore[attr-defined]  CORS allow-list (headless)
ApiToken.user_id = mapped_column(String, nullable=True)       # type: ignore[attr-defined]  token capped by this user's role
# Agent safety layer: per-token daily caps, channel scope, MCP auto-confirm; 0 / [] = no limit
ApiToken.max_public_per_day = mapped_column(Integer, default=0)    # type: ignore[attr-defined]
ApiToken.max_actions_per_day = mapped_column(Integer, default=0)   # type: ignore[attr-defined]
ApiToken.allowed_channel_ids = mapped_column(JSONList, default=list)   # type: ignore[attr-defined]
ApiToken.auto_confirm = mapped_column(Boolean, default=False)      # type: ignore[attr-defined]  MCP public actions skip preview+confirm
# richer audit trail: which registry action, its risk, a hash of the input, the ids it created and a short result
AuditLog.action = mapped_column(String, default="")       # type: ignore[attr-defined]
AuditLog.risk = mapped_column(String, default="", index=True)   # type: ignore[attr-defined]
AuditLog.input_hash = mapped_column(String, default="")   # type: ignore[attr-defined]
AuditLog.created_ids = mapped_column(JSONList, default=list)  # type: ignore[attr-defined]
AuditLog.result = mapped_column(String, default="")       # type: ignore[attr-defined]


class Revision(Base):
    """Version history of a post (caption, media, options, tags) - one row per change."""
    __tablename__ = "revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    post_id: Mapped[str] = mapped_column(String, index=True)
    rev: Mapped[int] = mapped_column(Integer, default=1)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    actor: Mapped[str] = mapped_column(String, default="")
    snapshot: Mapped[dict] = mapped_column(JSONDict, default=dict)


class PostNote(Base):
    """Internal team notes on a post (never published), with @mentions."""
    __tablename__ = "post_notes"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("nt"))
    post_id: Mapped[str] = mapped_column(String, index=True)
    author: Mapped[str] = mapped_column(String, default="")
    author_id: Mapped[str | None] = mapped_column(String, nullable=True)   # the teammate (users.id) who wrote it
    text: Mapped[str] = mapped_column(Text, default="")
    mentions: Mapped[list] = mapped_column(JSONList, default=list)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Contact(Base):
    """A person who comments on your posts (built from comments; notes/tags/assignee are yours)."""
    __tablename__ = "contacts"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ct"))
    handle: Mapped[str] = mapped_column(String, unique=True)
    name: Mapped[str] = mapped_column(String, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSONList, default=list)
    assignee: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # contacts v2: handles merged into this contact, an optional email, where it came from (comments | import | manual)
    aliases: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    email: Mapped[str] = mapped_column(String, default="")
    source: Mapped[str] = mapped_column(String, default="comments")
    assignee_id: Mapped[str | None] = mapped_column(String, nullable=True, default=None)   # FK users, SET NULL
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class User(Base):
    """A person who signs in. The first (setup) password belongs to the Owner."""
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("us"))
    email: Mapped[str] = mapped_column(String, unique=True)
    name: Mapped[str] = mapped_column(String, default="")
    role: Mapped[str] = mapped_column(String, default="editor")   # owner | admin | editor | contributor | viewer
    password_hash: Mapped[str] = mapped_column(String, default="")
    totp_secret_enc: Mapped[str] = mapped_column(Text, default="")
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    recovery_hashes: Mapped[list] = mapped_column(JSONList, default=list)
    invite_token_hash: Mapped[str] = mapped_column(String, default="")
    channel_ids: Mapped[list] = mapped_column(JSONList, default=list)  # legacy allow-list; empty = every channel
    # per-channel access matrix: {channel_id: "none" | "viewer" | "contributor" | "editor"}; missing = the user's role
    channel_access: Mapped[dict] = mapped_column(JSONDict, default=dict)
    handle: Mapped[str] = mapped_column(String, default="", index=True)   # @mention handle
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    invited_by: Mapped[str] = mapped_column(String, default="")
    invited_by_id: Mapped[str | None] = mapped_column(String, nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserSession(Base):
    """One signed-in browser. The cookie carries `v2.<id>.<secret>`; only a SHA-256 of the secret is stored."""
    __tablename__ = "user_sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ss"))
    user_id: Mapped[str] = mapped_column(String, index=True)
    secret_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ip: Mapped[str] = mapped_column(String, default="")
    user_agent: Mapped[str] = mapped_column(Text, default="")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# notifications addressed to one teammate (@mentions, approval decisions); NULL = everyone
Event.user_id = mapped_column(String, nullable=True, index=True)  # type: ignore[attr-defined]
# finer kind for the bell: approval requested / approved / rejected, invite accepted ...
Event.sub = mapped_column(String, default="")  # type: ignore[attr-defined]


class NotificationRead(Base):
    """One teammate marked one broadcast notification read (personal ones use Event.read; "mark all" is a watermark)."""
    __tablename__ = "notification_reads"
    __table_args__ = (UniqueConstraint("user_key", "event_id", name="uq_notification_read"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_key: Mapped[str] = mapped_column(String)   # a user id or "_owner": not a FK; led by the unique key
    event_id: Mapped[int] = mapped_column(Integer, index=True)   # FK events.id ON DELETE CASCADE (migration 0021)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Link(Base):
    """Short link (/l/{code}) with UTM parameters and click counts."""
    __tablename__ = "links"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ln"))
    code: Mapped[str] = mapped_column(String, unique=True)
    url: Mapped[str] = mapped_column(Text)
    campaign: Mapped[str] = mapped_column(String, default="", index=True)
    post_id: Mapped[str] = mapped_column(String, default="")
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String, default="")
    source: Mapped[str] = mapped_column(String, default="manual")      # manual | utm | bio
    target_id: Mapped[str] = mapped_column(String, default="")         # post target a UTM link was made for
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LinkClick(Base):
    __tablename__ = "link_clicks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    link_id: Mapped[str] = mapped_column(String)   # ix_link_clicks_link_at
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    referrer: Mapped[str] = mapped_column(String, default="")
    ua_hash: Mapped[str] = mapped_column(String, default="")      # hashed, no cookies
    device: Mapped[str] = mapped_column(String, default="")       # mobile | tablet | desktop (from the user agent, not stored)


class Webhook(Base):
    __tablename__ = "webhooks"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("wh"))
    url: Mapped[str] = mapped_column(Text)
    secret_enc: Mapped[str] = mapped_column(Text, default="")
    events: Mapped[list] = mapped_column(JSONList, default=list)       # empty = all
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("wd"))
    webhook_id: Mapped[str] = mapped_column(String, index=True)
    event: Mapped[str] = mapped_column(String, default="")
    payload: Mapped[dict] = mapped_column(JSONDict, default=dict)
    status: Mapped[str] = mapped_column(String, default="pending")  # pending | delivered | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    response_code: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Automation(Base):
    """Recurring posts, evergreen recycling and RSS auto-post rules."""
    __tablename__ = "automations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("au"))
    kind: Mapped[str] = mapped_column(String)                      # recurring | evergreen | rss
    name: Mapped[str] = mapped_column(String, default="")
    channel_ids: Mapped[list] = mapped_column(JSONList, default=list)
    config: Mapped[dict] = mapped_column(JSONDict, default=dict)
    state: Mapped[dict] = mapped_column(JSONDict, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# =====================================================================================  Growth: links & automation
class Campaign(Base):
    """A named group of posts across channels (Post.campaign holds the name), with a colour and a date range."""
    __tablename__ = "campaigns"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("cp"))
    name: Mapped[str] = mapped_column(String, unique=True)
    color: Mapped[str] = mapped_column(String, default="#7C5CE0")
    description: Mapped[str] = mapped_column(Text, default="")
    start_date: Mapped[str] = mapped_column(String, default="")   # YYYY-MM-DD (inclusive)
    end_date: Mapped[str] = mapped_column(String, default="")     # YYYY-MM-DD (inclusive)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ChannelGroup(Base):
    """A named set of channels picked together in the composer (Buffer's 'channel groups')."""
    __tablename__ = "channel_groups"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("cg"))
    name: Mapped[str] = mapped_column(String)
    channel_ids: Mapped[list] = mapped_column(JSONList, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BioPage(Base):
    """Public link-in-bio page served at /bio/{slug}."""
    __tablename__ = "bio_pages"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("bp"))
    slug: Mapped[str] = mapped_column(String, unique=True)
    title: Mapped[str] = mapped_column(String, default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    avatar_url: Mapped[str] = mapped_column(Text, default="")
    theme: Mapped[dict] = mapped_column(JSONDict, default=dict)
    blocks: Mapped[list] = mapped_column(JSONList, default=list)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    views: Mapped[int] = mapped_column(Integer, default=0)
    daily_views: Mapped[dict] = mapped_column(JSONDict, default=dict)     # {"YYYY-MM-DD": n}, last 400 days
    domain: Mapped[str] = mapped_column(String, default="")           # optional custom domain (links.example.com) serving this page at /
    settings: Mapped[dict] = mapped_column(JSONDict, default=dict)        # seo title/description, og image, share button, stats_public
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class WaitlistEntry(Base):
    """Landing-page waitlist: one row per email, with the lists the person asked for (HuhbyteAI cloud, open-source HuhQueue Studio).
    Email and note are Fernet-encrypted; email_hash (keyed HMAC) is what makes signups unique without storing the address."""
    __tablename__ = "waitlist_entries"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("wl"))
    email_hash: Mapped[str] = mapped_column(String, unique=True, index=True)
    email_enc: Mapped[str] = mapped_column(Text)
    cloud: Mapped[bool] = mapped_column(Boolean, default=False)
    studio: Mapped[bool] = mapped_column(Boolean, default=False)
    note_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    referrer: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BioSubscriber(Base):
    """Email signups from a bio page's email block (double opt-in is left to the mail tool the list is exported to)."""
    __tablename__ = "bio_subscribers"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("bs"))
    page_id: Mapped[str] = mapped_column(String, index=True)
    block_id: Mapped[str] = mapped_column(String, default="")
    email: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String, default="")
    referrer: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# =====================================================================================  Schema hardening (migration 0020)
# Declared here, after every table and late column exists, so one block shows the whole set. Migration
# 0020_schema_hardening rebuilds existing SQLite tables to match; a fresh install gets them from create_all.
# Names: ck_<table>_<column> (single-column CHECKs - the migration repairs a bad value of that column before the
# rebuild), fk_<table>_<column>, uq_<table>_<what>, ix_<table>_<what>. See docs/DATABASE.md.

ROLES = ("owner", "admin", "editor", "contributor", "client", "viewer")          # mirrors teams.ROLES
CHANNEL_STATUSES = ("active", "needs_reconnect", "disconnected")
SCHEDULE_MODES = ("queue", "custom", "now", "draft")
ATTEMPT_OUTCOMES = ("started", "published", "processing", "inbox", "retry", "failed", "auth", "unconfirmed", "interrupted")
EVENT_LEVELS = ("info", "success", "warning", "error")
# every kind the code records (services/events.NOTIFY_KINDS plus timeline-only kinds); events.record() maps any other
# kind to "log", and tests/test_db_schema.py fails when code introduces a literal kind that is not listed here
EVENT_KINDS = ("log", "failed", "notify", "approval", "reconnect", "comment", "mention", "sent", "automation", "report",
               "team", "security", "rate_guard", "duplicate", "empty_queue", "daily_recap", "missed", "unconfirmed",
               "token_expiring", "connected", "data_deletion")
COMMENT_STATUSES = ("open", "replied", "resolved", "spam")   # "spam": inbox v2 (hba/community-contacts)
COMMENT_KINDS = ("comment", "mention")
DELIVERY_STATUSES = ("pending", "delivered", "failed")
AUTOMATION_KINDS = ("recurring", "evergreen", "rss", "first_comment")             # mirrors services/growth.KINDS
MEDIA_KINDS = ("image", "video", "document")


def _in(col: str, values) -> str:
    return f"{col} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _json(col: str, kind: str, nullable: bool = False) -> str:
    """kind = array | object | any. Nullable columns also accept SQL NULL and JSON null."""
    if kind == "any":
        base = f"json_valid({col})"
    elif nullable:
        base = f"json_valid({col}) AND json_type({col}) IN ('null', '{kind}')"
    else:
        base = f"json_valid({col}) AND json_type({col}) = '{kind}'"
    return f"{col} IS NULL OR ({base})" if nullable else base


def _harden(model, *items) -> None:
    for it in items:
        model.__table__.append_constraint(it)


def _ck(table: str, col: str, sql: str) -> CheckConstraint:
    return CheckConstraint(sql, name=f"ck_{table}_{col}")


def _fk(table: str, col: str, ref: str, ondelete: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint([col], [ref], ondelete=ondelete, name=f"fk_{table}_{col}")


_harden(Channel,
        _ck("channels", "status", _in("status", CHANNEL_STATUSES)),
        _ck("channels", "daily_limit", "daily_limit >= 0"),
        _ck("channels", "meta", _json("meta", "object")))
_harden(Slot,
        _ck("slots", "weekday", "weekday BETWEEN 0 AND 6"),
        _ck("slots", "time", "time GLOB '[0-2][0-9]:[0-5][0-9]'"),
        UniqueConstraint("channel_id", "weekday", "time", name="uq_slots_channel_time"))
_harden(Media,
        _ck("media", "kind", _in("kind", MEDIA_KINDS)),
        _ck("media", "size", "size >= 0"),
        _ck("media", "tags", _json("tags", "array")))
Index("uq_media_public_token", Media.__table__.c.public_token, unique=True)      # /m/{token} lookups (edge)
Index("ix_media_live", Media.__table__.c.deleted_at, Media.__table__.c.created_at)              # library list
Index("ix_media_folder_live", Media.__table__.c.folder, Media.__table__.c.deleted_at, Media.__table__.c.created_at)
_harden(Post,
        _fk("posts", "idea_id", "ideas.id", "SET NULL"),
        _ck("posts", "media_ids", _json("media_ids", "array")),
        _ck("posts", "tags", _json("tags", "array")))
_harden(PostTarget,
        _ck("post_targets", "status", _in("status", TARGET_STATUSES)),
        _ck("post_targets", "schedule_mode", _in("schedule_mode", SCHEDULE_MODES)),
        _ck("post_targets", "attempts", "attempts >= 0"),
        _ck("post_targets", "media_override", _json("media_override", "array", nullable=True)),
        _ck("post_targets", "options", _json("options", "object")),
        _ck("post_targets", "provider_state", _json("provider_state", "object")),
        _ck("post_targets", "insights", _json("insights", "object")),
        _ck("post_targets", "approval", _json("approval", "object")))
_pt = PostTarget.__table__.c
Index("ix_post_targets_queue", _pt.channel_id, _pt.status, _pt.scheduled_at)   # a channel's queue / day counts
Index("ix_post_targets_due", _pt.status, _pt.scheduled_at)                     # worker: due + missed posts
Index("ix_post_targets_sent", _pt.status, _pt.published_at)                    # reports, insights, digests
_harden(PublishAttempt,
        _fk("publish_attempts", "channel_id", "channels.id", "CASCADE"),
        _ck("publish_attempts", "outcome", _in("outcome", ATTEMPT_OUTCOMES)))
_harden(Event,
        _fk("events", "target_id", "post_targets.id", "SET NULL"),
        _fk("events", "channel_id", "channels.id", "CASCADE"),
        # CASCADE, never SET NULL: user_id NULL means "broadcast to everyone"
        _fk("events", "user_id", "users.id", "CASCADE"),
        _ck("events", "level", _in("level", EVENT_LEVELS)),
        _ck("events", "kind", _in("kind", EVENT_KINDS)))
_ev = Event.__table__.c
Index("ix_events_bell", _ev.notify, _ev.user_id, _ev.read, _ev.id)            # the bell: mine/broadcast, unread, newest
Index("ix_events_channel_id", _ev.channel_id)                                  # FK (channel delete cascades)
# every foreign key column leads an index, so a parent delete never scans the child table
Index("ix_publish_attempts_channel_id", PublishAttempt.__table__.c.channel_id)
Index("ix_posts_idea_id", Post.__table__.c.idea_id)
Index("ix_post_notes_author_id", PostNote.__table__.c.author_id)
Index("ix_users_invited_by_id", User.__table__.c.invited_by_id)
_harden(Idea,
        _ck("ideas", "tags", _json("tags", "array")),
        _ck("ideas", "media_ids", _json("media_ids", "array")))
_harden(KV, _ck("settings", "value", _json("value", "any")))
Index("ix_oauth_states_created_at", OAuthState.__table__.c.created_at)        # expiry sweep
_harden(FollowerSnapshot,
        _ck("follower_snapshots", "day", "day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'"))
_harden(StorySnapshot, _ck("story_snapshots", "metrics", _json("metrics", "object")))
_harden(Comment,
        _ck("comments", "status", _in("status", COMMENT_STATUSES)),
        _ck("comments", "kind", _in("kind", COMMENT_KINDS)))
_cm = Comment.__table__.c
Index("ix_comments_inbox", _cm.is_own, _cm.status, _cm.at)                    # inbox, home counts, insights
Index("ix_comments_channel_inbox", _cm.channel_id, _cm.is_own, _cm.at)        # channel pages
Index("ix_comments_parent", _cm.parent_external_id)                           # "replied" lookups of own replies
# community inbox v2 + contacts v2 (migration 0022)
SENTIMENTS = ("positive", "neutral", "negative")
CONTACT_SOURCES = ("comments", "import", "manual")
_harden(Comment,
        _fk("comments", "assignee_id", "users.id", "SET NULL"),
        _ck("comments", "tags", _json("tags", "array", nullable=True)),
        _ck("comments", "sentiment", "sentiment IS NULL OR " + _in("sentiment", SENTIMENTS)))
Index("ix_comments_assignee_id", _cm.assignee_id)                             # FK + "assigned to me"
Index("ix_comments_unread", _cm.channel_id, _cm.read_at)                      # inbox unread filter / counts
_harden(ApiToken,
        _fk("api_tokens", "user_id", "users.id", "CASCADE"),   # CASCADE: a NULL user_id token has owner scope
        _ck("api_tokens", "rate_per_min", "rate_per_min >= 0"),
        _ck("api_tokens", "scopes", _json("scopes", "array")),
        _ck("api_tokens", "tools", _json("tools", "array")),
        _ck("api_tokens", "allowed_origins", _json("allowed_origins", "array")),
        _ck("api_tokens", "allowed_channel_ids", _json("allowed_channel_ids", "array")))
Index("uq_api_tokens_prefix", ApiToken.__table__.c.prefix, unique=True, sqlite_where=text("prefix <> ''"))
Index("ix_api_tokens_user_id", ApiToken.__table__.c.user_id)
_harden(AuditLog, _ck("audit_log", "created_ids", _json("created_ids", "array")))
Index("ix_audit_log_token_at", AuditLog.__table__.c.token_id, AuditLog.__table__.c.at)   # per-token daily caps
_harden(Revision,
        _fk("revisions", "post_id", "posts.id", "CASCADE"),
        _ck("revisions", "snapshot", _json("snapshot", "object")),
        UniqueConstraint("post_id", "rev", name="uq_revisions_post_rev"))
_harden(PostNote,
        _fk("post_notes", "post_id", "posts.id", "CASCADE"),
        _fk("post_notes", "author_id", "users.id", "SET NULL"),
        _ck("post_notes", "mentions", _json("mentions", "array")))
_harden(Contact, _ck("contacts", "tags", _json("tags", "array")),
        _fk("contacts", "assignee_id", "users.id", "SET NULL"),
        _ck("contacts", "aliases", _json("aliases", "array", nullable=True)),
        _ck("contacts", "source", _in("source", CONTACT_SOURCES)))
Index("ix_contacts_assignee_id", Contact.__table__.c.assignee_id)
_harden(NotificationRead, _fk("notification_reads", "event_id", "events.id", "CASCADE"))   # migration 0021
_harden(User,
        _ck("users", "role", _in("role", ROLES)),
        _fk("users", "invited_by_id", "users.id", "SET NULL"),
        _ck("users", "recovery_hashes", _json("recovery_hashes", "array")),
        _ck("users", "channel_ids", _json("channel_ids", "array")),
        _ck("users", "channel_access", _json("channel_access", "object")))
Index("uq_users_invite_token_hash", User.__table__.c.invite_token_hash, unique=True,
      sqlite_where=text("invite_token_hash <> ''"))
_harden(UserSession,
        _fk("user_sessions", "user_id", "users.id", "CASCADE"),
        UniqueConstraint("secret_hash", name="uq_user_sessions_secret_hash"))
_harden(LinkClick, _fk("link_clicks", "link_id", "links.id", "CASCADE"))
Index("ix_link_clicks_link_at", LinkClick.__table__.c.link_id, LinkClick.__table__.c.at)
_harden(Webhook, _ck("webhooks", "events", _json("events", "array")))
_harden(WebhookDelivery,
        _fk("webhook_deliveries", "webhook_id", "webhooks.id", "CASCADE"),
        _ck("webhook_deliveries", "status", _in("status", DELIVERY_STATUSES)),
        _ck("webhook_deliveries", "payload", _json("payload", "object")))
Index("ix_webhook_deliveries_due", WebhookDelivery.__table__.c.status, WebhookDelivery.__table__.c.next_attempt_at)
_harden(Automation,
        _ck("automations", "kind", _in("kind", AUTOMATION_KINDS)),
        _ck("automations", "channel_ids", _json("channel_ids", "array")),
        _ck("automations", "config", _json("config", "object")),
        _ck("automations", "state", _json("state", "object")))
Index("ix_automations_due", Automation.__table__.c.active, Automation.__table__.c.next_run_at)
_harden(ChannelGroup, _ck("channel_groups", "channel_ids", _json("channel_ids", "array")))
_harden(BioPage,
        _ck("bio_pages", "theme", _json("theme", "object")),
        _ck("bio_pages", "blocks", _json("blocks", "array")),
        _ck("bio_pages", "daily_views", _json("daily_views", "object")),
        _ck("bio_pages", "settings", _json("settings", "object")))
Index("uq_bio_pages_domain", BioPage.__table__.c.domain, unique=True, sqlite_where=text("domain <> ''"))
_harden(BioSubscriber, _fk("bio_subscribers", "page_id", "bio_pages.id", "CASCADE"))


def check_column(name: str) -> str | None:
    """The column a ck_<table>_<column> constraint guards (for 400 answers that name the field, not the table)."""
    for t in Base.metadata.tables.values():
        if name.startswith(f"ck_{t.name}_"):
            col = name[len(f"ck_{t.name}_"):]
            if col in t.c:
                return col
    return None
