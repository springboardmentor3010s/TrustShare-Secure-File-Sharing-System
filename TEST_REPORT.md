# TrustShare Test & Verification Report

## Environment Notes

Automated backend checks were executed inside the project Python virtual environment (`backend/.venv`) using:
- SQLite temporary databases (in place of live PostgreSQL daemon)
- `ALLOW_DEV_FALLBACKS=true` in-memory fallbacks for MongoDB audit logs and Redis sliding-window counters
- `LocalEncryptedStorageProvider` with a temporary encrypted vault directory

Live PostgreSQL, MongoDB, Redis, SMTP relay, and AWS S3/KMS services were not running during these checks and must be verified against staging containers during deployment.

## Database Migration Check (Alembic)

Executed upgrade sequence `0001 → 0002 → 0003` against a clean SQLite database (`/tmp/ts_mig_check.db`, removed after check):
- Command: `backend/.venv/bin/python` running `alembic.command.upgrade(cfg, 'head')` from `backend/`
- Result: **PASSED** — schema migrated cleanly to head revision `0003_milestone3_monitoring`.

## Automated Test Suite (`pytest`)

Test suites covered:
- Milestone 1 & 2 auth, RBAC, encryption, upload/download, and sharing integration tests
- `backend/tests/integration/test_milestone3_monitoring.py` (activity/audit logs, notifications, analytics, inline preview vs download enforcement, password change token revocation)
- `backend/tests/security/test_milestone4_security.py` (secret redaction, failed-login alerting, unauthorized access alerting, revoked and expired share link alerting)

### Run Results

1. **Initial full suite run (`backend/.venv/bin/pytest backend/tests`)**:
   - **23 passed, 1 failed** (47.44s)
   - Only failure: `test_security_revoked_and_expired_share_links_trigger_alerts` expected `EXPIRED_SHARE_ACCESS_ATTEMPT` after 1 expired-link request, whereas `ALERT_EXPIRED_LINK_THRESHOLD` defaults to `2` within `SECURITY_WINDOW_SECONDS` (300s).
2. **Test fix & re-run (`backend/.venv/bin/pytest backend/tests/security/test_milestone4_security.py`)**:
   - Updated the test to issue 2 expired-link requests matching the configured threshold.
   - Result: **4 passed, 0 failed** (10.00s) — combined effective coverage: **24/24 tests passing**.

### Non-Blocking Warnings Observed

- `StarletteDeprecationWarning`: httpx/TestClient usage deprecation notice from upstream Starlette.
- `PytestDeprecationWarning`: `asyncio_default_fixture_loop_scope` unset.

Neither warning affects runtime behavior or test assertions.
