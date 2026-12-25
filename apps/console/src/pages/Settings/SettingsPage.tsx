import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Shield, Trash2, UserPlus } from "lucide-react";
import { api } from "@/services/api";
import { EnterpriseIdentityPanels } from "@/pages/Settings/EnterpriseIdentityPanels";
import { Card, PageHeader } from "@/components/ui/Primitives";
import type { UserInfo } from "@/types/trace";

export function SettingsPage({ user }: { user: UserInfo }) {
  const qc = useQueryClient();
  const isAdmin = user.role === "admin";
  const canManageVault = user.role === "admin" || user.role === "security_analyst";

  // Team & RBAC state
  const [newEmail, setNewEmail] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("developer");
  const [teamMsg, setTeamMsg] = useState<string | null>(null);

  // Vault state
  const [secretName, setSecretName] = useState("");
  const [secretValue, setSecretValue] = useState("");
  const [secretProvider, setSecretProvider] = useState("stripe");
  const [secretDesc, setSecretDesc] = useState("");
  const [vaultMsg, setVaultMsg] = useState<string | null>(null);

  const { data: usersData } = useQuery({
    queryKey: ["org-users"],
    queryFn: api.listOrgUsers,
    enabled: user.role === "admin" || user.role === "security_analyst",
  });

  const { data: secretsData } = useQuery({
    queryKey: ["vault-secrets"],
    queryFn: api.listVaultSecrets,
  });

  const createUserMut = useMutation({
    mutationFn: () =>
      api.provisionOrgUser({
        email: newEmail.trim(),
        full_name: newFullName.trim(),
        password: newPassword,
        role: newRole,
      }),
    onSuccess: (created) => {
      setTeamMsg(`Provisioned ${created.email} (${created.role}).`);
      setNewEmail("");
      setNewFullName("");
      setNewPassword("");
      qc.invalidateQueries({ queryKey: ["org-users"] });
    },
    onError: (err: Error) => setTeamMsg(err.message),
  });

  const upsertSecretMut = useMutation({
    mutationFn: () =>
      api.upsertVaultSecret({
        name: secretName.trim(),
        value: secretValue,
        provider: secretProvider.trim() || "custom",
        description: secretDesc.trim(),
      }),
    onSuccess: (created) => {
      setVaultMsg(`Encrypted ${created.name} (${created.masked_preview}) into TRACE Vault.`);
      setSecretName("");
      setSecretValue("");
      setSecretDesc("");
      qc.invalidateQueries({ queryKey: ["vault-secrets"] });
    },
    onError: (err: Error) => setVaultMsg(err.message),
  });

  const deleteSecretMut = useMutation({
    mutationFn: (id: string) => api.deleteVaultSecret(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["vault-secrets"] }),
  });

  const members = usersData?.items || [];
  const secrets = secretsData?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Settings & Security Posture"
        subtitle="Tenant isolation, RBAC team governance with Separation of Duties, and TRACE Encrypted Secret Vault."
      />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Organization & Identity</h2>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-500">Organization</dt>
              <dd className="font-semibold text-slate-900">{user.organization_name}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Organization ID</dt>
              <dd className="font-mono text-slate-700">{user.organization_id}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Signed-in Principal</dt>
              <dd className="text-slate-900">{user.email}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Assigned RBAC Role</dt>
              <dd className="font-semibold uppercase text-[#0284C7]">{user.role}</dd>
            </div>
          </dl>
        </Card>

        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Enforcement Guarantees & Scope</h2>
          <ul className="list-disc space-y-2 pl-4 text-xs text-slate-700">
            <li>Agent credentials are HMAC-SHA256 hashed at rest and shown only once at creation.</li>
            <li>Sensitive protected operations fail closed if the gateway or policy cannot evaluate.</li>
            <li>Approvals bind cryptographically via SHA-256 action_hash and Separation of Duties.</li>
            <li>
              Outbound EXTERNAL_SEND / WRITE payloads undergo deterministic DLP credential/PII checks.
            </li>
          </ul>
        </Card>
      </div>

      {/* Team & RBAC Separation of Duties */}
      <Card>
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Shield className="h-4 w-4 text-[#0284C7]" />
              Team RBAC & Separation of Duties
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Developers and viewers cannot approve restricted tool calls; independent reviewers enforce two-person control.
            </p>
          </div>
          <span className="rounded bg-sky-50/80 px-2.5 py-1 text-xs font-mono text-slate-700">
            {members.length} members
          </span>
        </div>

        {members.length > 0 && (
          <div className="mb-5 overflow-x-auto rounded-lg border border-sky-200/80">
            <table className="w-full text-left text-xs">
              <thead className="bg-white text-slate-500">
                <tr>
                  <th className="px-3 py-2 font-medium">Name</th>
                  <th className="px-3 py-2 font-medium">Email</th>
                  <th className="px-3 py-2 font-medium">Role</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-100">
                {members.map((m) => (
                  <tr key={m.id} className="text-slate-700">
                    <td className="px-3 py-2 font-medium text-slate-900">{m.full_name}</td>
                    <td className="px-3 py-2 font-mono">{m.email}</td>
                    <td className="px-3 py-2">
                      <span className="rounded bg-sky-100 px-2 py-0.5 font-mono text-[11px] text-[#0284C7]">
                        {m.role}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-emerald-700">{m.is_active ? "active" : "disabled"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {isAdmin && (
          <div className="grid grid-cols-1 gap-3 border-t border-sky-200/80 pt-4 md:grid-cols-5">
            <input
              type="text"
              placeholder="Full name"
              value={newFullName}
              onChange={(e) => setNewFullName(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            />
            <input
              type="email"
              placeholder="Email address"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            />
            <input
              type="password"
              placeholder="Initial password (>=10 chars)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            >
              <option value="developer">developer</option>
              <option value="approver">approver</option>
              <option value="security_analyst">security_analyst</option>
              <option value="viewer">viewer</option>
              <option value="admin">admin</option>
            </select>
            <button
              type="button"
              disabled={!newEmail || newPassword.length < 10 || createUserMut.isPending}
              onClick={() => createUserMut.mutate()}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-blue-500 disabled:opacity-50"
            >
              <UserPlus className="h-3.5 w-3.5" />
              {createUserMut.isPending ? "Adding..." : "Provision User"}
            </button>
          </div>
        )}
        {teamMsg && <p className="mt-2 text-xs text-[#0284C7]">{teamMsg}</p>}
      </Card>

      {/* Encrypted Secret Vault */}
      <Card>
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <KeyRound className="h-4 w-4 text-[#0EA5E9]" />
              TRACE Encrypted Secret Vault
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Reference secrets in tools via{" "}
              <code className="rounded bg-sky-50/80 px-1.5 py-0.5 font-mono text-[#0284C7]">
                vault://SECRET_NAME
              </code>
              . Plaintext credentials are injected only after ALLOW/APPROVAL and scrubbed from audit logs.
            </p>
          </div>
        </div>

        {secrets.length > 0 && (
          <div className="mb-5 space-y-2">
            {secrets.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-lg border border-sky-200/80 bg-white px-3 py-2.5 text-xs"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-[#0284C7]">{s.name}</span>
                    <span className="rounded bg-sky-50/80 px-1.5 py-0.5 text-[10px] uppercase text-slate-700">
                      {s.provider}
                    </span>
                    <span className="font-mono text-slate-500">{s.masked_preview}</span>
                  </div>
                  {s.description && <p className="mt-0.5 text-slate-500">{s.description}</p>}
                </div>
                {isAdmin && (
                  <button
                    type="button"
                    onClick={() => deleteSecretMut.mutate(s.id)}
                    className="rounded p-1.5 text-slate-500 transition hover:bg-rose-100 hover:text-rose-700"
                    title="Revoke secret"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {canManageVault && (
          <div className="grid grid-cols-1 gap-3 border-t border-sky-200/80 pt-4 md:grid-cols-5">
            <input
              type="text"
              placeholder="SECRET_NAME"
              value={secretName}
              onChange={(e) => setSecretName(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 font-mono text-xs text-slate-900"
            />
            <input
              type="password"
              placeholder="Secret plaintext value"
              value={secretValue}
              onChange={(e) => setSecretValue(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            />
            <input
              type="text"
              placeholder="Provider (e.g. stripe)"
              value={secretProvider}
              onChange={(e) => setSecretProvider(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            />
            <input
              type="text"
              placeholder="Description"
              value={secretDesc}
              onChange={(e) => setSecretDesc(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs text-slate-900"
            />
            <button
              type="button"
              disabled={!secretName || secretValue.length < 4 || upsertSecretMut.isPending}
              onClick={() => upsertSecretMut.mutate()}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-cyan-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
            >
              <KeyRound className="h-3.5 w-3.5" />
              {upsertSecretMut.isPending ? "Encrypting..." : "Store / Rotate"}
            </button>
          </div>
        )}
        {vaultMsg && <p className="mt-2 text-xs text-[#0284C7]">{vaultMsg}</p>}
      </Card>

      <EnterpriseIdentityPanels user={user} />
    </div>
  );
}
