import argparse
import csv
from collections import Counter
from datetime import date
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor as DocxRGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches as PInches, Pt as PPt


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "TEST_REPORT.csv"
DOCUMENT = ROOT / "TrustShare-Final-Internship-Report.docx"
PRESENTATION = ROOT / "TrustShare-Milestones-1-4-Final-Presentation.pptx"
SCREENSHOTS = [
    ("TrustShare-Internship-Screenshot-01-Portal.png", "Role-selection portal"),
    ("TrustShare-Internship-Screenshot-02-Individual-Login.png", "Individual user sign-in"),
    ("TrustShare-Internship-Screenshot-03-Organization-Login.png", "Organization sign-in"),
    ("TrustShare-Internship-Screenshot-04-Admin-Login.png", "Administrator sign-in"),
    ("TrustShare-Internship-Screenshot-05-External-Share.png", "External share access: invalid/incomplete link state"),
]
HEADERS = [
    "Test ID",
    "Module",
    "Test Case",
    "Input/Precondition",
    "Expected Result",
    "Actual Result",
    "Status",
    "Evidence",
]


def backend_test_rows(junit_path):
    root = ET.parse(junit_path).getroot()
    module_names = {
        "test_auth_modules": ("Authentication", "AUTH"),
        "test_encryption": ("Encryption and key management", "ENC"),
        "test_monitoring": ("Monitoring and analytics", "MON"),
        "test_organizations": ("Organization workflows", "ORG"),
        "test_sharing": ("File management and sharing", "SHARE"),
    }
    counters = Counter()
    rows = []

    for case in root.findall(".//testcase"):
        classname = case.get("classname", "")
        parts = classname.split(".")
        filename = parts[-2] if len(parts) > 1 else "unknown"
        module, prefix = module_names.get(
            filename,
            (filename.removeprefix("test_").replace("_", " ").title(), "BACKEND"),
        )
        counters[prefix] += 1
        name = case.get("name", "unnamed test")
        readable_name = re.sub(r"\s+", " ", name.replace("_", " ")).strip()
        if readable_name.casefold().startswith("test "):
            readable_name = readable_name[5:]
        evidence = f"backend/tests/{filename}.py::{classname.split('.')[-1]}::{name}"

        if case.find("failure") is not None or case.find("error") is not None:
            status = "FAIL"
            actual = "Test failed; see pytest output for its assertion or error."
        elif case.find("skipped") is not None:
            status = "NOT RUN"
            actual = "Pytest marked this test as skipped."
        else:
            status = "PASS"
            actual = "Pytest completed the test and all assertions passed."

        rows.append([
            f"BE-{prefix}-{counters[prefix]:02d}",
            module,
            readable_name,
            f"Automated fixture and inputs are defined in {filename}.py.",
            f"{readable_name[0].upper()}{readable_name[1:]}.",
            actual,
            status,
            evidence,
        ])

    if not rows:
        raise ValueError(f"No test cases found in JUnit report: {junit_path}")
    return rows


def verified_smoke_rows():
    rows = []

    def add(test_id, module, case, precondition, expected, actual, status, evidence):
        rows.append([
            test_id,
            module,
            case,
            precondition,
            expected,
            actual,
            status,
            evidence,
        ])

    security_checks = [
        ("SEC-01", "Health endpoint", "GET /health", "HTTP 200", "PASS: health endpoint returned HTTP 200."),
        ("SEC-02", "Security headers", "Request the health endpoint", "Required security headers are present", "PASS: all four checked response headers were present."),
        ("SEC-03", "Invalid bearer token", "GET /auth/me with an invalid token", "Request is rejected with HTTP 401", "PASS: API rejected the invalid bearer token with HTTP 401."),
        ("SEC-04", "Individual registration", "Register with unique test credentials", "Account is created with HTTP 201", "PASS: API created the uniquely named test account with HTTP 201."),
        ("SEC-05", "Failed login", "Attempt login for that account with an incorrect password", "Request is rejected with HTTP 401", "PASS: API rejected the failed login with HTTP 401."),
        ("SEC-06", "Invalid external share", "GET /files/shared with an invalid share token", "Request is rejected with HTTP 404 or 410", "PASS: API rejected the invalid share token."),
    ]
    for test_id, case, precondition, expected, actual in security_checks:
        add(test_id, "Live API security smoke", case, precondition, expected, actual, "PASS", "backend/security_validation.py")

    routes = [
        "/",
        "/user/login",
        "/user/register",
        "/organization/login",
        "/organization/register",
        "/admin/login",
        "/share",
        "/user/dashboard",
        "/organization/dashboard",
        "/admin/dashboard",
    ]
    for index, route in enumerate(routes, 1):
        add(
            f"WEB-ROUTE-{index:02d}",
            "Frontend route smoke",
            f"Open {route}",
            f"GET http://localhost:3000{route}",
            "Page responds with HTTP 200.",
            "PASS: route returned HTTP 200.",
            "PASS",
            "PowerShell Invoke-WebRequest against the local frontend",
        )

    add(
        "WEB-LOGIN-01",
        "Frontend navigation",
        "Open Individual sign in from the landing page",
        "Click the Individual sign in link.",
        "Navigate to /user/login and show an email field, password field, and sign-in button.",
        "PASS: link navigated to /user/login; both labeled inputs and the sign-in button were present.",
        "PASS",
        "Playwright browser smoke",
    )
    add(
        "WEB-LOGIN-02",
        "Role login forms",
        "Open individual, organization, and administrator login pages",
        "Wait for client-side page hydration.",
        "Each role login page displays email and password inputs.",
        "PASS: all three login pages rendered a form with two inputs.",
        "PASS",
        "Playwright browser smoke",
    )
    add(
        "WEB-RESP-01",
        "Responsive layout",
        "Open the landing page at 390, 768, and 1440 pixel widths",
        "Mobile, tablet, and desktop viewport sizes.",
        "No horizontal page overflow at tested widths.",
        "PASS: no horizontal overflow at 390, 768, or 1440 pixels.",
        "PASS",
        "Playwright browser smoke",
    )
    add(
        "WEB-BUILD-01",
        "Frontend production build",
        "Run npm run build in frontend/",
        "Installed frontend dependencies.",
        "Next.js production build and TypeScript checks complete successfully.",
        "PASS: optimized production build and TypeScript checks completed; 11 app routes were listed.",
        "PASS",
        "npm run build",
    )
    add(
        "WEB-LINT-01",
        "Frontend lint",
        "Run npm run lint in frontend/",
        "Installed frontend dependencies.",
        "Lint completes with no errors.",
        "PASS with warning: zero errors and one existing internal-navigation warning for window.location.href in TrustShareApp.tsx.",
        "PASS",
        "npm run lint",
    )
    add(
        "DOCKER-CONFIG-01",
        "Docker Compose configuration",
        "Validate base Compose and production override",
        "Use documented .env.example placeholders; do not start containers.",
        "Compose configuration parses and interpolates.",
        "PASS: base and production Compose configuration parsed successfully with example placeholders; this does not verify runtime.",
        "PASS",
        "docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.production.yml config --quiet",
    )
    add(
        "DOCKER-RUNTIME-01",
        "Docker deployment",
        "Build and start API, web, PostgreSQL, MongoDB, and Redis containers",
        "Docker Desktop/Linux engine available and real local Compose secrets configured.",
        "All containers start and application health checks pass.",
        "BLOCKED: Docker Desktop executable was not present and docker info could not connect to the Docker Linux engine. Containers were not built or started.",
        "BLOCKED",
        "docker info; Docker Desktop executable check",
    )
    add(
        "ENV-TEST-01",
        "Test environment",
        "Run pytest discovery with the configured external service URLs",
        "MongoDB SRV DNS and Redis services are reachable.",
        "Test discovery completes without service collection errors.",
        "BLOCKED in the default environment: MongoDB SRV resolution timed out; root-level discovery also imports a Redis connectivity probe. The isolated backend suite passed after overriding MONGO_URL to a local non-SRV URI.",
        "BLOCKED",
        "Initial pytest collection output; successful isolated run recorded separately",
    )
    add(
        "CLOUD-DEPLOY-01",
        "Cloud deployment",
        "Deploy to a cloud environment",
        "Cloud account, infrastructure, and production secrets configured.",
        "Cloud service is reachable over HTTPS.",
        "NOT RUN: cloud deployment was outside this local Docker verification; no live cloud endpoint was configured.",
        "NOT RUN",
        "No cloud deployment performed",
    )
    return rows


