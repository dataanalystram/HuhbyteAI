# Settings and Team: what each control does, and its API

Every control below is also a REST call and a registry action (`huhqueue/actions.py`). Team, account and token
actions are `secret`: a person signed in to the web UI uses them, never an agent token, MCP, the palette or the LLM.
`channel.bulk_settings` is the one bulk tool agents get (MCP tool `channel_bulk_settings`).

## Roles (checked on the server for every request)

| Role | Can |
|---|---|
| owner | everything an admin can; make or remove owners and admins; transfer ownership |
| admin | channels, settings, app keys, API tokens, webhooks, AI model; manage editors and below; every channel |
| editor | create, schedule, publish, approve, reply on their channels |
| contributor | drafts and their own edits; everything goes to approval |
| client | read, and comment on posts |
| viewer | read only |

A per-channel cell can only lower a role (`none` hides the channel: reads of it answer 404, writes 403). Owners and admins
always see every channel. Token names, the audit log, webhooks, app keys, AI settings and the tunnel are owner/admin
reads too. A role change, a disable or a removal applies on the person's next request (sessions and their tokens read
the user row each time). The last owner can't be removed, demoted, disabled or delete their account; transfer first.
Invite links work once and expire after 7 days (410); a used or replaced link answers 404.

## Endpoints added or tightened here

| Endpoint | Action | Notes |
|---|---|---|
| `POST /api/team/invites/bulk` | `team.invite_bulk` | `emails` list or pasted text, one role + channel access, at most 500; per-address results with each link |
| `POST /api/team/members/bulk` | `team.members_bulk` | `ids` (<=500) + `action` role/remove/disable/enable; any unknown id = 404 before anything changes |
| `POST /api/team/access/bulk` | `team.access_bulk` | `cells` [{user_id, channel_id, value}] (<=500), value '' = role default; unknown person/channel = 404 |
| `POST /api/team/transfer-ownership` | `team.transfer_ownership` | owner only, needs password or 2FA code; you become admin |
| `GET /api/account/export` | `account.export` | JSON download; owners/admins also get the workspace; never hashes, tokens, keys or 2FA secrets |
| `POST /api/account/delete` | `account.delete` | needs password or 2FA code; refused for the last owner |
| `POST /api/tokens/bulk-revoke` | `token.bulk_revoke` | `ids` (<=500); any unknown id = 404 and nothing is revoked |
| `POST /api/channels/bulk-settings` | `channel.bulk_settings` | now also `preset` or exact `slots`; ids capped at 500 and type-checked; unknown or hidden channel = 404 |

Validation: bad JSON types answer 400 with a message the UI shows (settings, tokens, password, account, libraries,
slots, team payloads). A wrong confirmation password answers 403, not 401, so the app doesn't sign you out over a typo.
