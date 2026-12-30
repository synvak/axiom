## Summary

- What observable behavior or contract changed?
- Why is this change needed (link issue/ADR/Ficha)?

## Verification

- [ ] `blood check` passes
- [ ] `blood lint` reports 0 findings
- [ ] `blood test` passes with 0 failures and 0 skipped tests
- [ ] Negative control / regression test added or updated
- [ ] `CHANGELOG.md` and `docs/progress/` updated (for milestone increments)
- [ ] No secrets, machine paths, or design-package files added

## Security & compatibility

- [ ] Public outputs remain free of secrets, machine paths and terminal control characters
- [ ] Untrusted input cannot gain execution, approval or publication authority
- [ ] Offline runtime behavior preserved (no network calls introduced)
- [ ] Breaking changes and migration notes documented, if any

## Additional context

- Related ADR / invariant / acceptance test:
- Rollback plan:
