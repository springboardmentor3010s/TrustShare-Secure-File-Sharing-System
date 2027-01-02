# TrustShare Milestone 4 Demonstration Runbook

## 1. Start Docker infrastructure

1. Start Docker Desktop.
2. Copy `.env.example` to `.env` and replace every placeholder.
3. Run:

   ```powershell
   docker compose up --build -d
   docker compose ps
   docker compose logs --tail=100 api web
   ```

## 2. Verify the platform

- Frontend: `http://localhost:3000`
- API health: `http://localhost:8000/health`
- API documentation: `http://localhost:8000/docs`

## 3. Demonstrate role workflows

1. **Individual User**
   - Register and sign in.
   - Upload a file.
   - Create a folder and move the file.
   - Rename/category/restore a file version.
   - Create a registered-user grant or bearer link.
   - Set expiry and optional download limit.
   - Review file activity.

2. **Organizer**
   - Create an organization profile.
   - Invite or add members.
   - Create teams and assign regular/lead roles.
   - Create shared folders and team permissions.
   - Share a team file and open the activity report.

3. **External User**
   - Open `/share#TOKEN` or paste the link into the External User page.
   - Confirm view-only links cannot download.
   - Confirm download links respect expiry and download limits.

4. **Admin**
   - Sign in with a provisioned administrator.
   - Review users and account statuses.
   - Review permission assignments.
   - Review audit/activity/security reports.
   - Confirm admins cannot act as file owners or organization managers.

## 4. Run validation

```powershell
cd backend
python -m pytest tests -q
python security_validation.py --api http://localhost:8000
docker compose config --quiet
```

## 5. Stop the environment

```powershell
docker compose down
```
