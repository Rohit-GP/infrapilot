import { ArrowRight, BrainCircuit, ChartNoAxesCombined, ClipboardCheck, Database, Network, SearchCheck, Server, ShieldCheck, UserRound } from "lucide-react";

const steps = [["Target", Server], ["Diagnostic Probes", SearchCheck], ["Evidence Collection", Database], ["Specialist Agents", BrainCircuit], ["Validation & Correlation", ClipboardCheck], ["Final Diagnosis", ChartNoAxesCombined]];

const features = [
  ["Evidence-driven diagnosis", "Probe results remain connected to each conclusion.", Database],
  ["Specialist agents", "Network, system, and application signals are evaluated together.", BrainCircuit],
  ["Explainable reasoning", "Review root causes, supporting evidence, and recommendations.", SearchCheck],
  ["Confidence scoring", "Understand how strongly evidence supports a diagnosis.", ChartNoAxesCombined],
  ["Historical diagnosis", "Return to prior investigations whenever context is needed.", ClipboardCheck],
  ["Infrastructure visibility", "Start from a hostname or IP and follow the evidence.", Network],
];

export default function HomePage({ onStartDiagnosis }) {
  return (
    <main className="page-content home-page">
      <section className="home-hero"><div><span className="eyebrow">InfraPilot · Agentic NOC</span><h1>Explains infrastructure problems through evidence-driven diagnosis.</h1><p>Run focused probes, correlate their results with specialist reasoning, and make the next operational decision with context.</p><button className="primary-button hero-cta" onClick={onStartDiagnosis}>Start a new diagnosis <ArrowRight size={15} /></button></div><div className="hero-panel"><Network size={34} /><strong>From signal to explanation</strong><span>Every diagnosis keeps the probes, evidence, confidence, and next steps together.</span></div></section>
      <section className="home-section"><div className="section-heading"><span className="eyebrow">How it works</span><h2>A traceable diagnosis flow</h2></div><div className="workflow-grid">{steps.map(([label, Icon], index) => <div className="workflow-step" key={label}><span>{index + 1}</span><Icon size={20} /><strong>{label}</strong></div>)}</div></section>
      <section className="home-section"><div className="section-heading"><span className="eyebrow">Capabilities</span><h2>Designed for operational clarity</h2></div><div className="feature-grid">{features.map(([title, description, Icon]) => <article className="feature-card" key={title}><Icon size={20} /><h3>{title}</h3><p>{description}</p></article>)}</div></section>
      <section className="home-section">
        <div className="section-heading">
          <span className="eyebrow">Access roles</span>
          <h2>What each role can do</h2>
        </div>

        <div className="role-grid">
        {[
            {
              name: "User",
              icon: <UserRound size={21} />,
              description:
                "Run diagnoses and view only the history for your own diagnosis jobs.",
              permissions: [
                "Run a diagnosis",
                "View individual history",
                "Cannot approve or reject recommendations",
                "Edit their own profile",
                "Cannot view other users' profiles",
              ],
            },
            {
              name: "Admin",
              icon: <ShieldCheck size={21} />,
              description:
                "Oversee diagnosis activity across the system and manage the human approval gate.",
              permissions: [
                "Run a diagnosis",
                "View total diagnosis history",
                "Approve or reject recommendations",
                "Edit their own profile",
                "View and edit other users' roles",
              ],
              className: "admin-role-card",
            },
          ].map(({ name, icon, description, permissions, className = "" }) => (
            <article className={`role-card ${className}`} key={name}>
              <div className="role-icon" aria-hidden="true">
                {icon}
              </div>

              <h3>{name}</h3>
              <p>{description}</p>

              <ul>
                {permissions.map((permission) => (
                  <li key={permission}>{permission}</li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </section>
      <section className="usage-card"><div><span className="eyebrow">Usage guidance</span><h2>Use a specific target and a concrete symptom.</h2><p>Start with a hostname or IP when an availability, latency, or service-health issue needs evidence before action.</p></div><button className="secondary-button" onClick={onStartDiagnosis}>Run diagnosis <ArrowRight size={14} /></button></section>
    </main> 
  );
}
