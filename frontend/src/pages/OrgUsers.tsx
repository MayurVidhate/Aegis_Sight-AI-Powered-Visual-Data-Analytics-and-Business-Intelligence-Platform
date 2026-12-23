import {
  Copy,
  Loader2,
  Mail,
  Search,
  Trash2,
  UserCheck,
  UserMinus,
  UserPlus,
  X,
} from "lucide-react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { useToast } from "../context/ToastContext";
import type { OrganizationInvitation, OrganizationMemberDetail, OrganizationRole } from "../types";

const ROLE_OPTIONS: { value: OrganizationRole; label: string }[] = [
  { value: "org_admin", label: "Organization Admin" },
  { value: "safety_officer", label: "Safety Officer" },
  { value: "supervisor", label: "Supervisor" },
  { value: "viewer", label: "Viewer" },
];

export function OrgUsersPage() {
  const toast = useToast();
  const [members, setMembers] = useState<OrganizationMemberDetail[]>([]);
  const [invitations, setInvitations] = useState<OrganizationInvitation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<OrganizationRole>("safety_officer");
  const [inviting, setInviting] = useState(false);
  const [latestInviteUrl, setLatestInviteUrl] = useState<string | null>(null);

  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmRemove, setConfirmRemove] = useState<OrganizationMemberDetail | null>(null);
  const [confirmDeactivate, setConfirmDeactivate] = useState<OrganizationMemberDetail | null>(null);

  const load = useCallback(async () => {
    setError("");
    try {
      const [m, inv] = await Promise.all([
        api.organizations.members({
          search: search || undefined,
          role: roleFilter || undefined,
          status: statusFilter || undefined,
        }),
        api.organizations.invitations(),
      ]);
      setMembers(m);
      setInvitations(inv);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load organization members.");
    } finally {
      setLoading(false);
    }
  }, [search, roleFilter, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleInvite = async (e: FormEvent) => {
    e.preventDefault();
    setInviting(true);
    setLatestInviteUrl(null);
    try {
      const created = await api.organizations.invite(inviteEmail.trim(), inviteRole);
      toast.success(`Invitation sent to ${created.email}.`);
      setInviteEmail("");
      if (created.invite_url) {
        setLatestInviteUrl(created.invite_url);
      } else {
        setInviteOpen(false);
      }
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to send invitation.");
    } finally {
      setInviting(false);
    }
  };

  const handleRoleChange = async (member: OrganizationMemberDetail, nextRole: OrganizationRole) => {
    setBusyId(member.id);
    try {
      await api.organizations.updateMember(member.id, { role: nextRole });
      toast.success(`Updated role for ${member.email}.`);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update role.");
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleStatus = async (member: OrganizationMemberDetail) => {
    const nextStatus = member.membership_status === "active" ? "deactivated" : "active";
    setBusyId(member.id);
    try {
      await api.organizations.updateMember(member.id, { membership_status: nextStatus });
      toast.success(
        `${member.email} ${nextStatus === "active" ? "reactivated" : "deactivated"}.`
      );
      setConfirmDeactivate(null);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update status.");
    } finally {
      setBusyId(null);
    }
  };

  const handleRemove = async (member: OrganizationMemberDetail) => {
    setBusyId(member.id);
    try {
      await api.organizations.removeMember(member.id);
      toast.success(`Removed ${member.email} from the organization.`);
      setConfirmRemove(null);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to remove member.");
    } finally {
      setBusyId(null);
    }
  };

  const handleRevokeInvite = async (inv: OrganizationInvitation) => {
    try {
      await api.organizations.revokeInvitation(inv.id);
      toast.info(`Revoked invitation for ${inv.email}.`);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to revoke invitation.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Organization Admin"
        title="User Management"
        description="Invite team members, assign RBAC roles, and manage organization access."
        actions={
          <button
            type="button"
            onClick={() => {
              setLatestInviteUrl(null);
              setInviteOpen(true);
            }}
            className="aegis-btn-primary"
          >
            <UserPlus className="h-4 w-4" />
            <span>Invite User</span>
          </button>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}

      {/* Filters */}
      <div className="flex flex-col gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name or email..."
            className="aegis-input pl-10"
          />
        </div>
        <select
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value)}
          className="aegis-input sm:w-48"
        >
          <option value="">All Roles</option>
          {ROLE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="aegis-input sm:w-44"
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="deactivated">Deactivated</option>
        </select>
      </div>

      {/* Members Table */}
      <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-6 py-4">
          <h2 className="text-sm font-bold text-slate-900">Organization Members ({members.length})</h2>
        </div>
        {loading ? (
          <div className="p-6">
            <LoadingBlock label="Loading members..." />
          </div>
        ) : members.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No members matched">Try adjusting your search or filters.</EmptyState>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3">User</th>
                  <th className="px-6 py-3">Role</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">Last Login</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {members.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50/70">
                    <td className="px-6 py-3.5">
                      <p className="font-semibold text-slate-900">{m.full_name || "Unnamed User"}</p>
                      <p className="text-xs text-slate-500">{m.email}</p>
                    </td>
                    <td className="px-6 py-3.5">
                      <select
                        value={m.role}
                        disabled={busyId === m.id}
                        onChange={(e) => handleRoleChange(m, e.target.value as OrganizationRole)}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 focus:border-teal-500 focus:outline-none"
                      >
                        {ROLE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-6 py-3.5">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          m.membership_status === "active" && m.user_is_active
                            ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                            : "bg-slate-100 text-slate-600 ring-1 ring-slate-200"
                        }`}
                      >
                        {m.membership_status === "active" ? "Active" : "Deactivated"}
                      </span>
                    </td>
                    <td className="px-6 py-3.5 text-xs text-slate-500">
                      {m.last_login ? new Date(m.last_login).toLocaleString() : "Never"}
                    </td>
                    <td className="px-6 py-3.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {m.membership_status === "active" ? (
                          <button
                            type="button"
                            disabled={busyId === m.id}
                            onClick={() => setConfirmDeactivate(m)}
                            title="Deactivate member"
                            className="rounded-lg border border-amber-200 bg-amber-50 p-1.5 text-amber-700 hover:bg-amber-100"
                          >
                            <UserMinus className="h-4 w-4" />
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={busyId === m.id}
                            onClick={() => handleToggleStatus(m)}
                            title="Reactivate member"
                            className="rounded-lg border border-emerald-200 bg-emerald-50 p-1.5 text-emerald-700 hover:bg-emerald-100"
                          >
                            <UserCheck className="h-4 w-4" />
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={busyId === m.id}
                          onClick={() => setConfirmRemove(m)}
                          title="Remove from organization"
                          className="rounded-lg border border-rose-200 bg-rose-50 p-1.5 text-rose-700 hover:bg-rose-100"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Invitations */}
      <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-6 py-4">
          <h2 className="text-sm font-bold text-slate-900">Invitations ({invitations.length})</h2>
        </div>
        {invitations.length === 0 ? (
          <div className="p-6 text-center text-sm text-slate-500">No invitations sent yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3">Email</th>
                  <th className="px-6 py-3">Role</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">Expires</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invitations.map((inv) => (
                  <tr key={inv.id}>
                    <td className="px-6 py-3 font-medium text-slate-900">{inv.email}</td>
                    <td className="px-6 py-3 text-xs font-semibold text-slate-600">{inv.role_label}</td>
                    <td className="px-6 py-3">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                          inv.status === "pending"
                            ? "bg-sky-50 text-sky-700 ring-1 ring-sky-200"
                            : inv.status === "accepted"
                            ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                            : "bg-slate-100 text-slate-600 ring-1 ring-slate-200"
                        }`}
                      >
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-6 py-3 text-xs text-slate-500">
                      {new Date(inv.expires_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 text-right">
                      {inv.status === "pending" ? (
                        <button
                          type="button"
                          onClick={() => handleRevokeInvite(inv)}
                          className="text-xs font-semibold text-rose-600 hover:text-rose-700"
                        >
                          Revoke
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Invite Modal */}
      {inviteOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          className="aegis-modal-backdrop fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-sm"
        >
          <div className="aegis-modal-panel w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Invite Team Member</h3>
              <button
                type="button"
                onClick={() => setInviteOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {latestInviteUrl ? (
              <div className="space-y-4">
                <p className="text-sm text-slate-700">
                  Invitation created! In development mode without SMTP configured, share this link
                  directly with the invited user:
                </p>
                <div className="flex items-center gap-2 rounded-xl border border-teal-200 bg-teal-50 p-3">
                  <input
                    type="text"
                    readOnly
                    value={latestInviteUrl}
                    className="w-full bg-transparent text-xs font-medium text-teal-900 outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard.writeText(latestInviteUrl);
                      toast.success("Invite link copied.");
                    }}
                    className="shrink-0 rounded-lg bg-teal-600 p-1.5 text-white hover:bg-teal-700"
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => setInviteOpen(false)}
                  className="aegis-btn-primary w-full"
                >
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleInvite} className="space-y-4">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                    Work Email
                  </label>
                  <div className="relative">
                    <Mail className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                    <input
                      type="email"
                      required
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="colleague@company.com"
                      className="aegis-input pl-10"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">Role</label>
                  <select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value as OrganizationRole)}
                    className="aegis-input"
                  >
                    {ROLE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setInviteOpen(false)}
                    className="aegis-btn-secondary"
                  >
                    Cancel
                  </button>
                  <button type="submit" disabled={inviting} className="aegis-btn-primary">
                    {inviting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        <span>Sending...</span>
                      </>
                    ) : (
                      <span>Send Invitation</span>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={Boolean(confirmDeactivate)}
        tone="warning"
        title="Deactivate Member?"
        description={
          <span>
            <strong>{confirmDeactivate?.email}</strong> will lose access to this organization until
            reactivated.
          </span>
        }
        confirmLabel="Deactivate"
        busy={busyId === confirmDeactivate?.id}
        onCancel={() => setConfirmDeactivate(null)}
        onConfirm={() => confirmDeactivate && handleToggleStatus(confirmDeactivate)}
      />

      <ConfirmDialog
        open={Boolean(confirmRemove)}
        tone="danger"
        title="Remove Member from Organization?"
        description={
          <span>
            Remove <strong>{confirmRemove?.email}</strong> permanently from this organization? Their
            historical audit records will be preserved.
          </span>
        }
        confirmLabel="Remove Member"
        busy={busyId === confirmRemove?.id}
        onCancel={() => setConfirmRemove(null)}
        onConfirm={() => confirmRemove && handleRemove(confirmRemove)}
      />
    </div>
  );
}
