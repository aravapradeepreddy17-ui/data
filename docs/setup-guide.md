# Setup Guide

## 1. Firebase Configuration
1. Create a Firebase project at https://console.firebase.google.com.
2. Enable **Authentication** (Email/Password) and **Cloud Firestore**.
3. Download a Service Account JSON key for the backend and set `FIREBASE_CREDENTIALS_PATH` and `FIREBASE_PROJECT_ID` in `.env`.
4. Copy your Web App config into `frontend/.env.local` (`NEXT_PUBLIC_FIREBASE_*`).

## 2. Gemini API Configuration
1. Generate an API key at https://aistudio.google.com.
2. Set `GEMINI_API_KEY` in `.env`.

## 3. Qdrant Setup
- For local development without Docker, leave `QDRANT_URL` empty; the backend automatically uses embedded Qdrant at `backend/.qdrant_local`.
- For Qdrant Cloud or Docker (`docker compose up qdrant`), set `QDRANT_URL=http://localhost:6333` (and `QDRANT_API_KEY` if using Cloud).
