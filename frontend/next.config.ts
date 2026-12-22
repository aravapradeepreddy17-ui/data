import type { NextConfig } from "next";

const REQUIRED_PUBLIC_ENV_KEYS = [
  "NEXT_PUBLIC_API_URL",
  "NEXT_PUBLIC_FIREBASE_API_KEY",
  "NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN",
  "NEXT_PUBLIC_FIREBASE_PROJECT_ID",
  "NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET",
  "NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID",
  "NEXT_PUBLIC_FIREBASE_APP_ID",
] as const;

if (process.env.NODE_ENV === "production") {
  const status = Object.fromEntries(
    REQUIRED_PUBLIC_ENV_KEYS.map((key) => [key, Boolean(process.env[key]?.trim())])
  );
  console.info("[DataLens Build] Public env presence:", JSON.stringify(status));
}

const nextConfig: NextConfig = {
  reactStrictMode: true,
};

export default nextConfig;
