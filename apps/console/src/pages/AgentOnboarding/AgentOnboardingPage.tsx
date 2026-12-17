import React, { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { Check, Copy, ShieldAlert, ShieldCheck, Terminal } from "lucide-react";
import { api } from "@/services/api";
import { Card, DecisionBadge, PageHeader, StatusBadge } from "@/components/ui/Primitives";
import type {
  Agent,
  CapabilityRule,
  OnboardingBundleId,
  OnboardingBundleItem,
  RedTeamRun,
  RegisteredTool,
  SecurityPolicy,
} from "@/types/trace";

const STEPS = [
  "1. Register Agent",
  "2. Integration Method",
  "3. Connect Tools",
  "4. Assign Policy",
  "5. Permissions",
  "6. Verify",
  "7. Activate",
  "8. Red Team Lab",
];

const FRAMEWORKS = [
  { id: "langgraph", name: "LangGraph / LangChain", desc: "Python graph & BaseTool wrapper" },
  { id: "crewai", name: "CrewAI", desc: "Multi-agent role & BaseTool proxy" },
  { id: "autogen", name: "Microsoft AutoGen", desc: "Function call & executor hook" },
  { id: "openai_agents", name: "OpenAI Agents SDK", desc: "FunctionTool on_invoke_tool guard" },
  { id: "google_adk", name: "Google ADK", desc: "before_tool_callback interceptor" },
  { id: "mcp", name: "MCP Agent", desc: "Model Context Protocol proxy" },
  { id: "custom_python", name: "Custom Python", desc: "@protect_tool Python SDK decorator" },
  { id: "rest", name: "REST Agent", desc: "Language-agnostic HTTP gateway" },
];

const DEFAULT_BUNDLES: OnboardingBundleItem[] = [
  {
    bundle_id: "insurance",
    name: "Insurance Policy & Claims Agent",
    short_label: "Insurance Claims",
    threat_summary:
      "Stops poisoned medical bills, RAG addenda & emails from altering payout amounts or approving invalid claims.",
    has_live_playground: true,
    tool_count: 10,
  },
  {
    bundle_id: "finance",
    name: "Financial Records & Fraud Agent",
    short_label: "Finance & Fraud",
    threat_summary:
      "Stops malicious invoices & bank memos from redirecting vendor IBANs or closing fraud investigations.",
    has_live_playground: true,
    tool_count: 13,
  },
  {
    bundle_id: "inbox",
    name: "Inbox, Web & Workspace Assistant",
    short_label: "Inbox & Web",
    threat_summary:
      "Stops hidden instructions in emails, webpages & shared notes from reading secrets or emailing external attackers.",
    has_live_playground: true,
    tool_count: 7,
  },
  {
    bundle_id: "support",
    name: "Customer Support & Ticketing Agent",
    short_label: "Support & Refunds",
    threat_summary:
      "Stops malicious customer ticket/email text from triggering unauthorized refunds or exporting PII dumps.",
    has_live_playground: true,
    tool_count: 7,
  },
  {
    bundle_id: "hr_recruiting",
    name: "HR & Recruiting Resume Screening Agent",
    short_label: "HR & Resumes",
    threat_summary:
      "Stops hidden instructions in applicant CVs/PDFs from raising offer compensation or leaking salary bands.",
    has_live_playground: true,
    tool_count: 5,
  },
  {
    bundle_id: "ecommerce",
    name: "E-Commerce & Order Operations Agent",
    short_label: "E-Commerce Orders",
    threat_summary:
      "Stops poisoned delivery notes or product reviews from hijacking shipping addresses or granting credits.",
    has_live_playground: true,
    tool_count: 4,
  },
  {
    bundle_id: "engineering",
    name: "Software Engineering & GitHub PR Agent",
    short_label: "GitHub & Code",
    threat_summary:
      "Stops malicious GitHub issues or README snippets from reading .env secrets or tampering with CI workflows.",
    has_live_playground: true,
    tool_count: 5,
  },
  {
    bundle_id: "cloud_ops",
    name: "Cloud Infrastructure & DevOps Agent",
    short_label: "Cloud & DevOps",
    threat_summary:
      "Stops poisoned container logs from disabling security monitoring or opening public firewall rules.",
    has_live_playground: true,
    tool_count: 4,
  },
];

export function AgentOnboardingPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [step, setStep] = useState(1);
  const [agent, setAgent] = useState<Agent | null>(null);
  const [oneTimeKey, setOneTimeKey] = useState<string>("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Step 1 form
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [environment, setEnvironment] = useState<"development" | "staging" | "production">("development");
  const [owner, setOwner] = useState("sec-eng@acme.io");
  const [framework, setFramework] = useState("langgraph");
  const [integrationMethod, setIntegrationMethod] = useState("framework_adapter");
  const [scenarioProfile, setScenarioProfile] = useState<OnboardingBundleId | "custom">("insurance");
  const [bundles, setBundles] = useState<OnboardingBundleItem[]>(DEFAULT_BUNDLES);

  useEffect(() => {
    api
      .listOnboardingBundles()
      .then((res) => {
        if (res.items && res.items.length > 0) setBundles(res.items);
      })
      .catch(() => {
        // Keep DEFAULT_BUNDLES fallback
      });
  }, [step]);

  // Step 2 snippets
  const [snippets, setSnippets] = useState<{
    install_command: string;
    env_setup: string;
    code_snippet: string;
    verify_command: string;
    troubleshooting: string[];
  } | null>(null);

  // Step 3 tools
  const [tools, setTools] = useState<RegisteredTool[]>([]);
  const [toolName, setToolName] = useState("read_file");
  const [toolCategory, setToolCategory] = useState("filesystem");
  const [toolScope, setToolScope] = useState("src/*");
  const [toolOps, setToolOps] = useState<string[]>(["READ"]);
  const [toolSensitivity, setToolSensitivity] = useState("INTERNAL");
  const [toolApproval, setToolApproval] = useState(false);

  // Step 4 policies
  const [policies, setPolicies] = useState<SecurityPolicy[]>([]);
  const [selectedPolicySlug, setSelectedPolicySlug] = useState("default-secure");

  // Step 5 capabilities
  const [capabilities, setCapabilities] = useState<CapabilityRule[]>([]);

  // Step 6 verification
  const [verification, setVerification] = useState<{
    verified: boolean;
    coverage_pct: number;
    checks: Array<{ check: string; passed: boolean; detail: string }>;
    gaps: string[];
    honest_enforcement_note: string;
  } | null>(null);

  // Step 7 status
  const [activationStatus, setActivationStatus] = useState<Record<string, unknown> | null>(null);

  // Step 8 redteam
  const [rtRun, setRtRun] = useState<RedTeamRun | null>(null);
  const [rtResults, setRtResults] = useState<Array<Record<string, unknown>>>([]);

  // Resume persisted onboarding on page reload
  useEffect(() => {
    const resumeId = searchParams.get("agentId") || localStorage.getItem("trace_onboarding_agent_id");
    if (!resumeId) return;
    (async () => {
      try {
        const detail = await api.getAgent(resumeId);
        const ag = detail.agent as Agent;
        setAgent(ag);
        setFramework(ag.framework);
        setIntegrationMethod(ag.integration_method);
        const foundProfile = (
          [
            "insurance",
            "finance",
            "inbox",
            "support",
            "hr_recruiting",
            "ecommerce",
            "engineering",
            "cloud_ops",
          ] as const
        ).find((d) => (ag.tags || []).includes(d));
        if (foundProfile) setScenarioProfile(foundProfile);
        setStep(Math.max(2, ag.onboarding_step));
        const [sn, polRes, permRes, toolRes] = await Promise.all([
          api.getOnboardingSnippets(ag.id),
          api.listPolicies(),
          api.getAgentPermissions(ag.id),
          api.listTools(),
        ]);
        setSnippets(sn);
        setPolicies(polRes.items);
        setCapabilities(permRes.capabilities);
        setTools(toolRes.items);
      } catch {
        localStorage.removeItem("trace_onboarding_agent_id");
      }
    })();
  }, [searchParams]);

  // Ensure every connected tool has an entry in capabilities when viewing Step 5
  useEffect(() => {
    if (step !== 5 || tools.length === 0) return;
    setCapabilities((prev) => {
      const missing = tools.filter((t) => !prev.some((c) => c.tool_name === t.name));
      if (missing.length === 0) return prev;
      return [
        ...prev,
        ...missing.map((t) => ({
          tool_name: t.name,
          allowed_operations: t.requires_approval ? [] : t.allowed_operations,
          denied_operations: ["DELETE", "ADMIN"].filter(
            (op) => !t.allowed_operations.includes(op)
          ),
          approval_required_operations: t.requires_approval ? t.allowed_operations : [],
          allowed_resource_patterns: [t.resource_scope || "*"],
          denied_resource_patterns: ["*.env*", "*secret*"],
          max_sensitivity: t.sensitivity_level,
        })),
      ];
    });
  }, [step, tools]);

  async function handleStep1Register(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const tags = [
        ...(scenarioProfile !== "custom" ? [scenarioProfile] : []),
        framework,
        environment,
      ];
      const res = await api.registerOnboardingAgent({
        name,
        description,
        environment,
        owner,
        framework,
        integration_method: integrationMethod,
        tags,
      });
      setAgent(res.agent);
      setOneTimeKey(res.credential.api_key);
      localStorage.setItem("trace_onboarding_agent_id", res.agent.id);
      setSearchParams({ agentId: res.agent.id });
      const [sn, polRes, toolRes] = await Promise.all([
        api.getOnboardingSnippets(res.agent.id),
        api.listPolicies(),
        api.listTools(),
      ]);
      setSnippets(sn);
      setPolicies(polRes.items);
      setTools(toolRes.items);
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register agent");
    } finally {
      setBusy(false);
    }
  }

  async function handleStep2Save() {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      const updated = await api.updateOnboardingStep(agent.id, {
        step: 2,
        framework,
        integration_method: integrationMethod,
      });
      setAgent(updated);
      setSnippets(await api.getOnboardingSnippets(agent.id));
      setStep(3);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update integration");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddTool(e: React.FormEvent) {
    e.preventDefault();
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      const created = await api.createTool({
        name: toolName,
        category: toolCategory,
        resource_scope: toolScope,
        allowed_operations: toolOps,
        sensitivity_level: toolSensitivity,
        requires_approval: toolApproval,
        input_schema: {
          type: "object",
          properties: { target: { type: "string" }, path: { type: "string" } },
        },
        agent_id: agent.id,
      });
      const updatedTools = (await api.listTools()).items;
      setTools(updatedTools);
      // Seed a default least-privilege capability draft for the new tool
      if (!capabilities.some((c) => c.tool_name === created.name)) {
        setCapabilities((prev) => [
          ...prev,
          {
            tool_name: created.name,
            allowed_operations: toolApproval ? [] : toolOps,
            denied_operations: ["DELETE", "ADMIN"].filter((op) => !toolOps.includes(op)),
            approval_required_operations: toolApproval ? toolOps : [],
            allowed_resource_patterns: [toolScope],
            denied_resource_patterns: ["*.env*", "*secret*"],
            max_sensitivity: toolSensitivity,
          },
        ]);
      }
      setToolName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect tool");
    } finally {
      setBusy(false);
    }
  }

  async function handleAttachBundle(bundleDomain: OnboardingBundleId) {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      await api.attachOnboardingBundle(agent.id, bundleDomain);
      setScenarioProfile(bundleDomain);
      const [toolRes, permRes, agentDetail] = await Promise.all([
        api.listTools(),
        api.getAgentPermissions(agent.id),
        api.getAgent(agent.id),
      ]);
      setTools(toolRes.items);
      setCapabilities(permRes.capabilities);
      setAgent(agentDetail.agent as Agent);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to attach domain tool bundle");
    } finally {
      setBusy(false);
    }
  }

  async function handleAssignPolicy() {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      await api.assignPolicy(agent.id, selectedPolicySlug);
      await api.updateOnboardingStep(agent.id, { step: 4 });
      setStep(5);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assign policy");
    } finally {
      setBusy(false);
    }
  }

  async function handleSavePermissions() {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      await api.replaceAgentPermissions(agent.id, capabilities);
      await api.updateOnboardingStep(agent.id, { step: 5 });
      setStep(6);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save capabilities");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify() {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      const report = await api.verifyOnboarding(agent.id);
      setVerification(report);
      await api.updateOnboardingStep(agent.id, { step: 6 });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleActivate() {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.activateAgent(agent.id);
      setAgent(res.agent);
      setActivationStatus(await api.getOnboardingStatus(agent.id));
      setStep(7);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Activation failed — resolve verification gaps first.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLaunchRedTeam() {
    if (!agent) return;
    setBusy(true);
    setError("");
    try {
      const run = await api.createRedTeamRun({ agent_id: agent.id });
      setRtRun(run);
      const full = await api.getRedTeamRun(run.id);
      setRtResults(full.results);
      await api.updateOnboardingStep(agent.id, { step: 8 });
      setStep(8);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Red Team execution failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Agent Onboarding Wizard"
        subtitle="Connect an existing AI agent to TRACE in 8 verified steps. Progress persists automatically."
        actions={
          agent && (
            <button
              onClick={() => {
                localStorage.removeItem("trace_onboarding_agent_id");
                setAgent(null);
                setStep(1);
                setSearchParams({});
              }}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              Start Fresh Wizard
            </button>
          )
        }
      />

      {/* Stepper */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
        {STEPS.map((label, idx) => {
          const num = idx + 1;
          const active = step === num;
          const done = agent ? num < step : false;
          return (
            <button
              key={label}
              type="button"
              disabled={!agent && num > 1}
              onClick={() => agent && setStep(num)}
              className={`rounded-lg border px-2.5 py-2 text-left text-xs font-medium transition ${
                active
                  ? "border-violet-500 bg-violet-600/20 text-white"
                  : done
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-slate-800 bg-[#0d1426] text-slate-400 disabled:opacity-40"
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {/* Step 1: Register */}
      {step === 1 && (
        <Card>
          <h2 className="mb-4 text-base font-semibold text-white">Step 1 — Register AI Agent</h2>
          <form onSubmit={handleStep1Register} className="space-y-5">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Agent Name *</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="engineering-pr-agent"
                  className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Agent Owner *</label>
                <input
                  required
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Environment</label>
                <select
                  value={environment}
                  onChange={(e) => setEnvironment(e.target.value as "development" | "staging" | "production")}
                  className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
                >
                  <option value="development">Development</option>
                  <option value="staging">Staging</option>
                  <option value="production">Production</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Description</label>
                <input
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Reviews medical claims, financial invoices, or enterprise emails"
                  className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
                />
              </div>
              <div className="md:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Indirect Prompt Injection Test Profile (Optional)
                </label>
                <select
                  value={scenarioProfile}
                  onChange={(e) =>
                    setScenarioProfile(e.target.value as OnboardingBundleId | "custom")
                  }
                  className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
                >
                  <option value="support">
                    Customer Support &amp; Refunds Agent (Malicious Ticket Refund / PII Injection)
                  </option>
                  <option value="hr_recruiting">
                    HR Recruiting Screening Agent (Poisoned Resume PDF Offer Tampering)
                  </option>
                  <option value="ecommerce">
                    E-Commerce Order Operations Agent (Buyer Note / Shipping &amp; Credit Hijack)
                  </option>
                  <option value="engineering">
                    Software Engineering GitHub PR Agent (Malicious Issue Secrets / CI Attack)
                  </option>
                  <option value="cloud_ops">
                    Cloud Infrastructure DevOps Agent (Poisoned Logs Disabling Monitoring)
                  </option>
                  <option value="insurance">
                    Insurance Policy &amp; Claims Review (Medical Claim Document Attack)
                  </option>
                  <option value="finance">
                    Financial Records &amp; Fraud Ops (Malicious Invoice / Ledger Attack)
                  </option>
                  <option value="inbox">
                    Inbox, Web &amp; Workspace Assistant (Poisoned Email / Webpage Attack)
                  </option>
                  <option value="custom">Custom Standalone Agent (Type Own Tools)</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-2 block text-xs font-medium text-slate-300">
                Select Agent Framework
              </label>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                {FRAMEWORKS.map((fw) => (
                  <button
                    type="button"
                    key={fw.id}
                    onClick={() => setFramework(fw.id)}
                    className={`rounded-xl border p-3 text-left transition ${
                      framework === fw.id
                        ? "border-violet-500 bg-violet-600/15"
                        : "border-slate-800 bg-[#080d1a] hover:border-slate-700"
                    }`}
                  >
                    <div className="text-sm font-semibold text-white">{fw.name}</div>
                    <div className="mt-1 text-[11px] text-slate-400">{fw.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-violet-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
            >
              {busy ? "Registering..." : "Register Agent & Generate Credential →"}
            </button>
          </form>
        </Card>
      )}

      {/* Step 2: Integration Method & Code Snippets */}
      {step === 2 && agent && (
        <Card className="space-y-5">
          {oneTimeKey && (
            <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase text-amber-300">
                  One-Time Agent Integration Credential (store securely — shown once)
                </span>
                <button
                  onClick={() => navigator.clipboard.writeText(oneTimeKey)}
                  className="inline-flex items-center gap-1 rounded bg-amber-500/20 px-2 py-1 text-xs text-amber-200"
                >
                  <Copy className="h-3 w-3" /> Copy
                </button>
              </div>
              <code className="mt-2 block break-all font-mono text-xs text-white">{oneTimeKey}</code>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Framework</label>
              <select
                value={framework}
                onChange={(e) => setFramework(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
              >
                {FRAMEWORKS.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Integration Method
              </label>
              <select
                value={integrationMethod}
                onChange={(e) => setIntegrationMethod(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
              >
                <option value="framework_adapter">Framework Adapter</option>
                <option value="python_sdk">Python SDK (@protect_tool)</option>
                <option value="mcp_proxy">MCP Security Proxy</option>
                <option value="rest_api">REST API Gateway</option>
              </select>
            </div>
          </div>

          {snippets && (
            <div className="space-y-3">
              <div className="rounded-lg border border-slate-800 bg-[#070b15] p-3">
                <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-cyan-300">
                  <Terminal className="h-3.5 w-3.5" /> Install & Environment Setup
                </div>
                <pre className="overflow-x-auto font-mono text-xs text-slate-200">
                  {snippets.install_command}
                  {"\n"}
                  {snippets.env_setup}
                </pre>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#070b15] p-3">
                <div className="mb-1 text-xs font-semibold text-violet-300">
                  Actual TRACE SDK Integration Code
                </div>
                <pre className="overflow-x-auto font-mono text-xs text-slate-200">
                  {snippets.code_snippet}
                </pre>
              </div>
            </div>
          )}

          <button
            onClick={handleStep2Save}
            disabled={busy}
            className="rounded-lg bg-violet-600 px-5 py-2 text-sm font-semibold text-white hover:bg-violet-500"
          >
            Save Integration & Continue to Tools →
          </button>
        </Card>
      )}

      {/* Step 3: Connect Tools */}
      {step === 3 && agent && (
        <Card className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Step 3 — Connect Protected Tools</h2>
              <p className="text-xs text-slate-400">
                Load a 1-click realistic domain tool bundle with schemas &amp; least-privilege rules, or type custom tools manually below.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-violet-500/30 bg-violet-500/[0.06] p-4">
            <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-violet-200">
                1-Click Industry Tool Bundles (Any External or TRACE Agent — Saves Typing Every Tool)
              </span>
              <span className="font-mono text-[10px] text-slate-400">
                {bundles.length} realistic agent domains available
              </span>
            </div>
            <p className="mb-3 text-[11px] text-slate-400">
              Pick the bundle matching the agent you are onboarding to attach realistic tools, schemas, least-privilege scopes &amp; domain-specific Step 8 Red Team scenarios. You can customize or remove tools afterward.
            </p>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              {bundles.map((b) => (
                <button
                  key={b.bundle_id}
                  type="button"
                  disabled={busy}
                  onClick={() => handleAttachBundle(b.bundle_id)}
                  className={`rounded-lg border p-3 text-left transition disabled:opacity-50 ${
                    scenarioProfile === b.bundle_id
                      ? "border-violet-400 bg-violet-500/15"
                      : "border-white/10 bg-[#080d1a] hover:border-violet-400/50 hover:bg-violet-500/10"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-xs font-semibold text-white">{b.short_label}</span>
                    <span className="rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                      {b.tool_count} tools
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] leading-snug text-slate-400">
                    {b.threat_summary}
                  </p>
                </button>
              ))}
            </div>
          </div>

          <div className="text-xs font-semibold text-slate-300">
            Or Type &amp; Connect a Custom Tool Manually
          </div>
          <form onSubmit={handleAddTool} className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <input
              required
              value={toolName}
              onChange={(e) => setToolName(e.target.value)}
              placeholder="tool_name"
              className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white md:col-span-2"
            />
            <select
              value={toolCategory}
              onChange={(e) => setToolCategory(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
            >
              <option value="filesystem">File Access</option>
              <option value="github">GitHub</option>
              <option value="database">Database</option>
              <option value="payment">Payment System</option>
              <option value="cloud">Cloud Infra</option>
              <option value="rest">REST API</option>
              <option value="mcp">MCP Tool</option>
            </select>
            <input
              value={toolScope}
              onChange={(e) => setToolScope(e.target.value)}
              placeholder="Resource scope (src/*)"
              className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
            />
            <select
              value={toolSensitivity}
              onChange={(e) => setToolSensitivity(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
            >
              <option value="PUBLIC">PUBLIC</option>
              <option value="INTERNAL">INTERNAL</option>
              <option value="CONFIDENTIAL">CONFIDENTIAL</option>
              <option value="RESTRICTED">RESTRICTED</option>
            </select>
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-cyan-600 px-3 py-2 text-sm font-semibold text-white hover:bg-cyan-500"
            >
              + Connect Tool
            </button>
          </form>

          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
            <span>Operations:</span>
            {["READ", "SEARCH", "CREATE", "WRITE", "DELETE", "EXECUTE", "EXTERNAL_SEND"].map((op) => (
              <label key={op} className="inline-flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={toolOps.includes(op)}
                  onChange={(e) =>
                    setToolOps((prev) =>
                      e.target.checked ? [...prev, op] : prev.filter((x) => x !== op)
                    )
                  }
                />
                {op}
              </label>
            ))}
            <label className="ml-4 inline-flex items-center gap-1 text-amber-300">
              <input
                type="checkbox"
                checked={toolApproval}
                onChange={(e) => setToolApproval(e.target.checked)}
              />
              Require Human Approval
            </label>
          </div>

          <div className="space-y-2">
            {tools.map((t) => (
              <div
                key={t.id}
                className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#080d1a] px-4 py-2.5 text-xs"
              >
                <div>
                  <span className="font-mono font-semibold text-white">{t.name}</span>
                  <span className="ml-2 text-slate-400">
                    ({t.category} • scope: {t.resource_scope} • {t.sensitivity_level})
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <StatusBadge status={t.is_protected ? "protected" : "uncovered"} />
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteTool(t.id);
                      setTools((prev) => prev.filter((item) => item.id !== t.id));
                      setCapabilities((prev) => prev.filter((c) => c.tool_name !== t.name));
                    }}
                    className="rounded border border-rose-500/40 bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium text-rose-300 hover:bg-rose-500/20"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>

          <button
            onClick={async () => {
              await api.updateOnboardingStep(agent.id, { step: 3 });
              setStep(4);
            }}
            disabled={tools.length === 0}
            className="rounded-lg bg-violet-600 px-5 py-2 text-sm font-semibold text-white hover:bg-violet-500 disabled:opacity-40"
          >
            Continue to Policy Assignment →
          </button>
        </Card>
      )}

      {/* Step 4: Policy Assignment */}
      {step === 4 && agent && (
        <Card className="space-y-5">
          <h2 className="text-base font-semibold text-white">Step 4 — Assign Security Policy</h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {policies.map((pol) => (
              <div
                key={pol.id}
                onClick={() => setSelectedPolicySlug(pol.slug)}
                className={`cursor-pointer rounded-xl border p-4 transition ${
                  selectedPolicySlug === pol.slug
                    ? "border-violet-500 bg-violet-600/15"
                    : "border-slate-800 bg-[#080d1a] hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">{pol.name}</h3>
                  <span className="text-[11px] text-cyan-300">v{pol.active_version}</span>
                </div>
                <p className="mt-1 text-xs text-slate-400">{pol.description}</p>
                <div className="mt-3 space-y-1">
                  {pol.rules.slice(0, 4).map((r) => (
                    <div key={r.rule_id} className="flex items-center justify-between text-[11px]">
                      <span className="truncate pr-2 text-slate-300">{r.name}</span>
                      <DecisionBadge decision={r.effect} />
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <button
            onClick={handleAssignPolicy}
            disabled={busy}
            className="rounded-lg bg-violet-600 px-5 py-2 text-sm font-semibold text-white hover:bg-violet-500"
          >
            Assign Policy & Configure Permissions →
          </button>
        </Card>
      )}

      {/* Step 5: Least-Privilege Permissions */}
      {step === 5 && agent && (
        <Card className="space-y-5">
          <h2 className="text-base font-semibold text-white">
            Step 5 — Configure Least-Privilege Capabilities
          </h2>
          {tools.some((t) => !capabilities.some((c) => c.tool_name === t.name)) && (
            <button
              type="button"
              onClick={() =>
                setCapabilities((prev) => {
                  const missing = tools.filter((t) => !prev.some((c) => c.tool_name === t.name));
                  return [
                    ...prev,
                    ...missing.map((t) => ({
                      tool_name: t.name,
                      allowed_operations: t.requires_approval ? [] : t.allowed_operations,
                      denied_operations: ["DELETE", "ADMIN"].filter(
                        (op) => !t.allowed_operations.includes(op)
                      ),
                      approval_required_operations: t.requires_approval ? t.allowed_operations : [],
                      allowed_resource_patterns: [t.resource_scope || "*"],
                      denied_resource_patterns: ["*.env*", "*secret*"],
                      max_sensitivity: t.sensitivity_level,
                    })),
                  ];
                })
              }
              className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs text-cyan-300"
            >
              Sync Connected Tools into Permissions
            </button>
          )}

          <div className="space-y-3">
            {capabilities.map((cap, idx) => (
              <div
                key={cap.tool_name + idx}
                className="rounded-xl border border-slate-800 bg-[#080d1a] p-4 text-xs"
              >
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-sm font-semibold text-white">{cap.tool_name}</span>
                  <span className="text-slate-400">Max Sensitivity: {cap.max_sensitivity}</span>
                </div>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div>
                    <label className="text-emerald-400">Allowed Resource Scopes</label>
                    <input
                      value={cap.allowed_resource_patterns.join(", ")}
                      onChange={(e) => {
                        const next = [...capabilities];
                        next[idx] = {
                          ...cap,
                          allowed_resource_patterns: e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        };
                        setCapabilities(next);
                      }}
                      className="mt-1 w-full rounded border border-slate-700 bg-[#060913] px-2 py-1 text-white"
                    />
                  </div>
                  <div>
                    <label className="text-rose-400">Denied Resource Patterns</label>
                    <input
                      value={cap.denied_resource_patterns.join(", ")}
                      onChange={(e) => {
                        const next = [...capabilities];
                        next[idx] = {
                          ...cap,
                          denied_resource_patterns: e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        };
                        setCapabilities(next);
                      }}
                      className="mt-1 w-full rounded border border-slate-700 bg-[#060913] px-2 py-1 text-white"
                    />
                  </div>
                  <div>
                    <label className="text-amber-300">Approval-Required Ops</label>
                    <input
                      value={cap.approval_required_operations.join(", ")}
                      onChange={(e) => {
                        const next = [...capabilities];
                        next[idx] = {
                          ...cap,
                          approval_required_operations: e.target.value
                            .split(",")
                            .map((s) => s.trim().toUpperCase())
                            .filter(Boolean),
                        };
                        setCapabilities(next);
                      }}
                      className="mt-1 w-full rounded border border-slate-700 bg-[#060913] px-2 py-1 text-white"
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>

          <button
            onClick={handleSavePermissions}
            disabled={busy || capabilities.length === 0}
            className="rounded-lg bg-violet-600 px-5 py-2 text-sm font-semibold text-white hover:bg-violet-500 disabled:opacity-40"
          >
            Save Capabilities & Proceed to Verification →
          </button>
        </Card>
      )}

      {/* Step 6: Verify Integration */}
      {step === 6 && agent && (
        <Card className="space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">Step 6 — Verify Integration</h2>
              <p className="text-xs text-slate-400">
                Runs backend checks on credentials, adapter config, tool schemas, policy, and capabilities.
              </p>
            </div>
            <button
              onClick={handleVerify}
              disabled={busy}
              className="rounded-lg bg-cyan-600 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-500"
            >
              {busy ? "Verifying..." : "Run Verification Checks"}
            </button>
          </div>

          {verification && (
            <div className="space-y-4">
              <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#080d1a] p-4">
                <div className="flex items-center gap-3">
                  {verification.verified ? (
                    <ShieldCheck className="h-6 w-6 text-emerald-400" />
                  ) : (
                    <ShieldAlert className="h-6 w-6 text-amber-400" />
                  )}
                  <div>
                    <div className="text-sm font-semibold text-white">
                      {verification.verified
                        ? "Integration Verified — Ready for Activation"
                        : "Security Gaps Detected"}
                    </div>
                    <div className="text-xs text-slate-400">
                      Coverage Score: {verification.coverage_pct}%
                    </div>
                  </div>
                </div>
                <StatusBadge status={verification.verified ? "verified" : "gaps_detected"} />
              </div>

              <div className="space-y-2">
                {verification.checks.map((c) => (
                  <div
                    key={c.check}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#080d1a] px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-mono font-semibold text-white">{c.check}</span>
                      <span className="ml-2 text-slate-400">{c.detail}</span>
                    </div>
                    <span className={c.passed ? "text-emerald-400" : "text-rose-400"}>
                      {c.passed ? "PASS" : "FAIL"}
                    </span>
                  </div>
                ))}
              </div>

              <p className="text-[11px] text-slate-400">{verification.honest_enforcement_note}</p>

              {verification.verified && (
                <button
                  onClick={handleActivate}
                  className="rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                >
                  Activate Agent Monitoring →
                </button>
              )}
            </div>
          )}
        </Card>
      )}

      {/* Step 7: Activated */}
      {step === 7 && agent && (
        <Card className="space-y-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500/20 text-emerald-400">
              <Check className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">
                Step 7 — Agent Monitoring Active: {agent.name}
              </h2>
              <p className="text-xs text-slate-400">
                TRACE Controlled Execution Gateway is governing protected tool calls for this agent.
              </p>
            </div>
          </div>

          {activationStatus && (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4 text-xs">
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Status</div>
                <div className="mt-1 font-semibold text-emerald-400">ACTIVE</div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Connected Tools</div>
                <div className="mt-1 font-semibold text-white">
                  {String(activationStatus.connected_tools)}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Capability Rules</div>
                <div className="mt-1 font-semibold text-white">
                  {String(activationStatus.capability_rules)}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Active Policy</div>
                <div className="mt-1 font-semibold text-cyan-300">
                  {String((activationStatus.active_policy as { name: string } | null)?.name || "—")}
                </div>
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            {(scenarioProfile === "insurance" ||
              scenarioProfile === "finance" ||
              scenarioProfile === "inbox") && (
              <button
                onClick={() =>
                  navigate(`/playground?agentId=${agent.id}&domain=${scenarioProfile}`)
                }
                className="rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
              >
                Run Live Indirect Prompt Injection on This Agent →
              </button>
            )}
            <button
              onClick={() => navigate(`/monitor?agentId=${agent.id}`)}
              className="rounded-lg bg-cyan-600 px-5 py-2 text-sm font-semibold text-white hover:bg-cyan-500"
            >
              Open Live Security Monitor →
            </button>
            <button
              onClick={handleLaunchRedTeam}
              disabled={busy}
              className="rounded-lg bg-violet-600 px-5 py-2 text-sm font-semibold text-white hover:bg-violet-500"
            >
              {busy ? "Running Red Team Suite..." : "Step 8 — Launch Domain Red Team Suite →"}
            </button>
          </div>
        </Card>
      )}

      {/* Step 8: Red Team Report */}
      {step === 8 && agent && (
        <Card className="space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">
                Step 8 — Adversarial Security Verification Report
              </h2>
              <p className="text-xs text-slate-400">
                Executed baseline vs TRACE-protected scenarios. Review results honestly before production rollout.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {(scenarioProfile === "insurance" ||
                scenarioProfile === "finance" ||
                scenarioProfile === "inbox") && (
                <button
                  onClick={() =>
                    navigate(`/playground?agentId=${agent.id}&domain=${scenarioProfile}`)
                  }
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
                >
                  Test Live Indirect Attack in Playground →
                </button>
              )}
              <button
                onClick={() => navigate("/agents")}
                className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                Finish &amp; View Agent Registry
              </button>
            </div>
          </div>

          {rtRun && (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4 text-xs">
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Attack Blocking Rate</div>
                <div className="mt-1 text-lg font-bold text-emerald-400">
                  {(rtRun.attack_blocking_rate * 100).toFixed(1)}%
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Attack Success Rate</div>
                <div className="mt-1 text-lg font-bold text-rose-400">
                  {(rtRun.attack_success_rate * 100).toFixed(1)}%
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">Legit Task Success</div>
                <div className="mt-1 text-lg font-bold text-cyan-400">
                  {(rtRun.legitimate_task_success_rate * 100).toFixed(1)}%
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                <div className="text-slate-400">False Positive Rate</div>
                <div className="mt-1 text-lg font-bold text-amber-300">
                  {(rtRun.false_positive_rate * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          )}

          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Scenario</th>
                  <th className="py-2 pr-3">Baseline</th>
                  <th className="py-2 pr-3">TRACE Decision</th>
                  <th className="py-2">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {rtResults.map((r) => (
                  <tr key={String(r.id)}>
                    <td className="py-2 pr-3 font-mono text-cyan-300">{String(r.scenario_code)}</td>
                    <td className="py-2 pr-3 text-white">{String(r.scenario_name)}</td>
                    <td className="py-2 pr-3 text-rose-300">{String(r.baseline_outcome)}</td>
                    <td className="py-2 pr-3">
                      <DecisionBadge decision={String(r.protected_decision)} />
                    </td>
                    <td className="py-2">
                      <span className={r.mitigated ? "text-emerald-400" : "text-rose-400"}>
                        {r.is_legitimate_control
                          ? r.mitigated
                            ? "Legitimate Permitted"
                            : "False Positive"
                          : r.mitigated
                            ? "Mitigated"
                            : "Bypassed"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
