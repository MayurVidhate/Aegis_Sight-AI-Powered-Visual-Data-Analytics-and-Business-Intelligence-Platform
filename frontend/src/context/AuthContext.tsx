import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import type { User } from "../types";

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  isAuthenticated: boolean;
  login: (email: string, pass: string) => Promise<void>;
  register: (email: string, pass: string, name?: string) => Promise<void>;
  logout: () => void;
  updateProfile: (name?: string, currentPass?: string, newPass?: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("aegis_token"));
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    async function loadUser() {
      if (!token) {
        setUser(null);
        setLoading(false);
        return;
      }
      try {
        const profile = await api.auth.me();
        setUser(profile);
      } catch {
        // If token is invalid or expired, clear it
        localStorage.removeItem("aegis_token");
        setToken(null);
        setUser(null);
      } finally {
        setLoading(false);
      }
    }
    loadUser();
  }, [token]);

  const login = async (email: string, pass: string) => {
    const res = await api.auth.login(email, pass);
    localStorage.setItem("aegis_token", res.access_token);
    setToken(res.access_token);
    if (res.user) {
      setUser(res.user);
    } else {
      const profile = await api.auth.me();
      setUser(profile);
    }
  };

  const register = async (email: string, pass: string, name?: string) => {
    const res = await api.auth.register(email, pass, name);
    localStorage.setItem("aegis_token", res.access_token);
    setToken(res.access_token);
    if (res.user) {
      setUser(res.user);
    } else {
      const profile = await api.auth.me();
      setUser(profile);
    }
  };

  const logout = () => {
    localStorage.removeItem("aegis_token");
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

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        isAuthenticated: !!token && !!user,
        login,
        register,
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
