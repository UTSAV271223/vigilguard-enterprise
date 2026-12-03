# VigilGuard Enterprise — System Architecture

## Flow
FastAPI Gateway (:8001) -> Redis (Rate Limit & 5m Velocity) -> Redpanda (transactions.raw / quarantine) -> Async Consumer -> PostgreSQL 15 (users, transactions, audit_logs, model_registry) -> Analyst UI (:5173) & Override Feedback Loop (ml/data/analyst_overrides.jsonl).
