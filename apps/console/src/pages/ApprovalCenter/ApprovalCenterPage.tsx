import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import {
  Card,
  EmptyState,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from "@/components/ui/Primitives";

export function ApprovalCenterPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("PENDING");
  const [comments, setComments] = useState<Record<string, string>>({});
  const [execFeedback, setExecFeedback] = useState<string>("");

  const { data } = useQuery({
    queryKey: ["approvals", statusFilter],
    queryFn: () => api.listApprovals(statusFilter || undefined),
    refetchInterval: 6000,
  });

  const approveMut = useMutation({
    mutationFn: ({ id, comment }: { id: string; comment: string }) =>
      api.approveRequest(id, comment),
    onSuccess: (res) => {
      setExecFeedback(
        `Approval ${res.approval_id} -> ${res.status} (executed=${String(res.executed)}).`
      );
      qc.invalidateQueries({ queryKey: ["approvals"] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const rejectMut = useMutation({
    mutationFn: ({ id, comment }: { id: string; comment: string }) =>
      api.rejectRequest(id, comment),
    onSuccess: (res) => {
      setExecFeedback(`Approval ${res.approval_id} rejected.`);
      qc.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const items = data?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Human Approval Center"
        subtitle="Approving an action verifies its cryptographic action_hash and executes the exact approved payload."
        actions={
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-xs text-white"
          >
            <option value="PENDING">Pending</option>
            <option value="EXECUTED">Executed</option>
            <option value="REJECTED">Rejected</option>
            <option value="">All</option>
          </select>
        }
      />

      {execFeedback && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
          {execFeedback}
        </div>
      )}

      {items.length === 0 ? (
        <EmptyState
          title="No approval requests in this queue"
          description="Sensitive operations flagged by policy or capability rules halt execution and appear here for human authorization."
        />
      ) : (
        <div className="space-y-4">
          {items.map((ar) => (
            <Card key={ar.id}>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2.5">
                    <h3 className="text-base font-semibold text-white">
                      {ar.agent_name} → <span className="font-mono text-cyan-300">{ar.tool_name}</span>
                    </h3>
                    <RiskBadge risk={ar.risk_level} />
                    <StatusBadge status={ar.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    Operation: <span className="text-slate-200">{ar.requested_operation}</span> •
                    Target: <span className="font-mono text-slate-200">{ar.target_resource || "—"}</span> •
                    Policy: <span className="text-violet-300">{ar.policy_id} v{ar.policy_version}</span>
                  </p>
                </div>
                <span className="font-mono text-[11px] text-slate-500">
                  hash: {ar.action_hash.slice(0, 16)}...
                </span>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
                <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                  <div className="font-semibold text-slate-400">Original User Task</div>
                  <div className="mt-1 text-slate-200">{ar.original_user_task || "—"}</div>
                  <div className="mt-2 font-semibold text-slate-400">Approval Trigger Reason</div>
                  <div className="mt-1 text-amber-300">{ar.reason}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#080d1a] p-3">
                  <div className="font-semibold text-slate-400">Exact Bound Arguments</div>
                  <pre className="mt-1 overflow-x-auto font-mono text-[11px] text-cyan-200">
                    {JSON.stringify(ar.arguments, null, 2)}
                  </pre>
                </div>
              </div>

              {ar.status === "PENDING" && (
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <input
                    value={comments[ar.id] || ""}
                    onChange={(e) => setComments((c) => ({ ...c, [ar.id]: e.target.value }))}
                    placeholder="Reviewer justification comment..."
                    className="flex-1 rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-1.5 text-xs text-white"
                  />
                  <button
                    onClick={() =>
                      approveMut.mutate({ id: ar.id, comment: comments[ar.id] || "Approved by reviewer" })
                    }
                    className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    Approve & Execute
                  </button>
                  <button
                    onClick={() =>
                      rejectMut.mutate({ id: ar.id, comment: comments[ar.id] || "Rejected by reviewer" })
                    }
                    className="rounded-lg bg-rose-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    Reject
                  </button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
