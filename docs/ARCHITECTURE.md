# VigilGuard Enterprise — System Architecture & Engineering Guide

## 1. End-to-End System Topology

```mermaid
flowchart LR
    subgraph ClientLayer["Client & Analyst Layer"]
        TX["Transaction Producer / Probe"]
        UI["Analyst Light-Deck UI (:5173)"]
    end

    subgraph EdgeLayer["Gateway & Security (:8001)"]
        AUTH["OAuth2 / JWT Auth"]
        RL["Redis ZSET Rate Limiter"]
        VAL["Pydantic v2 Schema Guard"]
        ENG["Rule Engine + XGBoost + SHAP"]
    end

    subgraph BusLayer["Event Streaming (Redpanda)"]
        RAW["transactions.raw"]
        QRN["transactions.quarantine"]
        CONS["aiokafka Consumer Worker"]
    end

    subgraph StateLayer["State, ML & Audit"]
        RDS["Redis (5m Velocity + Cache)"]
        PG[("PostgreSQL 15")]
        DRIFT["PSI / KS Drift & Shadow Check"]
        FB["ml/data/analyst_overrides.jsonl"]
    end

    TX -->|"JWT + Payload"| AUTH --> RL --> VAL --> ENG
    ENG -->|"Valid Event"| RAW --> CONS
    VAL -->|"Invalid / Quarantined"| QRN
    CONS -->|"5m Velocity Counters"| RDS
    CONS -->|"Persisted Txns & Logs"| PG
    UI <-->|"Auth, Ledger, SHAP, Override"| AUTH
    ENG -->|"Override Audit & Feedback"| PG
    ENG -->|"Append Labeled Sample"| FB
    DRIFT -->|"Registry & Drift Metrics"| PG
