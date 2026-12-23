import { Building2, Loader2, Save, Upload } from "lucide-react";
import { type ChangeEvent, type FormEvent, useEffect, useState } from "react";
import { api, mediaSrc } from "../api";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { OrganizationDetail } from "../types";

export function OrgSettingsPage() {
  const { refreshAuth } = useAuth();
  const toast = useToast();

  const [org, setOrg] = useState<OrganizationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploadingLogo, setUploadingLogo] = useState(false);
  const [error, setError] = useState("");

  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("");
  const [description, setDescription] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [address, setAddress] = useState("");
  const [supervisorEmail, setSupervisorEmail] = useState("");
  const [defaultZone, setDefaultZone] = useState("");

  useEffect(() => {
    let active = true;
    api.organizations
      .me()
      .then((data) => {
        if (!active) return;
        setOrg(data);
        setName(data.name);
        setIndustry(data.industry || "");
        setDescription(data.description || "");
        setContactEmail(data.contact_email || "");
        setContactPhone(data.contact_phone || "");
        setAddress(data.address || "");
        setSupervisorEmail(String(data.preferences?.supervisor_email ?? ""));
        setDefaultZone(String(data.preferences?.default_zone ?? ""));
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load organization.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const updated = await api.organizations.update({
        name: name.trim(),
        industry: industry.trim(),
        description: description.trim(),
        contact_email: contactEmail.trim(),
        contact_phone: contactPhone.trim(),
        address: address.trim(),
        preferences: {
          supervisor_email: supervisorEmail.trim(),
          default_zone: defaultZone.trim(),
        },
      });
      setOrg(updated);
      await refreshAuth();
      toast.success("Organization profile saved.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to save organization settings.";
      setError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleLogoChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingLogo(true);
    try {
      const updated = await api.organizations.uploadLogo(file);
      setOrg(updated);
      await refreshAuth();
      toast.success("Organization logo updated.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Logo upload failed.");
    } finally {
      setUploadingLogo(false);
      e.target.value = "";
    }
  };

  if (loading) return <LoadingBlock label="Loading organization profile..." />;
  if (error && !org) return <ErrorBanner message={error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Organization Admin"
        title="Organization Settings"
        description="Manage your company profile, branding, contact details, and alert preferences."
      />

      {error ? <ErrorBanner message={error} /> : null}

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <section className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
          <h2 className="text-sm font-bold text-slate-900">Organization Logo</h2>
          <p className="mt-1 text-xs text-slate-500">PNG, JPG, or WebP up to 2 MB.</p>
          <div className="mt-5 flex flex-col items-center gap-4">
            <div className="flex h-28 w-28 items-center justify-center overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 text-teal-600">
              {org?.logo_url ? (
                <img
                  src={`${mediaSrc(org.logo_url)}&v=${encodeURIComponent(org.updated_at)}`}
                  alt={org.name}
                  className="h-full w-full object-cover"
                />
              ) : (
                <Building2 className="h-10 w-10" />
              )}
            </div>
            <label className="aegis-btn-secondary w-full cursor-pointer justify-center">
              {uploadingLogo ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Uploading...</span>
                </>
              ) : (
                <>
                  <Upload className="h-4 w-4" />
                  <span>Upload Logo</span>
                </>
              )}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={handleLogoChange}
                disabled={uploadingLogo}
              />
            </label>
            <div className="w-full rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              <p>
                <span className="font-semibold text-slate-800">Slug:</span> {org?.slug}
              </p>
              <p className="mt-1">
                <span className="font-semibold text-slate-800">Status:</span>{" "}
                <span className="capitalize">{org?.status}</span>
              </p>
            </div>
          </div>
        </section>

        <form
          onSubmit={handleSave}
          className="space-y-5 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Company Name
              </label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="aegis-input"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">Industry</label>
              <input
                type="text"
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                className="aegis-input"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">Description</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="aegis-input"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Contact Email
              </label>
              <input
                type="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                className="aegis-input"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Contact Phone
              </label>
              <input
                type="text"
                value={contactPhone}
                onChange={(e) => setContactPhone(e.target.value)}
                className="aegis-input"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">Address</label>
            <input
              type="text"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="aegis-input"
            />
          </div>

          <div className="border-t border-slate-100 pt-5">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Safety Preferences</h3>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                  Supervisor Alert Email
                </label>
                <input
                  type="email"
                  value={supervisorEmail}
                  onChange={(e) => setSupervisorEmail(e.target.value)}
                  placeholder="supervisor@company.com"
                  className="aegis-input"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                  Default Work Zone
                </label>
                <input
                  type="text"
                  value={defaultZone}
                  onChange={(e) => setDefaultZone(e.target.value)}
                  placeholder="Zone A"
                  className="aegis-input"
                />
              </div>
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <button type="submit" disabled={saving} className="aegis-btn-primary">
              {saving ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Saving...</span>
                </>
              ) : (
                <>
                  <Save className="h-4 w-4" />
                  <span>Save Changes</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
