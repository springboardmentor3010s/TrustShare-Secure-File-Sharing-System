# Verification results

Tested in the development environment on Python 3.12 with Python 3.11 syntax compatibility checks, and Node.js 24.

- Python syntax check using Python 3.11 grammar: PASS.
- Automated API workflow test: PASS. Covers role registration and denied admin signup, pending organization and approval, cross-role access checks, member invitation and acceptance, encrypted storage and exact download round-trip, private admin content restriction, recipient-only preview and link, revocation, expiry, new file version, organization priority sorting and member-only files, member removal, wrapping-key rotation, analytics and alerts, recovery, MFA and logout invalidation.
- Ciphertext tamper detection: PASS.
- S3 adapter test using mocked private object storage: PASS (not live AWS).
- Vite production build: PASS.
- Chromium real-browser smoke test with live Vite proxy and live Uvicorn backend: PASS. Registered organization and user, changed temporary admin password, approved organization, invited and accepted user, uploaded sample text, published urgent notice, opened view-only preview as member. No uncaught browser JavaScript errors in this flow.

Not executed: Windows PowerShell/BAT on the user's laptop; real PostgreSQL, MongoDB, Redis, AWS S3, SMTP, Google identity provider, cloud DNS/TLS, or Docker Compose live deployment. PDF response/authorization was tested at API level; browser PDF rendering depends on the user's browser PDF viewer. External services and cross-device behavior require validation in their actual environment.


## Milestone 4 role update verification (2026-12-27)

- Backend Python compilation: PASS.
- Automated backend workflow suite: PASS (3 tests), including the added external-link cases: view-only preview, download denial, view-and-download success, revocation and expiry denial.
- The test environment did not have the `pyotp` package and network package installation was unavailable. A temporary local test-only TOTP shim was used to execute the suite; it was not added to the project. Therefore production MFA/TOTP behavior should be re-run in the normal dependency-installed environment.
- Frontend production build: NOT VERIFIED in this environment because npm dependency installation could not complete (network/DNS unavailable). Run `npm ci && npm run build` in `frontend/` before final deployment.
- Docker Compose deployment: NOT RUN in this environment. Follow `DEPLOYMENT.md` and verify with `docker compose up --build`.
