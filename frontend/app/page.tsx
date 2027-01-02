import Link from "next/link";

type WorkspaceKind = "individual" | "organization" | "external" | "admin";

function WorkspaceIcon({ kind }: { kind: WorkspaceKind }) {
  const sharedProps = {
    "aria-hidden": true as const,
    fill: "none",
    stroke: "currentColor",
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    strokeWidth: 1.7,
    viewBox: "0 0 24 24",
  };

  if (kind === "individual") {
    return <svg {...sharedProps}><circle cx="12" cy="8" r="3.5" /><path d="M5 20a7 7 0 0 1 14 0" /></svg>;
  }
  if (kind === "organization") {
    return <svg {...sharedProps}><path d="M4 20V6l8-3 8 3v14M2 20h20M9 9h.01M15 9h.01M9 13h.01M15 13h.01M10 20v-3h4v3" /></svg>;
  }
  if (kind === "external") {
    return <svg {...sharedProps}><path d="M14 4h6v6M20 4l-9 9" /><path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5" /></svg>;
  }
  return <svg {...sharedProps}><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z" /><path d="m9 12 2 2 4-4" /></svg>;
}

export default function Home() {
  return (
    <main className="portal-page">
      <div className="auth-decoration decoration-one" />
      <div className="auth-decoration decoration-two" />
      <div className="portal-layout">
        <section className="portal-story">
          <Link className="brand" href="/">
            <span className="brand-mark" aria-hidden="true">✓</span>
            <span>trust<span className="brand-accent">share</span></span>
          </Link>
          <div className="portal-story-copy">
            <div className="eyebrow"><span className="status-dot" /> SECURE COLLABORATION</div>
            <h1>Share work.<br />Keep control.</h1>
            <p>A considered, secure space for your files and the people you work with.</p>
            <div className="portal-assurances">
              <div><span className="assurance-icon"><WorkspaceIcon kind="admin" /></span><span><strong>Encrypted storage</strong><small>Protection for files at rest</small></span></div>
              <div><span className="assurance-icon"><WorkspaceIcon kind="external" /></span><span><strong>Permission-aware sharing</strong><small>Decide who can view or download</small></span></div>
              <div><span className="assurance-icon"><WorkspaceIcon kind="individual" /></span><span><strong>Activity you can review</strong><small>Keep important file actions visible</small></span></div>
            </div>
          </div>
          <div className="portal-story-footer"><span className="status-dot" /> Your workspace, your access rules</div>
        </section>

        <section className="portal-card" aria-labelledby="workspace-title">
          <div className="portal-intro">
            <div className="eyebrow">WORKSPACE ACCESS</div>
            <h2 id="workspace-title">Choose your workspace</h2>
            <p>Sign in to continue to the right TrustShare experience.</p>
          </div>
          <div className="portal-options">
            <section className="portal-option">
              <span className="portal-option-icon user-option-icon"><WorkspaceIcon kind="individual" /></span>
              <div className="portal-option-copy">
                <h3>Individual User</h3>
                <p>Upload, organize, share, and manage your personal file permissions.</p>
              </div>
              <Link className="button button-primary" href="/user/login">Individual sign in <span aria-hidden="true">→</span></Link>
              <Link className="portal-secondary-link" href="/user/register">Create an individual account</Link>
            </section>
            <section className="portal-option">
              <span className="portal-option-icon organization-option-icon"><WorkspaceIcon kind="organization" /></span>
              <div className="portal-option-copy">
                <h3>Organization</h3>
                <p>Manage your organization, members, teams, folders, and reports.</p>
              </div>
              <Link className="button button-primary" href="/organization/login">Organization sign in <span aria-hidden="true">→</span></Link>
              <Link className="portal-secondary-link" href="/organization/register">Create an organization account</Link>
            </section>
            <section className="portal-option external-option">
              <span className="portal-option-icon external-option-icon"><WorkspaceIcon kind="external" /></span>
              <div className="portal-option-copy">
                <h3>External User</h3>
                <p>Open a shared link and access files only within its permission and time limit.</p>
              </div>
              <Link className="button button-secondary" href="/share">Open shared-file access <span aria-hidden="true">→</span></Link>
              <span className="portal-secondary-link portal-note">No account needed for an authorized link.</span>
            </section>
            <section className="portal-option admin-option">
              <span className="portal-option-icon admin-option-icon"><WorkspaceIcon kind="admin" /></span>
              <div className="portal-option-copy">
                <h3>Administrator</h3>
                <p>Manage platform accounts and permissions, and monitor system activity.</p>
              </div>
              <Link className="button button-secondary" href="/admin/login">Admin sign in <span aria-hidden="true">→</span></Link>
              <span className="portal-secondary-link portal-note">Administrator accounts are provisioned securely.</span>
            </section>
          </div>
          <div className="portal-card-footer"><span aria-hidden="true">✓</span> Files are encrypted before they reach storage</div>
        </section>
      </div>
    </main>
  );
}
