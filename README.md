# VigilGuard Enterprise

Real-Time Cognitive Fraud Defense & Event-Driven Telemetry Engine built with Python 3.11+, FastAPI, Redpanda, Redis, PostgreSQL 15, XGBoost, SHAP, Docker Compose, and a React + Vite + Tailwind Light-Deck Analyst UI.

## Quick Start
1. Start services: docker compose up -d --build
2. Start UI: cd ui && npm install && npm run dev
3. Run smoke test: python benchmarks/smoke_test_e2e.py
