export default function AuthIntro({ mode }: { mode: "login" | "register" }) {
  return (
    <div className={"auth-scenery auth-scenery-" + mode} aria-hidden="true">
      <div className="auth-scene-grid" />
      <div className="auth-scene-halo" />
      <div className="auth-illustration auth-illustration-left">
        <div className="auth-orbit auth-orbit-outer" />
        <div className="auth-orbit auth-orbit-inner" />
        <span className="auth-orbit-dot auth-dot-one" />
        <span className="auth-orbit-dot auth-dot-two" />
        <span className="auth-orbit-dot auth-dot-three" />
        <div className="auth-paper auth-paper-back"><i /><i /><i /></div>
        <div className="auth-paper auth-paper-front"><b /><i /><i /><i /><i /></div>
        <div className="auth-vault">
          <span className="auth-lock"><i /></span>
        </div>
        <div className="auth-mini-check"><span /></div>
      </div>
      <div className="auth-illustration auth-illustration-right">
        <div className="auth-orbit auth-orbit-outer" />
        <div className="auth-orbit auth-orbit-inner" />
        <div className="auth-connection auth-connection-a" />
        <div className="auth-connection auth-connection-b" />
        <div className="auth-connection auth-connection-c" />
        <div className="auth-network-file"><b /><i /><i /><i /></div>
        <div className="auth-avatar auth-avatar-a"><i /><b /></div>
        <div className="auth-avatar auth-avatar-b"><i /><b /></div>
        <div className="auth-avatar auth-avatar-c"><i /><b /></div>
        <span className="auth-orbit-dot auth-dot-one" />
        <span className="auth-orbit-dot auth-dot-three" />
      </div>
    </div>
  );
}