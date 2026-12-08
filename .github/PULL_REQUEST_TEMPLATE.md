## What this changes

<!-- One or two sentences. Link the issue: "Fixes #123". -->

## Why

## How it was tested

- [ ] `make test` passes
- [ ] Browser tests run for the screens I touched (if UI)
- [ ] A bug fix includes a test that fails without the fix

## Checklist

- [ ] No secrets, keys or personal data in code, tests or logs
- [ ] User-supplied URLs go through `huhqueue/netguard.py`
- [ ] Missing and forbidden ids both answer 404; bad input answers 400
- [ ] Docs updated (`docs/user/`, README or `.env.example`) if behaviour or settings changed
- [ ] UI bundle rebuilt (`make web`) if `web/src` changed
- [ ] New dependencies are MIT/Apache/BSD and credited in `NOTICE`