def write_report(junit_path):
    rows = backend_test_rows(junit_path) + verified_smoke_rows()
    with REPORT.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADERS)
        writer.writerows(rows)
    return read_report()


def read_report():
    if not REPORT.exists():
        raise FileNotFoundError(f"Test report not found: {REPORT}")
    with REPORT.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != HEADERS:
            raise ValueError("TEST_REPORT.csv does not have the expected report columns.")
        return list(reader)


def status_counts(rows):
    return Counter(row["Status"] for row in rows)


def set_docx_theme(document):
    normal = document.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(10)
    normal.font.color.rgb = DocxRGBColor(38, 51, 70)
    for name in ("Title", "Heading 1", "Heading 2"):
        style = document.styles[name]
        style.font.name = "Aptos Display"
        style.font.color.rgb = DocxRGBColor(22, 52, 82)


def add_bullet_list(document, items):
    for item in items:
        document.add_paragraph(item, style="List Bullet")


def add_numbered_list(document, items):
    for item in items:
        document.add_paragraph(item, style="List Number")


def add_data_table(document, headers, rows):
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Light Shading Accent 1"
    for cell, value in zip(table.rows[0].cells, headers):
        cell.text = value
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(9)
    for row in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = str(value)
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9)
    return table


def generate_document(rows):
    counts = status_counts(rows)
    backend_rows = [row for row in rows if row["Test ID"].startswith("BE-")]
    by_module = Counter(row["Module"] for row in backend_rows)

    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    set_docx_theme(doc)
    section.header.paragraphs[0].text = "TRUSTSHARE  |  FINAL INTERNSHIP REPORT"
    section.header.paragraphs[0].runs[0].font.size = Pt(8)
    section.header.paragraphs[0].runs[0].font.color.rgb = DocxRGBColor(96, 116, 135)
    section.footer.paragraphs[0].text = (
        "TrustShare Secure File-Sharing System  |  Verification snapshot "
        + date.today().isoformat()
    )
    section.footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    section.footer.paragraphs[0].runs[0].font.size = Pt(8)
    section.footer.paragraphs[0].runs[0].font.color.rgb = DocxRGBColor(96, 116, 135)

    title = doc.add_heading("TrustShare", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].font.color.rgb = DocxRGBColor(22, 52, 82)
    subtitle = doc.add_paragraph("Secure File-Sharing System")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].font.size = Pt(15)
    subtitle.runs[0].font.color.rgb = DocxRGBColor(12, 144, 151)
    subtitle = doc.add_paragraph("FINAL INTERNSHIP REPORT  |  MILESTONES 1-4")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].font.size = Pt(15)
    subtitle.runs[0].font.color.rgb = DocxRGBColor(12, 144, 151)
    date_line = doc.add_paragraph(f"Report date: {date.today().isoformat()}")
    date_line.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()
    doc.add_heading("1. Project Title and Internship Details", 1)
    add_data_table(doc, ("Field", "Details"), [
        ("Project title", "TrustShare - Secure File-Sharing System"),
        ("Intern / student name", "[Enter name]"),
        ("Institution / department", "[Enter institution and department]"),
        ("Internship organization", "[Enter organization]"),
        ("Supervisor / mentor", "[Enter name and designation]"),
        ("Internship duration", "Eight-week program; Milestones 1-4"),
        ("Project repository", "springboardmentor3010s/TrustShare-Secure-File-Sharing-System"),
    ])
    doc.add_page_break()

    doc.add_heading("Report Contents", 1)
    contents = [
        "1. Project Title and Internship Details",
        "2. Abstract",
        "3. Introduction",
        "4. Problem Statement",
        "5. Objectives",
        "6. Existing System and Proposed System",
        "7. System Architecture",
        "8. Technology Stack",
        "9. Milestone 1 - Project Initialization and Core Setup",
        "10. Milestone 2 - Encryption and Secure Sharing",
        "11. Milestone 3 - Monitoring, Notifications and Analytics",
        "12. Milestone 4 - Testing, Deployment and Documentation",
        "13. Role-wise Module Implementation",
        "14. Database Design",
        "15. Security Implementation",
        "16. Testing Methodology and Test Results",
        "17. Deployment and Demonstration",
        "18. Screenshots of Completed Features",
        "19. Results and Discussion",
        "20. Limitations and Future Enhancements",
        "21. Conclusion",
        "22. References",
    ]
    add_bullet_list(doc, contents)
    doc.add_page_break()

    doc.add_heading("2. Abstract", 1)
    doc.add_paragraph(
        "TrustShare is a secure file-sharing and collaboration platform designed for individual users, "
        "organizations, external link recipients, and platform administrators. The web client is built with "
        "Next.js and the API with FastAPI. PostgreSQL stores account, file, sharing, and organization metadata; "
        "MongoDB stores audit, activity, and notification records; Redis supports cache and short-lived "
        "infrastructure needs. The API encrypts uploaded file contents with AES-256-GCM before private "
        "storage, and enforces ownership, role, permission, expiry, revocation, and download-limit checks. "
        "The platform also includes file/folder/version management, organization teams, activity reporting, "
        "security notifications, and administrative monitoring. The final verification recorded 41 passing "
        "backend tests, six passing local API security checks, a successful frontend production build, and "
        "successful route/responsive smoke checks. Docker Compose configuration parsed successfully, but "
        "container runtime deployment was blocked because the Docker engine was unavailable. Cloud deployment "
        "was not performed."
    )

    doc.add_heading("3. Introduction", 1)
    doc.add_paragraph(
        "Teams routinely need to store, exchange, and retrieve documents while preserving confidentiality "
        "and accountability. TrustShare brings those workflows into a role-based web application. It separates "
        "personal file ownership, organization collaboration, external link access, and platform administration, "
        "and records access-related activity for review. The project was delivered in four two-week milestones "
        "covering foundation, encryption and sharing, monitoring and analytics, then testing, deployment, and "
        "documentation."
    )
    doc.add_paragraph(
        "This report describes implemented repository features and the verification actually performed. "
        "It distinguishes local checks from integrations that require unavailable services, real credentials, "
        "or a running Docker engine."
    )

    doc.add_heading("4. Problem Statement", 1)
    doc.add_paragraph(
        "A basic file-transfer workflow can leave users without reliable control over who can access a file, "
        "what actions are allowed, or when access ends. Unencrypted storage, long-lived links, scattered activity "
        "records, and broad administrative privileges can increase exposure and make collaboration difficult "
        "to audit. The project addresses these risks by combining server-side encryption, explicit grants, "
        "role-specific workflows, expiring links, and activity monitoring."
    )

    doc.add_heading("5. Objectives", 1)
    add_bullet_list(doc, [
        "Create a full-stack file-sharing application with an API, web client, and persistent data services.",
        "Protect uploaded file contents using server-side AES-256-GCM encryption before storage.",
        "Support secure file organization, sharing permissions, link expiry, revocation, and download limits.",
        "Provide distinct workflows for individual users, organizations, external recipients, and administrators.",
        "Record file and security activity and present appropriate notifications, reports, and analytics.",
        "Test implemented workflows, validate frontend responsiveness, and prepare Docker deployment assets and final documentation.",
    ])

    doc.add_heading("6. Existing System and Proposed System", 1)
    doc.add_paragraph(
        "The comparison below describes the common baseline workflow the project is intended to improve; "
        "it is not a measured evaluation of a particular third-party product."
    )
    add_data_table(doc, ("Area", "Typical baseline workflow", "TrustShare proposed workflow"), [
        ("File storage", "Files may be stored or transferred without a consistent application-level encryption workflow.", "FastAPI encrypts file contents with AES-256-GCM before private storage."),
        ("Sharing", "Access is often controlled by broad or persistent links.", "Registered-user grants and bearer links carry explicit permissions, expiry, revocation, and optional download limits."),
        ("Collaboration", "Personal and organization workflows are mixed.", "Individual, organization, external-recipient, and admin roles have separate access scopes."),
        ("Monitoring", "Activity may be spread across systems or not visible to file owners.", "Audit/activity records, notifications, and file/security reports are provided by the platform."),
    ])

    doc.add_heading("7. System Architecture", 1)
    doc.add_paragraph(
        "The browser communicates with the Next.js interface, which calls the FastAPI service. FastAPI "
        "authenticates requests, checks ownership and role/grant rules, and coordinates the data stores. "
        "For upload, the API validates the file, encrypts it with AES-256-GCM, stores encrypted bytes in "
        "private S3 when configured, and persists metadata in PostgreSQL. Audit and activity events are "
        "written to MongoDB; Redis is used for cache and related ephemeral infrastructure. For download, "
        "the API checks authorization and link state before decrypting and returning file contents."
    )
    add_data_table(doc, ("Component", "Responsibility"), [
        ("Browser / Next.js", "Role portal, login and registration pages, file and organization workspaces, notifications, activity, and external share access."),
        ("FastAPI", "Authentication, authorization, encryption/decryption, file/sharing/organization APIs, notifications, audit, and analytics."),
        ("PostgreSQL", "Users, files, folders, file versions, shares, sessions, MFA records, organizations, members, teams, and related grants."),
        ("MongoDB", "Audit log, API activity log, and notification collections."),
        ("Redis", "Cache and short-lived supporting infrastructure; file summary cache uses a short TTL."),
        ("Private object storage", "Encrypted file objects and versions; AWS S3 is configured for new uploads, with local legacy encrypted-file compatibility."),
    ])
    doc.add_paragraph(
        "Data path: Browser -> Next.js -> FastAPI validation/authorization -> AES-256-GCM -> private object storage. "
        "Metadata path: FastAPI -> PostgreSQL. Monitoring path: FastAPI -> MongoDB. Cache path: API -> Redis."
    )

    doc.add_heading("8. Technology Stack", 1)
    add_data_table(doc, ("Layer", "Technology"), [
        ("Frontend", "Next.js 16.4.6, React 19.3.0, TypeScript 5.x, CSS"),
        ("Backend", "Python 3.12, FastAPI, SQLAlchemy, Uvicorn/Gunicorn"),
        ("Relational database", "PostgreSQL 16 (Docker Compose image configuration)"),
        ("Audit / notification database", "MongoDB 7 (Docker Compose image configuration)"),
        ("Cache", "Redis 7 (Docker Compose image configuration)"),
        ("File storage", "AWS S3 for configured new uploads; local encrypted-file compatibility"),
        ("Security", "AES-256-GCM, JWT, bcrypt, TOTP MFA, role-based access control, signed/hashed share and reset tokens"),
        ("Containerization", "Dockerfiles for API and Next.js standalone output; Docker Compose for application and data services"),
    ])

    doc.add_heading("9. Milestone 1 - Project Initialization and Core Setup", 1)
    doc.add_paragraph("Schedule: Weeks 1-2.")
    add_bullet_list(doc, [
        "Established project objectives and secure file-sharing/collaboration workflows.",
        "Created the Next.js frontend and FastAPI backend structure and configured PostgreSQL, MongoDB, and Redis integrations.",
        "Implemented registration, login, JWT authentication, server-side sessions, and role-based access.",
        "Built the file dashboard and secure upload path, with metadata and folder support.",
        "Implemented the user-facing role portal and responsive layouts. A separate wireframe document was not located or validated in the repository; the implemented interface reflects the workflows.",
    ])
    doc.add_paragraph(
        "Outcome: the core application foundation, role entry points, authentication, and file-management "
        "workflows are present in the repository. Database services must be configured and reachable for a full local deployment."
    )

    doc.add_heading("10. Milestone 2 - Encryption and Secure Sharing", 1)
    doc.add_paragraph("Schedule: Weeks 3-4.")
    add_bullet_list(doc, [
        "Implemented server-side AES-256-GCM encryption before new file bytes are stored.",
        "Uses wrapped per-file data keys and provides key-status and key re-wrapping/rotation workflows.",
        "Added encrypted retrieval and file-version upload/history/restore workflows.",
        "Added registered-user grants and bearer links with view/download permissions, expiration, revocation, and optional download limits.",
        "Configured private S3 integration; live AWS credentials and cloud object-storage behavior were not validated in this final local test pass.",
    ])
    doc.add_paragraph(
        "Outcome: access is checked before decryption and file delivery. Share access is restricted by grant/link permission, expiry, revocation, and any configured download limit."
    )

    doc.add_heading("11. Milestone 3 - Monitoring, Notifications and Analytics", 1)
    doc.add_paragraph("Schedule: Weeks 5-6.")
    add_bullet_list(doc, [
        "Records API activity, file actions, authorization failures, and audit events.",
        "Adds threshold-based security alerts for repeated login failures, denied access, download bursts, and share creation bursts.",
        "Provides per-user in-app notifications for sharing, shared-link activity, successful downloads, and upcoming expirations.",
        "Supports optional SMTP email notifications when mail configuration is provided.",
        "Provides file activity, security, storage, permission, and system-status reports to authorized roles.",
    ])
    doc.add_paragraph(
        "Outcome: monitoring and report endpoints are implemented and covered by focused automated backend tests. SMTP delivery and production event volumes were not load-tested."
    )

    doc.add_heading("12. Milestone 4 - Testing, Deployment and Documentation", 1)
    doc.add_paragraph("Schedule: Weeks 7-8.")
    add_bullet_list(doc, [
        f"Executed {len(backend_rows)} isolated backend tests; all passed across "
        + ", ".join(f"{module} ({count})" for module, count in sorted(by_module.items())) + ".",
        "Ran the local API security validation script: 6 of 6 checks passed.",
        "Built the frontend for production successfully; lint completed with zero errors and one warning.",
        "Verified ten frontend routes, the individual sign-in navigation, role login forms, and landing-page overflow at mobile/tablet/desktop viewport widths.",
        "Validated base and production Docker Compose configuration using example placeholders; the Docker engine was unavailable, so actual container deployment remains blocked.",
        "Prepared this final report, the detailed CSV test report, and the milestone presentation.",
    ])
    doc.add_paragraph(
        "Outcome: testing and final documentation are complete for the available environment. Docker runtime deployment and cloud deployment are not claimed as completed."
    )

    doc.add_heading("13. Role-wise Module Implementation", 1)
    roles = [
        ("Individual User", [
            "Upload, download, delete, restore, categorize, search, filter, and version files; create folders and organize files.",
            "Share with registered users or secure links; manage view/download/reshare permissions, expiry, revocation, and download limits.",
            "Review file activity and receive relevant in-app notifications.",
        ]),
        ("Organization", [
            "Create and manage an organization profile; invite, accept, list, and manage members.",
            "Create teams and shared folders; assign/revoke team and folder permissions; share files within teams.",
            "View organization file-activity reports with owner/manager access controls.",
        ]),
        ("External User", [
            "Open an authorized share link without receiving dashboard or account access.",
            "View or download only when the link grants the action; access is denied after expiration, revocation, or a download limit.",
        ]),
        ("Admin", [
            "Manage platform accounts, status, and platform roles; review permissions and collaboration assignments.",
            "Monitor audit/activity events, security alerts, storage analytics, reports, and service status.",
            "Admin accounts do not receive ordinary file-owner or organization-collaboration workflows.",
        ]),
    ]
    for heading, items in roles:
        doc.add_heading(heading, 2)
        add_bullet_list(doc, items)

    doc.add_heading("14. Database Design", 1)
    doc.add_paragraph(
        "SQLAlchemy models create/maintain the relational schema. The repository uses additive startup "
        "compatibility updates for selected columns and does not include a versioned Alembic migration history."
    )
    add_data_table(doc, ("Store", "Tables / collections", "Purpose and key relationships"), [
        ("PostgreSQL", "users, auth_sessions, user_mfa_configs, password_reset_tokens", "Accounts, roles, active/revoked sessions, encrypted MFA secrets, and one-time password-reset state."),
        ("PostgreSQL", "files, folders, file_versions", "File metadata and folder ownership; files reference owners/folders, and versions reference files."),
        ("PostgreSQL", "file_share_grants, file_share_links, share_link_download_limits", "Recipient and bearer-link grants, expiry/revocation, permissions, derived-link relationships, and download counts."),
        ("PostgreSQL", "organizations, organization_members, organization_invitations", "Organization ownership, membership roles, and invitation lifecycle."),
        ("PostgreSQL", "teams, team_members, team_file_shares", "Team membership and expiring/revocable team file grants."),
        ("PostgreSQL", "organization_folders, organization_folder_files, organization_folder_teams", "Organization shared folders, file membership, and team folder permissions."),
        ("MongoDB", "audit_logs, activity_logs, notifications", "Audit evidence, API activity context, and per-user/security notifications."),
        ("Redis", "Cache / ephemeral keys", "Short-lived file-summary caching and supporting ephemeral application data."),
    ])
    doc.add_paragraph(
        "Main relational links: users own files and folders; files have versions and share grants/links; "
        "organizations have members, invitations, teams, and shared folders; teams associate users and file/folder grants."
    )

    doc.add_heading("15. Security Implementation", 1)
    add_bullet_list(doc, [
        "AES-256-GCM authenticated encryption is applied server-side before file storage; wrapped keys remain server-side and are not exposed to users.",
        "JWT authentication is combined with server-side session records and session revocation.",
        "Passwords are hashed with bcrypt; optional TOTP MFA secrets are encrypted using a separate configured key.",
        "OAuth2/Google sign-in is optional and requires provider configuration; it was not live-tested in this environment.",
        "Role-based access checks separate individual, organization, external-link, and administrator capabilities.",
        "Share and password-reset tokens are high-entropy/hashed at rest; permissions, expiry, revocation, and download limits are checked server-side.",
        "Audit and access events support monitoring; public production traffic must use HTTPS/TLS at a trusted reverse proxy or load balancer.",
        "S3 should remain private with least-privilege IAM and Block Public Access enabled; encryption-key backups and rotation must be managed securely.",
    ])
    doc.add_paragraph(
        "Security test scope was limited to the automated test suite and local validation checks. It is not a penetration test or a third-party security certification."
    )

    doc.add_heading("16. Testing Methodology and Test Results", 1)
    doc.add_paragraph(
        "Testing combined focused backend pytest cases, a local API security/workflow smoke script, "
        "frontend build/lint, browser route/navigation checks, responsive viewport checks, and Docker Compose "
        "configuration parsing. Detailed inputs, expected/actual results, status, and evidence are in TEST_REPORT.csv."
    )
    add_data_table(doc, ("Automated backend module", "Passed"), [
        (module, count) for module, count in sorted(by_module.items())
    ])
    add_data_table(doc, ("Verification status", "Count", "Meaning"), [
        ("PASS", counts.get("PASS", 0), "Assertions or checks completed successfully."),
        ("FAIL", counts.get("FAIL", 0), "Completed assertion failures."),
        ("BLOCKED", counts.get("BLOCKED", 0), "Could not run because required environment/service was unavailable."),
        ("NOT RUN", counts.get("NOT RUN", 0), "Not attempted in this local verification."),
    ])
    add_bullet_list(doc, [
        "Backend: 41 tests passed. The first collection attempt could not resolve the configured MongoDB SRV host; the isolated suite then passed with a local non-SRV Mongo URI override. Root-level discovery also imports a Redis connectivity probe.",
        "API: 6/6 checks passed for health, response security headers, invalid JWT rejection, registration, failed-login rejection, and invalid external-share rejection.",
        "Frontend: production build and TypeScript checks passed. Lint had zero errors and one internal-navigation warning for window.location.href.",
        "Browser: ten tested routes returned HTTP 200; the Individual sign in link opened its form; all three role login forms rendered; the landing page had no horizontal overflow at 390, 768, or 1440 pixels.",
        "Docker: base and production Compose configuration parsed with .env.example placeholders. This does not verify images, containers, service health, or runtime.",
        "The API smoke test created one uniquely named test account and activity record in the configured database; the script does not clean them up.",
    ])
    doc.add_paragraph(
        "Backend pytest emitted deprecation warnings. No full authenticated end-to-end test, live S3/SMTP/Google test, performance/load test, or external penetration test was run."
    )

    doc.add_heading("17. Deployment and Demonstration", 1)
    doc.add_paragraph(
        "Docker Compose configuration was validated with documented example placeholders. Docker Desktop "
        "was not present at the checked path and docker info could not connect to a Linux engine. Therefore, "
        "container image builds, container startup, health checks, and complete Docker demonstration are BLOCKED. "
        "Cloud deployment was NOT RUN."
    )
    doc.add_paragraph("To complete a local deployment when Docker is available:")
    for command in [
        "Set-Location backend",
        "Copy-Item .env.example .env",
        "Edit .env with unique local secrets and matching Compose database credentials",
        "docker compose up --build -d",
        "docker compose ps",
        "Invoke-WebRequest http://localhost:8000/health",
        "Invoke-WebRequest http://localhost:3000/",
    ]:
        doc.add_paragraph(command, style="No Spacing")
    doc.add_paragraph(
        "The local web interface and API entry routes were smoke-tested. Protected dashboard demonstration "
        "was not recorded because no dedicated demonstration account credentials were available. Do not use "
        "example placeholder values for deployment; configure HTTPS, private S3 access, backups, and production secrets first."
    )

    doc.add_page_break()
    doc.add_heading("18. Screenshots of Completed Features", 1)
    doc.add_paragraph(
        "The following images were captured from the running local TrustShare web interface on "
        f"{date.today().isoformat()}. They show publicly accessible entry and access-control states; "
        "no account data or credentials are displayed. Authenticated dashboards are not included because "
        "no demonstration credentials were available."
    )
    for filename, _ in SCREENSHOTS:
        if not (ROOT / filename).is_file():
            raise FileNotFoundError(f"Required report screenshot is missing: {ROOT / filename}")

    screenshot_table = doc.add_table(rows=2, cols=2)
    screenshot_table.style = "Table Grid"
    for index, (filename, caption) in enumerate(SCREENSHOTS[:4]):
        cell = screenshot_table.cell(index // 2, index % 2)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.add_run().add_picture(str(ROOT / filename), width=Inches(3.15))
        caption_paragraph = cell.add_paragraph(f"Figure 18.{index + 1}. {caption}.")
        caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in caption_paragraph.runs:
            run.font.size = Pt(9)

    doc.add_page_break()
    filename, caption = SCREENSHOTS[4]
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run().add_picture(str(ROOT / filename), width=Inches(6.4))
    caption_paragraph = doc.add_paragraph(f"Figure 18.5. {caption}; access fails closed for an invalid or incomplete link.")
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in caption_paragraph.runs:
        run.font.size = Pt(9)

    doc.add_heading("19. Results and Discussion", 1)
    doc.add_paragraph(
        f"The verified backend workflows passed {len(backend_rows)} tests across authentication, "
        "encryption/key management, monitoring, organization access, and file sharing. Local API checks "
        "confirmed rejection of invalid credentials/tokens and an invalid share token. The frontend build "
        "and route/navigation smoke checks passed, and the responsive landing page fit the three tested widths."
    )
    doc.add_paragraph(
        "The implementation separates owner, organization/team, external-link, and administrator operations. "
        "Encryption and permission checks are implemented in the API, while the UI presents the related role "
        "entry points and workflows. Compose configuration is present and parses correctly, but without a "
        "Docker engine the system was not demonstrated as a running multi-container stack."
    )

    doc.add_heading("20. Limitations and Future Enhancements", 1)
    add_bullet_list(doc, [
        "Docker runtime and cloud deployment remain pending because the local Docker engine and production infrastructure were unavailable.",
        "The default external MongoDB SRV resolution and Redis connectivity probe were unavailable during full default test discovery; the isolated 41-test suite passed after an environment override.",
        "Live AWS S3, SMTP delivery, Google OAuth, and production HTTPS behavior require provider credentials/infrastructure and were not verified here.",
        "A separate wireframe artifact and authenticated dashboard screenshots were not available for this report.",
        "No full penetration test, load test, or multi-container end-to-end workflow test was completed.",
        "Future work: start Docker Desktop and verify all Compose health checks; configure staging S3/SMTP/OAuth; add CI-backed integration tests; perform an authorized security assessment; and evaluate API pagination/cache behavior under realistic load.",
        "Add versioned database migrations and a documented backup/restore drill before production rollout.",
    ])

    doc.add_heading("21. Conclusion", 1)
    doc.add_paragraph(
        "TrustShare implements the milestone scope for secure file workflows, role-based collaboration, "
        "expiring sharing, audit monitoring, notifications, and analytics. The available automated and local "
        "frontend checks passed as recorded in TEST_REPORT.csv. Final documentation and screenshots of verified "
        "public UI flows are included. Docker configuration is validated, but actual container deployment and "
        "cloud deployment remain outstanding environment-dependent tasks."
    )

    doc.add_heading("22. References", 1)
    references = [
        "TrustShare repository documentation: backend/README.md, backend/.env.example, backend/models.py, and TEST_REPORT.csv.",
        "Next.js Documentation. https://nextjs.org/docs",
        "FastAPI Documentation. https://fastapi.tiangolo.com/",
        "PostgreSQL Documentation. https://www.postgresql.org/docs/",
        "MongoDB Manual. https://www.mongodb.com/docs/manual/",
        "Redis Documentation. https://redis.io/docs/latest/",
        "Amazon S3 User Guide. https://docs.aws.amazon.com/AmazonS3/latest/userguide/",
        "NIST Special Publication 800-38D, Recommendation for Block Cipher Modes of Operation: Galois/Counter Mode (GCM) and GMAC. https://csrc.nist.gov/pubs/sp/800/38/d/final",
        "Python Cryptographic Authority, cryptography documentation. https://cryptography.io/en/latest/",
    ]
    add_numbered_list(doc, references)

    doc.save(DOCUMENT)


def set_slide_background(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_text(slide, text, x, y, w, h, size, color, bold=False, align=None):
    box = slide.shapes.add_textbox(PInches(x), PInches(y), PInches(w), PInches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.name = "Aptos"
    paragraph.font.size = PPt(size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = color
    if align is not None:
        paragraph.alignment = align
    return box


def add_card(slide, title, body, x, y, w, h, accent):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        PInches(x),
        PInches(y),
        PInches(w),
        PInches(h),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(255, 255, 255)
    shape.line.color.rgb = RGBColor(224, 232, 240)
    add_text(slide, title, x + 0.18, y + 0.13, w - 0.36, 0.35, 15, accent, True)
    add_text(slide, body, x + 0.18, y + 0.54, w - 0.36, h - 0.65, 12, RGBColor(54, 70, 89))


def add_footer(slide, number):
    add_text(
        slide,
        f"TRUSTSHARE  |  MILESTONES 1-4                                      {number:02d}",
        0.55,
        7.12,
        12.2,
        0.22,
        8,
        RGBColor(129, 149, 169),
    )


def add_slide(prs, title, kicker=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_background(slide, RGBColor(246, 249, 252))
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, PInches(0.12))
    accent.fill.solid()
    accent.fill.fore_color.rgb = RGBColor(14, 158, 163)
    accent.line.fill.background()
    if kicker:
        add_text(slide, kicker.upper(), 0.65, 0.35, 11.8, 0.25, 9, RGBColor(14, 139, 147), True)
    add_text(slide, title, 0.65, 0.67, 12, 0.6, 27, RGBColor(22, 52, 82), True)
    add_footer(slide, len(prs.slides))
    return slide


def generate_presentation(rows):
    counts = status_counts(rows)
    backend_count = sum(1 for row in rows if row["Test ID"].startswith("BE-"))
    prs = Presentation()
    prs.slide_width = PInches(13.333)
    prs.slide_height = PInches(7.5)

    cover = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_background(cover, RGBColor(17, 43, 69))
    accent = cover.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, PInches(0.2), prs.slide_height)
    accent.fill.solid()
    accent.fill.fore_color.rgb = RGBColor(20, 190, 185)
    accent.line.fill.background()
    add_text(cover, "TRUSTSHARE", 0.85, 1.0, 10.8, 0.45, 16, RGBColor(89, 221, 214), True)
    add_text(cover, "Secure file sharing.\nClear control.", 0.85, 1.75, 11.6, 1.7, 37, RGBColor(255, 255, 255), True)
    add_text(cover, "Final project report | Milestones 1-4", 0.9, 4.0, 10.5, 0.5, 19, RGBColor(206, 221, 234))
    add_text(cover, f"Verification snapshot: {date.today().isoformat()}", 0.9, 6.55, 10.5, 0.3, 10, RGBColor(158, 180, 199))

    slide = add_slide(prs, "A secure collaboration platform", "Project overview")
    add_card(slide, "The goal", "Give individuals and organizations one place to manage files and share them with explicit access rules.", 0.75, 1.65, 3.8, 2.0, RGBColor(14, 139, 147))
    add_card(slide, "The design", "Next.js UI + FastAPI API + PostgreSQL metadata + MongoDB audit/notifications + Redis infrastructure.", 4.78, 1.65, 3.8, 2.0, RGBColor(14, 139, 147))
    add_card(slide, "The protection", "Server-side AES-256-GCM encryption, JWT/session authentication, role checks, and expiring share grants.", 8.82, 1.65, 3.8, 2.0, RGBColor(14, 139, 147))
    add_text(slide, "Private storage is the default; public TLS belongs at a trusted reverse proxy or cloud load balancer.", 1.0, 4.45, 11.3, 0.8, 18, RGBColor(22, 52, 82), True, PP_ALIGN.CENTER)

    slide = add_slide(prs, "Milestones 1 and 2", "Foundation + secure sharing")
    add_card(slide, "Milestone 1 | Weeks 1-2", "• Next.js and FastAPI foundation\n• PostgreSQL, MongoDB, Redis\n• Authentication and RBAC\n• Secure upload and file dashboard", 0.8, 1.55, 5.7, 3.75, RGBColor(14, 139, 147))
    add_card(slide, "Milestone 2 | Weeks 3-4", "• AES-256-GCM encryption\n• Wrapped per-file keys\n• Private S3 storage integration\n• Grants and bearer share links\n• Permission, expiry, revocation, download limits", 6.8, 1.55, 5.7, 3.75, RGBColor(14, 139, 147))

    slide = add_slide(prs, "Milestone 3 | Monitoring and analytics", "Weeks 5-6")
    add_card(slide, "Observe", "API activity and file actions produce audit evidence; admins can review security events and platform status.", 0.8, 1.65, 3.8, 2.55, RGBColor(14, 139, 147))
    add_card(slide, "Alert", "Threshold-based detection covers repeated failed logins, denied access, download bursts, and share creation.", 4.78, 1.65, 3.8, 2.55, RGBColor(14, 139, 147))
    add_card(slide, "Understand", "File activity, storage usage, sharing, and security reports support individual, organization, and admin workflows.", 8.82, 1.65, 3.8, 2.55, RGBColor(14, 139, 147))

    slide = add_slide(prs, "Four roles, deliberately scoped", "Role-wise features")
    add_card(slide, "Individual User", "Upload, organize, version, download, share, set permissions/expiry, and review activity.", 0.75, 1.5, 5.85, 1.85, RGBColor(14, 139, 147))
    add_card(slide, "Organization", "Manage profiles, members, teams, shared folders, team file access, and activity reports.", 6.75, 1.5, 5.85, 1.85, RGBColor(14, 139, 147))
    add_card(slide, "External User", "Use an authorized link to view/download only within granted permissions and time/download limits.", 0.75, 3.65, 5.85, 1.85, RGBColor(14, 139, 147))
    add_card(slide, "Admin", "Manage accounts/roles, review permissions, and monitor platform, audit, security, and service status only.", 6.75, 3.65, 5.85, 1.85, RGBColor(14, 139, 147))

    slide = add_slide(prs, "Security workflow", "Protection by design")
    steps = [
        ("01", "Authenticate", "JWT + server-side session; optional TOTP and OAuth configuration"),
        ("02", "Authorize", "Role, ownership, team grant, share permission, expiry, and limits"),
        ("03", "Encrypt", "FastAPI encrypts file content with AES-256-GCM before storage"),
        ("04", "Monitor", "Audit records, access history, notifications, and alert thresholds"),
    ]
    for index, (number, heading, body) in enumerate(steps):
        x = 0.8 + (index % 2) * 6.0
        y = 1.55 + (index // 2) * 2.2
        add_card(slide, f"{number}  {heading}", body, x, y, 5.65, 1.7, RGBColor(14, 139, 147))

    slide = add_slide(prs, "Verification results", "Measured checks")
    cards = [
        (f"{backend_count}", "backend tests passed", "Isolated pytest suite across authentication, encryption, monitoring, organization, sharing"),
        ("6 / 6", "API security checks passed", "Health, headers, invalid JWT, registration, failed login, invalid external link"),
        ("PASS", "production build", "Next.js build and TypeScript checks completed"),
        ("10 / 10", "frontend routes returned 200", "Landing, login/register, dashboards, and share route"),
    ]
    for index, (value, heading, body) in enumerate(cards):
        x = 0.8 + (index % 2) * 6.0
        y = 1.5 + (index // 2) * 2.35
        add_card(slide, value + "  " + heading, body, x, y, 5.65, 1.9, RGBColor(14, 139, 147))
    add_text(slide, f"Report statuses: {counts.get('PASS', 0)} PASS  |  {counts.get('BLOCKED', 0)} BLOCKED  |  {counts.get('NOT RUN', 0)} NOT RUN  |  {counts.get('FAIL', 0)} FAIL", 1.0, 6.2, 11.3, 0.4, 13, RGBColor(22, 52, 82), True, PP_ALIGN.CENTER)

    slide = add_slide(prs, "Responsive UI smoke checks", "Frontend")
    add_card(slide, "Individual sign-in", "Clicked from the landing page; opened /user/login with labeled email/password fields and a sign-in action.", 0.8, 1.6, 5.65, 2.25, RGBColor(14, 139, 147))
    add_card(slide, "Viewport checks", "No horizontal overflow at 390 px (mobile), 768 px (tablet), and 1440 px (desktop) on the landing page.", 6.75, 1.6, 5.65, 2.25, RGBColor(14, 139, 147))
    add_text(slide, "Lint result: zero errors and one non-blocking Next.js internal-navigation warning.", 1.0, 4.55, 11.3, 0.7, 16, RGBColor(22, 52, 82), True, PP_ALIGN.CENTER)

    slide = add_slide(prs, "Docker status: configuration yes, runtime blocked", "Deployment")
    add_card(slide, "Verified", "Base and production Compose configuration parse successfully with the documented example variables.", 0.8, 1.55, 5.65, 2.0, RGBColor(14, 139, 147))
    add_card(slide, "Not verified", "Docker Desktop/Linux engine was unavailable. Images were not built; containers and health checks were not run.", 6.75, 1.55, 5.65, 2.0, RGBColor(188, 95, 55))
    add_text(slide, "Next: start Docker Desktop, configure real local secrets, run docker compose up --build -d, then verify API and frontend health.", 1.05, 4.2, 11.2, 1.0, 17, RGBColor(22, 52, 82), True, PP_ALIGN.CENTER)
    add_text(slide, "No cloud deployment was performed.", 1.0, 5.55, 11.3, 0.35, 13, RGBColor(105, 121, 139), False, PP_ALIGN.CENTER)

    slide = add_slide(prs, "Outcome and handoff", "Milestone 4")
    add_card(slide, "Delivered", "Role-wise platform features documented; measured test report prepared; frontend build and local smoke checks passed; Compose configuration validated.", 0.8, 1.65, 5.65, 2.55, RGBColor(14, 139, 147))
    add_card(slide, "Pending environment work", "Actual Docker runtime verification and cloud deployment remain pending because the required engine/infrastructure was not available.", 6.75, 1.65, 5.65, 2.55, RGBColor(188, 95, 55))
    add_text(slide, "Detailed evidence: TEST_REPORT.csv  |  Documentation: TrustShare-Milestones-1-4-Final-Documentation.docx", 0.9, 5.15, 11.6, 0.7, 14, RGBColor(22, 52, 82), True, PP_ALIGN.CENTER)

    prs.save(PRESENTATION)


def main():
    parser = argparse.ArgumentParser(description="Generate TrustShare final documentation and presentation.")
    parser.add_argument(
        "--junit-xml",
        type=Path,
        help="When supplied, rebuild TEST_REPORT.csv from this pytest JUnit report plus verified smoke results.",
    )
    parser.add_argument(
        "--document-only",
        action="store_true",
        help="Generate the report DOCX without rewriting the existing presentation.",
    )
    args = parser.parse_args()

    if args.junit_xml:
        rows = write_report(args.junit_xml)
    else:
        rows = read_report()

    generate_document(rows)
    if not args.document_only:
        generate_presentation(rows)
    counts = status_counts(rows)
    outputs = [DOCUMENT.name]
    if args.junit_xml:
        outputs.insert(0, REPORT.name)
    if not args.document_only:
        outputs.append(PRESENTATION.name)
    print(
        f"Generated {', '.join(outputs)}: {counts.get('PASS', 0)} PASS, "
        f"{counts.get('FAIL', 0)} FAIL, {counts.get('BLOCKED', 0)} BLOCKED, "
        f"{counts.get('NOT RUN', 0)} NOT RUN."
    )


if __name__ == "__main__":
    main()
