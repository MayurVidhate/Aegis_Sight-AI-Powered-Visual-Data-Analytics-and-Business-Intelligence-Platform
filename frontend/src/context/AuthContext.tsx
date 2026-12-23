import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import type { AuthToken, Membership, OrganizationRole, OrganizationSummary, User } from "../types";

export type OrgRegistrationPayload = {
  company_name: string;
  organization_email: string;
  industry?: string;
  description?: string;
  admin_full_name: string;
  admin_email: string;
  password: string;
  confirm_password: string;
};

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  isAuthenticated: boolean;
  activeOrganization: OrganizationSummary | null;
  activeRole: OrganizationRole | null;
  memberships: Membership[];
  permissions: string[];
  hasPermission: (permission: string) => boolean;
  login: (email: string, pass: string, orgId?: number) => Promise<AuthToken>;
  register: (email: string, pass: string, name?: string) => Promise<void>;
  registerOrganization: (payload: OrgRegistrationPayload) => Promise<void>;
  applyAuthSession: (res: AuthToken & { user?: User | null }) => Promise<void>;
  switchOrganization: (organizationId: number) => Promise<void>;
  refreshAuth: () => Promise<void>;
  logout: () => void;
  updateProfile: (name?: string, currentPass?: string, newPass?: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const TOKEN_KEY = "aegis_token";
const ORG_KEY = "aegis_org_id";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const persistOrg = (org?: OrganizationSummary | null) => {
    if (org?.id) {
      localStorage.setItem(ORG_KEY, String(org.id));
    } else {
      localStorage.removeItem(ORG_KEY);
    }
  };

  const loadUser = useCallback(async (currentToken: string | null) => {
    if (!currentToken) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const profile = await api.auth.me();
      setUser(profile);
      persistOrg(profile.active_organization);
    } catch {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(ORG_KEY);
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUser(token);
  }, [token, loadUser]);

  const applyAuthSession = useCallback(async (res: AuthToken & { user?: User | null }) => {
    localStorage.setItem(TOKEN_KEY, res.access_token);
    const activeOrg = res.active_organization ?? res.user?.active_organization ?? null;
    persistOrg(activeOrg);
    setToken(res.access_token);
    if (res.user) {
      setUser(res.user);
    } else {
      const profile = await api.auth.me();
      setUser(profile);
      persistOrg(profile.active_organization);
    }
  }, []);

  const login = async (email: string, pass: string, orgId?: number): Promise<AuthToken> => {
    const res = await api.auth.login(email, pass, orgId);
    // If user belongs to multiple orgs and hasn't chosen yet, let Login UI prompt selection
    if (res.requires_org_selection && !orgId) {
      return res;
    }
    await applyAuthSession(res);
    return res;
  };

  const register = async (email: string, pass: string, name?: string) => {
    const res = await api.auth.register(email, pass, name);
    await applyAuthSession(res);
  };

  const registerOrganization = async (payload: OrgRegistrationPayload) => {
    const res = await api.organizations.register(payload);
    await applyAuthSession(res);
  };

  const switchOrganization = async (organizationId: number) => {
    const res = await api.organizations.switch(organizationId);
    await applyAuthSession(res);
  };

  const refreshAuth = useCallback(async () => {
    await loadUser(localStorage.getItem(TOKEN_KEY));
  }, [loadUser]);

  const logout = () => {
    api.auth.logout().catch(() => {
      // Ignore logout audit errors during client sign-out
    });
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(ORG_KEY);
    setToken(null);
    setUser(null);
  };

  const updateProfile = async (name?: string, currentPass?: string, newPass?: string) => {
    const updated = await api.auth.updateProfile({
      full_name: name,
      current_password: currentPass,
      new_password: newPass,
    });
    setUser(updated);
  };

  const activeOrganization = user?.active_organization ?? null;
  const activeRole = (user?.active_role ?? null) as OrganizationRole | null;
  const memberships = user?.memberships ?? [];
  const permissions = user?.permissions ?? [];

  const hasPermission = useCallback(
    (permission: string) => permissions.includes(permission),
    [permissions]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        isAuthenticated: !!token && !!user,
        activeOrganization,
        activeRole,
        memberships,
        permissions,
        hasPermission,
        login,
        register,
        registerOrganization,
        applyAuthSession,
        switchOrganization,
        refreshAuth,
        logout,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
