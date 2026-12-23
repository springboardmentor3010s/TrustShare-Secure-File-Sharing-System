# Proposed TrustShare PostgreSQL schema

This document explains the proposed SQL in `proposed_trustshare_schema.sql`.
The SQL is a new design based on the current backend, not a recovered original
schema. It has **not** been run against Neon or any database.

## What the migration creates

It creates only the nine requested tables:

- `users` stores account name, email, password hash, and role.
- `file_records` stores file metadata and encryption details; file bytes remain
  in object storage.
- `file_shares` stores who may access a file, the permission, expiry, and
  revocation time.
- `notifications` stores in-app messages and their read state.
- `teams`, `team_members`, and `team_invitations` store team ownership,
  membership, and invitations.
- `activity_logs` stores operational events.
- `audit_logs` stores security and account history.

The IDs use PostgreSQL `BIGINT` identity columns. Python's `int` parameters and
the backend's `RETURNING id` usage work with these values.

## Important assumptions

1. **PostgreSQL and the `public` schema.** The backend uses PostgreSQL features
   such as `ILIKE`, `INTERVAL`, and `RETURNING`, and its unqualified table names
   are expected to resolve in `public`.
2. **Names and text.** Text-like values use `TEXT` without arbitrary length
   limits. The backend does not specify database column lengths.
3. **Email uniqueness.** A unique index on `LOWER(email)` prevents duplicate
   accounts differing only by letter case. The backend logs in using an exact
   email comparison, so callers may still need to use the same email spelling
   they registered with.
4. **Roles.** The role constraint supports `individual`, `team`, `guest`, and
   `admin`. It also accepts legacy `user`, because the backend converts that
   value to `individual` when reading users and does not migrate it in the
   database.
5. **Optional encryption fields.** `encryption_nonce` and
   `encryption_key_version` may be null to support older file rows. A missing
   key version is treated by the backend as version 1. New encryption writes
   a base64 nonce and an integer key version.
6. **Invitation expiry.** `team_invitations.expires_at` is a timestamp without
   timezone because `teams.py` explicitly stores and compares UTC-naive
   datetimes. Share expiry is `TIMESTAMPTZ` because the sharing endpoint
   requires a timezone-aware expiry.
7. **Activity timestamps.** Activity rows use the column name `timestamp`,
   while audit rows use `created_at`, matching the SQL queries in the backend.
   Inserts that omit timestamps receive the current timestamp.
8. **Team membership.** `team_members.user_id` is unique because the backend
   permits a user to belong to only one team. Team owners are unique as well,
   matching the backend's one-team-per-owner checks. The backend inserts the
   owner as a member; the database does not separately enforce that owner
   membership row.
9. **Admin sharing.** A trigger rejects inserted or edited share rows when
   either participant currently has the `admin` role. A pure revocation is
   still allowed, including by the backend's Admin control endpoint. When a
   user is promoted to Admin, another trigger revokes their currently usable
   shares but keeps the rows as history. Existing revoked or expired rows are
   retained. This treats “Admin cannot share” as a rule for new/current
   access, not as a reason to erase historical records.
10. **Share uniqueness.** No unique constraint attempts to enforce one active
    share per file and recipient. The backend's definition of active depends
    on the current time as well as `revoked_at`; a static unique index cannot
    exactly express that. The backend performs this check, but simultaneous
    requests could still race.
11. **File deletion and history.** Deleting a file cascades its share rows so
    the existing file-delete endpoint can delete the file record. Notifications
    keep their message but have `file_id` set to null. Audit and activity log
    rows retain their `file_id` as an ordinary historical value, not a foreign
    key: the backend deletes a file and then writes a log referring to that
    deleted ID. A foreign key there would reject those log inserts.
12. **Account deletion.** The backend has no user-deletion endpoint. Files,
    shares, and owned teams restrict deletion where deleting an account could
    orphan live application data. Log user IDs become null if an account is
    later removed, preserving the log rows.
13. **Indexes.** The indexes are intended to support the backend's common
    lookups and sorting. They are not requirements stated by existing DDL.
    In particular, a normal index does not make substring searches such as
    `ILIKE '%text%'` fast; no PostgreSQL extension is installed by this file.
14. **Fresh-schema only.** The script intentionally does not use
    `IF NOT EXISTS`. It should fail rather than silently accept an existing
    table with a different shape. It does not drop or alter existing objects.
    Confirm the target schema is empty or reconcile it separately before
    considering application.

## Compatibility notes

The columns and defaults match the current backend SQL:

- Registration and login use the `users` columns above.
- Upload, list, download, delete, sharing, storage reports, and file reports
  use the `file_records` and `file_shares` fields above.
- Notification inserts expect nullable `actor_id`/`file_id` and default
  `is_read = FALSE`.
- Team invitation inserts omit `accepted`, so it defaults to false.
- The team invitation query compares `LOWER(email)` and searches unaccepted,
  unexpired invitations; the partial index supports that lookup.
- The log tables preserve the different timestamp column names used by the
  reports.
- Admin share restrictions already exist in the backend. The proposed triggers
  add a database-level guard without changing application code.

The code does not define an exact production schema, historical data shape,
PostgreSQL server version, or deletion policy. These assumptions need review
before this proposed file is applied anywhere.
