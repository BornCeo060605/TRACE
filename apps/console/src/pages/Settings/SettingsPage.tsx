import React from "react";
import { Card, PageHeader } from "@/components/ui/Primitives";
import type { UserInfo } from "@/types/trace";

export function SettingsPage({ user }: { user: UserInfo }) {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Settings & Security Posture"
        subtitle="Organization tenant isolation, RBAC identity, and TRACE enforcement guarantees."
      />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-white">Organization & Identity</h2>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-400">Organization</dt>
              <dd className="font-semibold text-white">{user.organization_name}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Organization ID</dt>
              <dd className="font-mono text-slate-300">{user.organization_id}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Signed-in Principal</dt>
              <dd className="text-white">{user.email}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Assigned RBAC Role</dt>
              <dd className="font-semibold uppercase text-violet-300">{user.role}</dd>
            </div>
          </dl>
        </Card>

        <Card>
          <h2 className="mb-3 text-sm font-semibold text-white">Enforcement Guarantees & Scope</h2>
          <ul className="list-disc space-y-2 pl-4 text-xs text-slate-300">
            <li>Agent credentials are HMAC-SHA256 hashed at rest and shown only once at creation.</li>
            <li>Sensitive protected operations enforce fail-closed behavior if the gateway cannot evaluate.</li>
            <li>Approvals bind cryptographically via SHA-256 action_hash to exact arguments and policy version.</li>
            <li>
              Audit logs are separated into append-only hash-chained storage; production deployments should
              add external WORM anchoring for tamper-evidence against DB superusers.
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
