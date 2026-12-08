# Contributing to HuhbyteAI

Thanks for helping. HuhbyteAI is a free, open-source (MIT), self-hosted alternative to Buffer and Linktree, and every
fix, test, doc and idea makes it better. Please be kind: we follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Before you start

- **Bugs and ideas:** open an [issue](https://github.com/dataanalystram/HuhbyteAI/issues/new/choose). Questions and
  show-and-tell go to [Discussions](https://github.com/dataanalystram/HuhbyteAI/discussions).
- **Security problems:** never in a public issue. See [SECURITY.md](SECURITY.md).
- **Bigger changes** (a new connector, a schema change, a new page): open an issue first so we can agree on the shape
  before you write a lot of code.

## Dev setup

Python 3.10+. Node is only needed if you change the UI.

```bash
git clone https://github.com/dataanalystram/HuhbyteAI && cd HuhbyteAI
make run          # creates .venv, installs, copies .env.example -> .env, starts http://localhost:8787
make demo         # same, with the fake "Demo" network and sample posts (no real accounts needed)
```

Without `make`: `python -m venv .venv && . .venv/bin/activate && pip install -e . -r requirements-dev.txt`, then
`python -m huhqueue serve`. The Python package and CLI are called `huhqueue`; settings are `HUHQ_*` environment
variables, all listed in [.env.example](.env.example).

- **UI:** edit `web/src`, then `make web` (or `cd web && npm install && npm run build`). The built bundle in
  `huhqueue/static/app` is committed, so commit it with your change.
- **Docs:** user guides live in `docs/user/`; network setup in `docs/CONNECT_INTEGRATIONS.md`.

## Tests

```bash
make test                                    # backend unit tests: pytest tests --ignore=tests/e2e
CHROMIUM_PATH=/path/to/chromium pytest tests/e2e/test_ui.py    # browser tests, one e2e file at a time
```

Every bug fix ships with a test that fails before the fix and passes after it. New UI controls get a stable
`data-testid`. New actions must keep REST, MCP, CLI and the command bar in step (the parity tests will tell you).

## Branches and pull requests

1. Fork the repo and branch from `main` (`fix/short-name` or `feat/short-name`).
2. Keep a PR to one topic. Small PRs get reviewed faster.
3. Run the tests locally and fill in the pull request template.
4. A maintainer reviews, may ask for changes, then squash-merges. No CLA and no DCO sign-off are needed: by opening a
   PR you agree your contribution is released under the [MIT License](LICENSE).

## Secure-coding rules (short version)

- **Outbound requests:** never fetch a user-supplied URL with raw `httpx`/`requests`. Use `huhqueue/netguard.py`, which
  blocks private, link-local and cloud-metadata addresses, pins the vetted IP, re-checks redirects and caps body size.
- **Authorisation before existence:** a missing id and an id you may not see both answer 404, so nobody can probe what
  exists. Aggregate endpoints (insights, exports, search) only include the caller's visible channels.
- **Validate input:** wrong types answer 400, never 500. Cap list sizes (for example at most 500 ids).
- **No leaks:** error messages never reveal other users' objects, and logs never contain secrets, tokens or emails.
- **Media:** strip EXIF/GPS from uploads; enforce MIME type and size limits.
- **URLs:** parse with `urllib` and compare exact hostnames; never match by substring.
- **Dependencies:** permissive licences only (MIT, Apache-2.0, BSD); no AGPL. Credit reused code in `NOTICE`.
- **Secrets:** never commit keys, even test ones that look real. Use obvious dummies.

## Be kind

Assume good intent, explain the why in reviews, and thank people for their time. First contributions are welcome:
look for issues labelled `good first issue`.
