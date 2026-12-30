# Easy presentation guide

## 1. Open three separate accounts

1. Use administrator login, change the default password, and open the Overview.
2. Log out. Create a User account, e.g. alice@example.com (choose any password, at least 8 characters).
3. Create another User account, e.g. bob@example.com.
4. Create an Organization account (name: Demo College, email: college@example.com). Sign-in is blocked pending approval.
5. Log in as administrator, open Organization Approvals, approve the college.
6. Log in as Organization. Show its separate dashboard.

Say: "We have three roles. A normal user can share files, an organization can send official information to its members, and the administrator controls approvals and system monitoring."

## 2. Organization workflow

1. Organization → Manage Members → enter Bob's email → Invite.
2. Bob → Organizations → Accept.
3. Organization → Upload Files → select a real sample PDF → Upload.
4. Organization → Announcements → enter a title/message and set priority to Urgent. Attach the uploaded document and choose View only. Publish.
5. Bob → Dashboard or Announcements. See the urgent notice and click Preview. There is no application download button.
6. Alice, who is not a member, cannot see the organization's notice. Removing Bob's membership takes away announcement-based file access.

Say: "Only approved organizations can publish official documents. Only accepted members receive the notice. Urgent notices appear first."

## 3. Encryption and storage

1. User → Upload Files → choose a PDF or TXT file, set a folder and upload.
2. Open the extracted project folder → backend → uploads. New files have random names ending in .enc. They are unreadable ciphertext, not the original PDF.
3. User → My Files → click Preview or Download. Compare downloaded content to the source.
4. In VS Code open backend/app/storage.py, search for AESGCM.generate_key and encrypt_bytes.

Say: "The backend generates a fresh 256-bit AES key for each uploaded file. It encrypts before storage and stores a wrapped key in the database. Only authorized users can request decryption. The encrypted file is decrypted temporarily in server memory."

## 4. Secure sharing

1. In Alice's My Files, Share → Bob's email → View only → expiry 1 hour.
2. Copy the generated link. It works only when signed in as Bob. A different account receives an access-denied response.
3. Bob → Shared With Me → Preview is available; no download access.
4. Alice → share again and select View and download; Bob can download.
5. Alice → Shared By Me → Revoke access. Bob's previous link and received-file permissions stop working.
6. When a share expires the backend rejects it, even if someone still knows the URL.
7. Show folder/category filters and optionally upload a new file version.

Say: "Authentication checks who the person is; authorization checks which file operations that person is allowed to perform."

## 5. Monitoring & notifications

1. Alice and Bob → Notifications → upload/share/preview/download events (owner gets access notification).
2. User → Activity History and Analytics & Reports → export CSV.
3. Enter the wrong password five times for a sample account (not the only administrator), then sign in correctly.
4. Security Alerts shows a repeated_failed_login alert. At ten failures within 15 minutes, further login attempts temporarily stop.
5. Administrator → Security Overview / Activity Logs / Security Alerts / Analytics & Reports.
6. Export security alerts CSV and activity CSV.

Say: "Actions are tracked in the database, suspicious activity produces alerts, and dashboards show actual storage and usage statistics."

## 6. Optional account security

Profile → Set up authenticator → enter setup key into an authenticator app → enter the 6-digit code → Enable.
On later sign-in choose the correct role and enter the authenticator code.
Profile → Generate recovery code after confirming password → store it privately; use Forgot password with the one-time code if necessary.
Administrator → Encryption & Storage → Rotate encryption wrapping key; previous files remain downloadable.

## 7. Testing and deployment

Run TEST.bat. Show the test results and explain that the default demonstration uses SQLite and the local encrypted uploads folder. The separate Docker setup supports PostgreSQL, MongoDB, Redis and optional S3/cloud services; a live deployment needs actual infrastructure.


## 6. External-user workflow (no account)

1. Sign in as an Individual User and upload a sample PDF or TXT file.
2. My Files → Share → select **Create an external-user link (no account required)**.
3. Choose **View only** and a short expiry, then create the link.
4. Open the generated `/external/<token>` link in a private/incognito browser window. No registration or sign-in is required.
5. Preview the file. Attempting to download from a view-only link is rejected by the backend.
6. Create a second link with **View and download** and verify that the download button works.
7. Return to Shared By Me and revoke the external share. Refresh the external link; it is rejected.
8. For expiry verification, create a short-lived link and verify that the backend denies it after expiry.

Say: "External users are not platform members. They receive a random, permission-scoped link that expires automatically and can be revoked by the owner."


## External User demonstration
1. Sign in as an Individual User or Organization and share a file using the external-link option.
2. Copy the generated external URL.
3. Sign out (or open a private browser window) and open the login screen.
4. Select **External User**, paste the full URL or token, and click **Access shared file**.
5. Verify preview works, download appears only for download permission, and an expired/revoked link is denied.
