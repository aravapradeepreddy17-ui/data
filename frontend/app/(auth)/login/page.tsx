"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/providers/AuthProvider";
import { isFirebaseConfigured, isLocalDevFallbackEnabled } from "@/lib/firebase";

export default function LoginPage() {
  const router = useRouter();
  const { loginWithEmail, loginDevUser } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [devUid, setDevUid] = useState("analyst_demo");
  const [devEmail, setDevEmail] = useState("analyst@datalens.local");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleFirebaseLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await loginWithEmail(email, password);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to sign in.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDevLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await loginDevUser(devUid, devEmail);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Local dev sign-in failed. Is the backend running?");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg-app)] p-4">
      <div className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--accent)] text-white font-bold">
            DL
          </div>
          <div>
            <h1 className="text-xl font-semibold">DataLens AI</h1>
            <p className="text-xs text-[var(--text-muted)]">Excel & CSV Analytics with RAG + Gemini</p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            {error}
          </div>
        )}

        {isFirebaseConfigured ? (
          <form onSubmit={handleFirebaseLogin} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
                placeholder="you@company.com"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
                placeholder="••••••••"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-[var(--accent)] py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
            >
              {submitting ? "Signing in..." : "Sign in"}
            </button>
            <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
              <Link href="/forgot-password" className="hover:underline">
                Forgot password?
              </Link>
              <Link href="/register" className="font-medium text-[var(--accent)] hover:underline">
                Create account
              </Link>
            </div>
          </form>
        ) : isLocalDevFallbackEnabled ? (
          <form onSubmit={handleDevLogin} className="space-y-4">
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
              Firebase Web credentials are not configured in <code>.env.local</code>. Using explicit Local Dev Mode.
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Workspace User ID</label>
              <input
                type="text"
                required
                value={devUid}
                onChange={(e) => setDevUid(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Email</label>
              <input
                type="email"
                required
                value={devEmail}
                onChange={(e) => setDevEmail(e.target.value)}
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-[var(--accent)] py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-60"
            >
              {submitting ? "Connecting..." : "Continue in Local Dev Mode"}
            </button>
          </form>
        ) : (
          <div className="rounded-lg border border-red-300 bg-red-50 p-4 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            <p className="font-semibold">Firebase Authentication is not configured.</p>
            <p className="mt-1">
              Set <code>NEXT_PUBLIC_FIREBASE_API_KEY</code>, <code>NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN</code>,{" "}
              <code>NEXT_PUBLIC_FIREBASE_PROJECT_ID</code>, and <code>NEXT_PUBLIC_FIREBASE_APP_ID</code> in{" "}
              <code>frontend/.env.local</code> (or your deployment environment) and restart/rebuild the Next.js app.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
