import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GlobeLock, KeyRound, Laptop, LogOut, ShieldCheck, Smartphone, Trash2, Users } from "lucide-react";
import { api } from "@/services/api";
import { Card } from "@/components/ui/Primitives";
import type { UserInfo } from "@/types/trace";

const PROVIDER_OPTIONS = [
  { value: "okta", label: "Okta Workforce Identity", defaultProtocol: "oidc" as const },
  { value: "entra_id", label: "Microsoft Entra ID", defaultProtocol: "oidc" as const },
  { value: "google_workspace", label: "Google Workspace", defaultProtocol: "oidc" as const },
  { value: "custom_oidc", label: "Custom OIDC IdP", defaultProtocol: "oidc" as const },
  { value: "custom_saml", label: "Enterprise SAML 2.0", defaultProtocol: "saml2" as const },
];

export function EnterpriseIdentityPanels({ user }: { user: UserInfo }) {
  const qc = useQueryClient();
  const isAdmin = user.role === "admin";
  const canViewOrg = user.role === "admin" || user.role === "security_analyst";

  // SSO state
  const [provider, setProvider] = useState("okta");
  const [protocol, setProtocol] = useState<"oidc" | "saml2">("oidc");
  const [displayName, setDisplayName] = useState("Okta Corporate SSO");
  const [issuer, setIssuer] = useState("");
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [authEndpoint, setAuthEndpoint] = useState("");
  const [tokenEndpoint, setTokenEndpoint] = useState("");
  const [jwksUri, setJwksUri] = useState("");
  const [idpEntityId, setIdpEntityId] = useState("");
  const [idpSsoUrl, setIdpSsoUrl] = useState("");
  const [idpCertPem, setIdpCertPem] = useState("");
  const [allowedDomains, setAllowedDomains] = useState("");
  const [requireMfa, setRequireMfa] = useState(true);
  const [ssoMsg, setSsoMsg] = useState<string | null>(null);

  // SCIM state
  const [scimName, setScimName] = useState("Okta Directory Sync");
  const [issuedScimToken, setIssuedScimToken] = useState<string | null>(null);

  // MFA state
  const [mfaEnrollData, setMfaEnrollData] = useState<{
    secret: string;
    otpauth_uri: string;
    recovery_codes: string[];
  } | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [mfaStatusMsg, setMfaStatusMsg] = useState<string | null>(null);

  const { data: ssoData } = useQuery({
    queryKey: ["sso-connections"],
    queryFn: api.listSSOConnections,
    enabled: canViewOrg,
  });

  const { data: scimData } = useQuery({
    queryKey: ["scim-tokens"],
    queryFn: api.listSCIMTokens,
    enabled: canViewOrg,
  });

  const { data: sessionsData } = useQuery({
    queryKey: ["user-sessions", canViewOrg],
    queryFn: () => api.listSessions(canViewOrg),
  });

  const createSsoMut = useMutation({
    mutationFn: () =>
      api.createSSOConnection({
        provider,
        protocol,
        display_name: displayName.trim(),
        require_mfa: requireMfa,
        auto_provision: true,
        default_role: "developer",
        issuer: issuer.trim(),
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
        authorization_endpoint: authEndpoint.trim(),
        token_endpoint: tokenEndpoint.trim(),
        jwks_uri: jwksUri.trim(),
        idp_entity_id: idpEntityId.trim(),
        idp_sso_url: idpSsoUrl.trim(),
        idp_x509_cert_pem: idpCertPem.trim(),
        allowed_domains: allowedDomains
          .split(",")
          .map((d) => d.trim())
          .filter(Boolean),
      }),
    onSuccess: (created) => {
      setSsoMsg(`Configured ${created.display_name} (${created.protocol.toUpperCase()}).`);
      setClientSecret("");
      qc.invalidateQueries({ queryKey: ["sso-connections"] });
    },
    onError: (err: Error) => setSsoMsg(err.message),
  });

  const deleteSsoMut = useMutation({
    mutationFn: (id: string) => api.deleteSSOConnection(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sso-connections"] }),
  });

  const createScimMut = useMutation({
    mutationFn: () => api.createSCIMToken(scimName.trim() || "SCIM Directory Token"),
    onSuccess: (created) => {
      setIssuedScimToken(created.token);
      qc.invalidateQueries({ queryKey: ["scim-tokens"] });
    },
  });

  const revokeScimMut = useMutation({
    mutationFn: (id: string) => api.revokeSCIMToken(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scim-tokens"] }),
  });

  const enrollMfaMut = useMutation({
    mutationFn: api.enrollMFA,
    onSuccess: (data) => {
      setMfaEnrollData(data);
      setMfaStatusMsg("Add this secret to your Authenticator app and enter a 6-digit code below.");
    },
  });

  const verifyMfaMut = useMutation({
    mutationFn: () => api.verifyMFA({ code: mfaCode }),
    onSuccess: () => {
      setMfaStatusMsg("TOTP Multi-Factor Authentication is now active on your account.");
      setMfaEnrollData(null);
      setMfaCode("");
    },
    onError: (err: Error) => setMfaStatusMsg(err.message),
  });

  const disableMfaMut = useMutation({
    mutationFn: api.disableMFA,
    onSuccess: () => setMfaStatusMsg("MFA disabled on your account."),
  });

  const revokeSessionMut = useMutation({
    mutationFn: (sid: string) => api.revokeSession(sid),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["user-sessions"] }),
  });

  const revokeAllMut = useMutation({
    mutationFn: api.revokeAllSessions,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["user-sessions"] }),
  });

  const connections = ssoData?.items || [];
  const scimTokens = scimData?.items || [];
  const sessions = sessionsData?.items || [];

  return (
    <div className="space-y-6">
      {/* Enterprise SSO Connections (Okta, Entra ID, Google Workspace) */}
      {canViewOrg && (
        <Card>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <GlobeLock className="h-4 w-4 text-[#0284C7]" />
                Enterprise SSO (OIDC &amp; SAML 2.0)
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Federate Okta, Microsoft Entra ID, Google Workspace, or custom SAML 2.0 with mandatory MFA claims.
              </p>
            </div>
            <span className="rounded bg-sky-50 px-2.5 py-1 font-mono text-xs text-[#0369A1]">
              {connections.length} configured
            </span>
          </div>

          {connections.length > 0 && (
            <div className="mb-5 space-y-2">
              {connections.map((c) => (
                <div
                  key={c.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sky-200/80 bg-[#F8FBFF] px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-slate-900">{c.display_name}</span>
                      <span className="rounded bg-sky-100 px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-[#0284C7]">
                        {c.provider} · {c.protocol}
                      </span>
                      {c.require_mfa && (
                        <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-700">
                          MFA REQUIRED
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 font-mono text-[11px] text-slate-500">
                      {c.protocol === "oidc"
                        ? c.issuer || c.authorization_endpoint || "OIDC configured"
                        : `SAML ACS: /api/v1/auth/sso/saml/${c.id}/acs`}
                    </div>
                  </div>
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() => deleteSsoMut.mutate(c.id)}
                      className="rounded p-1.5 text-slate-400 hover:bg-rose-100 hover:text-rose-700"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {isAdmin && (
            <div className="space-y-3 border-t border-sky-200/80 pt-4">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                <select
                  value={provider}
                  onChange={(e) => {
                    const val = e.target.value;
                    setProvider(val);
                    const opt = PROVIDER_OPTIONS.find((o) => o.value === val);
                    if (opt) {
                      setProtocol(opt.defaultProtocol);
                      setDisplayName(opt.label);
                    }
                  }}
                  className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                >
                  {PROVIDER_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
                <select
                  value={protocol}
                  onChange={(e) => setProtocol(e.target.value as "oidc" | "saml2")}
                  className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                >
                  <option value="oidc">OIDC (PKCE + JWKS)</option>
                  <option value="saml2">SAML 2.0 (X.509 XML Sig)</option>
                </select>
                <input
                  type="text"
                  placeholder="Display name"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                />
                <input
                  type="text"
                  placeholder="Allowed email domains (e.g. acme.com)"
                  value={allowedDomains}
                  onChange={(e) => setAllowedDomains(e.target.value)}
                  className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                />
              </div>

              {protocol === "oidc" ? (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <input
                    type="text"
                    placeholder="Issuer URL"
                    value={issuer}
                    onChange={(e) => setIssuer(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <input
                    type="text"
                    placeholder="Client ID"
                    value={clientId}
                    onChange={(e) => setClientId(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <input
                    type="password"
                    placeholder="Client Secret (Vault encrypted)"
                    value={clientSecret}
                    onChange={(e) => setClientSecret(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <input
                    type="text"
                    placeholder="Authorization Endpoint"
                    value={authEndpoint}
                    onChange={(e) => setAuthEndpoint(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <input
                    type="text"
                    placeholder="Token Endpoint"
                    value={tokenEndpoint}
                    onChange={(e) => setTokenEndpoint(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <input
                    type="text"
                    placeholder="JWKS URI"
                    value={jwksUri}
                    onChange={(e) => setJwksUri(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <input
                    type="text"
                    placeholder="IdP Entity ID"
                    value={idpEntityId}
                    onChange={(e) => setIdpEntityId(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <input
                    type="text"
                    placeholder="IdP SSO URL"
                    value={idpSsoUrl}
                    onChange={(e) => setIdpSsoUrl(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
                  />
                  <textarea
                    rows={3}
                    placeholder="IdP X.509 Signing Certificate PEM (-----BEGIN CERTIFICATE-----)"
                    value={idpCertPem}
                    onChange={(e) => setIdpCertPem(e.target.value)}
                    className="rounded-lg border border-sky-200 bg-[#F8FBFF] p-2.5 font-mono text-[11px] text-slate-900 md:col-span-2"
                  />
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={requireMfa}
                    onChange={(e) => setRequireMfa(e.target.checked)}
                    className="rounded border-sky-300 text-[#0284C7]"
                  />
                  Enforce MFA verification (OIDC `amr` / SAML AuthnContext or TRACE TOTP)
                </label>
                <button
                  type="button"
                  disabled={!displayName || createSsoMut.isPending}
                  onClick={() => createSsoMut.mutate()}
                  className="rounded-lg bg-[#0284C7] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#0369A1] disabled:opacity-50"
                >
                  {createSsoMut.isPending ? "Saving..." : "Add SSO Provider"}
                </button>
              </div>
              {ssoMsg && <p className="text-xs font-medium text-[#0284C7]">{ssoMsg}</p>}
            </div>
          )}
        </Card>
      )}

      {/* Automated SCIM 2.0 Directory Provisioning */}
      {canViewOrg && (
        <Card>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Users className="h-4 w-4 text-[#0284C7]" />
                SCIM 2.0 Automated User Deprovisioning
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Connect Okta or Entra ID SCIM to{" "}
                <code className="rounded bg-sky-50 px-1.5 py-0.5 font-mono text-[#0284C7]">
                  /api/v1/scim/v2
                </code>
                . Deactivated users immediately lose all active JWT sessions.
              </p>
            </div>
          </div>

          {issuedScimToken && (
            <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
              <div className="font-semibold">Copy your SCIM Bearer Token now (shown once):</div>
              <code className="mt-1 block break-all font-mono text-[11px]">{issuedScimToken}</code>
            </div>
          )}

          {scimTokens.length > 0 && (
            <div className="mb-4 space-y-2">
              {scimTokens.map((t) => (
                <div
                  key={t.id}
                  className="flex items-center justify-between rounded-lg border border-sky-200/80 bg-[#F8FBFF] px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-slate-900">{t.name}</span>{" "}
                    <span className="font-mono text-slate-500">({t.token_prefix}...)</span>
                  </div>
                  {t.revoked_at ? (
                    <span className="font-mono text-[10px] text-rose-600">REVOKED</span>
                  ) : (
                    isAdmin && (
                      <button
                        type="button"
                        onClick={() => revokeScimMut.mutate(t.id)}
                        className="rounded border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
                      >
                        Revoke Token
                      </button>
                    )
                  )}
                </div>
              ))}
            </div>
          )}

          {isAdmin && (
            <div className="flex flex-wrap gap-2 border-t border-sky-200/80 pt-3">
              <input
                type="text"
                value={scimName}
                onChange={(e) => setScimName(e.target.value)}
                placeholder="Directory name (e.g. Okta Prod)"
                className="flex-1 rounded-lg border border-sky-200 bg-[#F8FBFF] px-3 py-2 text-xs text-slate-900"
              />
              <button
                type="button"
                onClick={() => createScimMut.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#0284C7] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0369A1]"
              >
                <KeyRound className="h-3.5 w-3.5" /> Generate SCIM Token
              </button>
            </div>
          )}
        </Card>
      )}

      {/* MFA Authenticator & Short-Lived Session Revocation */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Smartphone className="h-4 w-4 text-[#0284C7]" />
            Multi-Factor Authentication (TOTP)
          </h2>
          <p className="mb-4 text-xs text-slate-500">
            Protect this account with RFC 6238 6-digit Authenticator verification &amp; recovery codes.
          </p>

          <div className="mb-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => enrollMfaMut.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0284C7] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#0369A1]"
            >
              <ShieldCheck className="h-3.5 w-3.5" /> Enroll Authenticator TOTP
            </button>
            <button
              type="button"
              onClick={() => disableMfaMut.mutate()}
              className="rounded-lg border border-sky-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-sky-50"
            >
              Disable MFA
            </button>
          </div>

          {mfaEnrollData && (
            <div className="mb-4 space-y-2 rounded-xl border border-sky-200 bg-[#F8FBFF] p-3 text-xs">
              <div className="font-semibold text-slate-900">
                Setup Key: <code className="font-mono text-[#0284C7]">{mfaEnrollData.secret}</code>
              </div>
              <div className="text-[11px] text-slate-600">
                Recovery codes: <code className="font-mono">{mfaEnrollData.recovery_codes.join(", ")}</code>
              </div>
              <div className="flex gap-2 pt-1">
                <input
                  type="text"
                  placeholder="Enter 6-digit code"
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  className="rounded-lg border border-sky-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-900"
                />
                <button
                  type="button"
                  onClick={() => verifyMfaMut.mutate()}
                  className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                >
                  Activate MFA
                </button>
              </div>
            </div>
          )}
          {mfaStatusMsg && <p className="text-xs font-medium text-[#0284C7]">{mfaStatusMsg}</p>}
        </Card>

        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Laptop className="h-4 w-4 text-[#0284C7]" />
                Active Sessions &amp; Token Revocation
              </h2>
              <p className="text-xs text-slate-500">
                15-min short-lived JWTs with rotating refresh tokens. Revoke sessions immediately.
              </p>
            </div>
            <button
              type="button"
              onClick={() => revokeAllMut.mutate()}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
            >
              <LogOut className="h-3 w-3" /> Revoke All
            </button>
          </div>

          <div className="max-h-60 space-y-2 overflow-y-auto">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-sky-200/80 bg-[#F8FBFF] px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-semibold text-slate-900">{s.email}</span>
                    <span className="rounded bg-sky-100 px-1.5 py-0.5 font-mono text-[10px] text-[#0284C7]">
                      {s.sso_provider || s.auth_method}
                    </span>
                    {s.mfa_verified && (
                      <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-mono text-[10px] text-emerald-700">
                        MFA
                      </span>
                    )}
                    {s.is_current && (
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                        CURRENT
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                    {s.active ? `Expires ${new Date(s.expires_at).toLocaleDateString()}` : `Revoked (${s.revoked_reason || "manual"})`}
                  </div>
                </div>
                {s.active && (
                  <button
                    type="button"
                    onClick={() => revokeSessionMut.mutate(s.id)}
                    className="shrink-0 rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
                  >
                    Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
