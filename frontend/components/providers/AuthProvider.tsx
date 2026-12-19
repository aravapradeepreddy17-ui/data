"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  User,
  createUserWithEmailAndPassword,
  onAuthStateChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
  updateProfile,
} from "firebase/auth";
import { auth, isFirebaseConfigured } from "@/lib/firebase";
import { apiFetch, setApiAuthContext, setApiAuthFailureHandler } from "@/lib/api";
import { DatasetMetadata } from "@/types";

export interface AppUser {
  uid: string;
  email: string | null;
  name: string | null;
  authMode: "firebase" | "local_dev";
}

interface AuthContextValue {
  user: AppUser | null;
  loading: boolean;
  theme: "light" | "dark";
  toggleTheme: () => void;
  datasets: DatasetMetadata[];
  activeDatasetId: string;
  setActiveDatasetId: (id: string) => void;
  refreshDatasets: () => Promise<void>;
  loginWithEmail: (email: string, password: string) => Promise<void>;
  registerWithEmail: (name: string, email: string, password: string) => Promise<void>;
  loginDevUser: (uid: string, email: string) => Promise<void>;
  resetPassword: (email: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const DEV_STORAGE_KEY = "datalens_dev_user";
const THEME_STORAGE_KEY = "datalens_theme";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AppUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [datasets, setDatasets] = useState<DatasetMetadata[]>([]);
  const [activeDatasetId, setActiveDatasetId] = useState<string>("");

  useEffect(() => {
    const savedTheme = (localStorage.getItem(THEME_STORAGE_KEY) as "light" | "dark") || "light";
    setTheme(savedTheme);
    document.documentElement.classList.toggle("dark", savedTheme === "dark");
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "light" ? "dark" : "light";
      localStorage.setItem(THEME_STORAGE_KEY, next);
      document.documentElement.classList.toggle("dark", next === "dark");
      return next;
    });
  }, []);

  const refreshDatasets = useCallback(async () => {
    try {
      const res = await apiFetch<{ datasets: DatasetMetadata[] }>("/datasets");
      setDatasets(res.datasets || []);
      setActiveDatasetId((prev) => {
        if (prev && res.datasets.some((d) => d.dataset_id === prev)) return prev;
        return res.datasets[0]?.dataset_id || "";
      });
    } catch {
      // backend might not be running yet or unauthenticated
    }
  }, []);

  useEffect(() => {
    if (isFirebaseConfigured && auth) {
      setApiAuthFailureHandler(() => {
        if (auth) {
          signOut(auth).catch(() => {});
        }
      });
      const unsub = onAuthStateChanged(auth, async (fbUser: User | null) => {
        if (fbUser) {
          setApiAuthContext({});
          setUser({
            uid: fbUser.uid,
            email: fbUser.email,
            name: fbUser.displayName || fbUser.email?.split("@")[0] || "Analyst",
            authMode: "firebase",
          });
          await apiFetch("/auth/verify", { method: "POST" }).catch(() => {});
          await refreshDatasets();
        } else {
          setApiAuthContext({});
          setUser(null);
          setDatasets([]);
        }
        setLoading(false);
      });
      return () => {
        setApiAuthFailureHandler(null);
        unsub();
      };
    } else {
      const raw = localStorage.getItem(DEV_STORAGE_KEY);
      if (raw) {
        try {
          const parsed = JSON.parse(raw) as AppUser;
          setApiAuthContext({ devUserId: parsed.uid, devUserEmail: parsed.email });
          setUser(parsed);
          refreshDatasets();
        } catch {
          localStorage.removeItem(DEV_STORAGE_KEY);
        }
      }
      setLoading(false);
    }
  }, [refreshDatasets]);

  const loginWithEmail = async (email: string, password: string) => {
    if (!auth) throw new Error("Firebase is not configured.");
    await signInWithEmailAndPassword(auth, email, password);
  };

  const registerWithEmail = async (name: string, email: string, password: string) => {
    if (!auth) throw new Error("Firebase is not configured.");
    const cred = await createUserWithEmailAndPassword(auth, email, password);
    if (name) {
      await updateProfile(cred.user, { displayName: name });
    }
  };

  const loginDevUser = async (uid: string, email: string) => {
    const devUser: AppUser = {
      uid: uid.trim(),
      email: email.trim() || `${uid.trim()}@local.dev`,
      name: uid.trim(),
      authMode: "local_dev",
    };
    setApiAuthContext({ devUserId: devUser.uid, devUserEmail: devUser.email });
    await apiFetch("/auth/verify", { method: "POST" });
    localStorage.setItem(DEV_STORAGE_KEY, JSON.stringify(devUser));
    setUser(devUser);
    await refreshDatasets();
  };

  const resetPassword = async (email: string) => {
    if (!auth) throw new Error("Firebase is not configured.");
    await sendPasswordResetEmail(auth, email);
  };

  const logout = async () => {
    if (isFirebaseConfigured && auth) {
      await signOut(auth);
    } else {
      localStorage.removeItem(DEV_STORAGE_KEY);
      setApiAuthContext({});
      setUser(null);
      setDatasets([]);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        theme,
        toggleTheme,
        datasets,
        activeDatasetId,
        setActiveDatasetId,
        refreshDatasets,
        loginWithEmail,
        registerWithEmail,
        loginDevUser,
        resetPassword,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
