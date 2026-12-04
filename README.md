# VigilGuard Enterprise

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async%20Gateway-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Redpanda](https://img.shields.io/badge/Redpanda-Event%20Streaming-E33B2B)](https://redpanda.com/)
[![Redis](https://img.shields.io/badge/Redis-Sliding%20Window%20ZSET-DC382D?logo=redis&logoColor=white)](https://redis.io/)
[![PostgreSQL 15](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![XGBoost + SHAP](https://img.shields.io/badge/ML-XGBoost%20%2B%20SHAP-FF6600)](https://xgboost.readthedocs.io/)
[![React + Vite](https://img.shields.io/badge/Analyst%20UI-React%20%2B%20Vite-61DAFB?logo=react&logoColor=black)](https://vite.dev/)

**Real-Time Cognitive Fraud Defense & Event-Driven Telemetry Engine** built with **Python 3.11+**, **FastAPI**, **Redpanda**, **Redis**, **PostgreSQL 15**, **XGBoost**, **SHAP**, **Docker Compose**, and a **React + Vite + Tailwind** Light-Deck Analyst UI.

![VigilGuard Enterprise Risk Operations Deck](docs/screenshots/01-dashboard-overview.png)

---

## What Is VigilGuard Enterprise & What Does It Do?

**VigilGuard Enterprise** is an event-driven fraud detection and risk operations platform that evaluates incoming transactions in real time, isolates malformed or anomalous payloads into a quarantine stream, computes cost-sensitive fraud risk scores with local `SHAP` feature attributions, tracks model/feature drift (`PSI` and `KS`), and gives fraud analysts a live operations console with auditable decision overrides and a feedback loop for model retraining.

At a high level, the platform handles five core workflows:
* **Authenticated & Rate-Limited Ingestion:** Enforces OAuth2/JWT bearer authentication, Redis sorted-set (`ZSET`) sliding-window rate limits (`HTTP 429` on bursts), and strict Pydantic v2 schema validation at the FastAPI gateway (`:8001`).
* **Dead-Letter Quarantine Routing:** Routes invalid or quarantined events to `transactions.quarantine` and records security/audit entries in `audit_logs` instead of crashing the stream or corrupting clean ledgers.
* **Stateful Event Streaming & Velocity Tracking:** Publishes valid events to `transactions.raw`, consumes them asynchronously via `aiokafka` with explicit manual offset commits (`enable_auto_commit=False`), and tracks atomic 5-minute entity velocity counters in Redis.
* **Hybrid Rule + Cost-Sensitive ML + SHAP Scoring:** Combines deterministic rules with an XGBoost classifier tuned around an asymmetric cost matrix (**$5,000 False Negative** vs. **$150 False Positive**) and local `SHAP` risk explanations.
* **Drift Monitoring & Analyst Override Loop:** Tracks distribution shift using quantile **PSI (`> 0.25`)** and two-sample **KS (`p < 0.01`)** checks alongside shadow model checks, while letting analysts inspect events and submit overrides (`APPROVE`, `REVIEW`, `BLOCK`) persisted to PostgreSQL and `ml/data/analyst_overrides.jsonl`.

---

## What Problem Does It Solve — And Why Is It Better Than Typical Approaches?

### The Problem
Payment and transaction systems face three constant tensions:
1. **Speed vs. Depth:** Blocking requests on slow database writes or heavy synchronous tasks increases checkout/API latency during traffic spikes.
2. **Missed Fraud vs. Customer Friction:** Treating false positives and false negatives as equal mistakes either lets high-dollar fraud slip through or blocks legitimate customers unnecessarily.
3. **Black-Box Decisions & Silent Model Decay:** Static or unmonitored fraud models drift as attack patterns change, while analysts lack clear feature explanations and structured override feedback when reviewing edge cases.

### How VigilGuard Enterprise Improves on Basic / Monolithic Setups

| Dimension | Typical Basic / Demo Fraud Project | VigilGuard Enterprise |
| :--- | :--- | :--- |
| **Ingress & Security** | Open endpoints or basic checks; bursts can overwhelm downstream workers | OAuth2/JWT auth, Redis `ZSET` rate limiting (`HTTP 429`), and strict Pydantic v2 validation |
| **Bad Payloads** | Raises unhandled errors or drops/mixes bad data into the main pipeline | Dedicated `transactions.quarantine` stream + `audit_logs` trail for full traceability |
| **Streaming & State** | Synchronous request-response or auto-commit consumers prone to duplicate/lost work | Decoupled Redpanda + `aiokafka` manual offset commits + Redis 5-minute velocity windows |
| **Scoring & Explainability** | Generic accuracy/F1 model with no cost weighting or per-event explanation | Asymmetric cost weighting (**$5,000 FN** vs. **$150 FP**) + local `SHAP` risk attribution |
| **Observability & Feedback** | No drift checks or manual one-off CSV edits | Quantile **PSI (`> 0.25`)** & **KS (`p < 0.01`)** drift checks + UI overrides logged to DB & `analyst_overrides.jsonl` |
| **Production Readiness** | Manual scripts only; hard to verify end-to-end | Full Docker Compose stack plus dedicated smoke, latency, load, stress, JWT, and adversarial suites |

---

## Primary Use Cases

```mermaid
flowchart TB
    subgraph Actors
        PA["Payment Client / Service"]
        FA["Fraud / Risk Analyst"]
        EO["ML / DevOps Engineer"]
    end

    PA --> UC1["Authenticate via OAuth2 JWT"]
    PA --> UC2["Stream Transaction Telemetry"]
    PA --> UC3["Receive Decision, Score & SHAP"]

    FA --> UC4["Triage Live Ledger & Filter Verdicts"]
    FA --> UC5["Inspect Local SHAP Feature Drivers"]
    FA --> UC6["Submit Override (APPROVE / REVIEW / BLOCK)"]
    FA --> UC7["Audit Quarantine & Override Trail"]

    EO --> UC8["Track PSI (>0.25) & KS Drift"]
    EO --> UC9["Tune Cost Matrix ($5,000 FN vs $150 FP)"]
    EO --> UC10["Run Smoke, Latency, Load & Adversarial Suites"]

    UC2 -.->|"Invalid Payload"| UC11["Route to transactions.quarantine"]
    UC6 -.->|"Feedback Loop"| UC12["Persist to PostgreSQL & JSONL"]

## How to Use It (Simple Step-by-Step)

* **1. Download the project and create your `.env` file**
  * Download or clone `vigilguard-enterprise` and open the project folder.
  * Copy `.env.example` to a new file named `.env` and fill in your local settings (like database details and secret keys).

* **2. Start all backend services with Docker**
  * Run `docker compose up -d --build` to start the API gateway, Redpanda event stream, Redis, PostgreSQL 15, and the consumer worker.
  * Run `docker compose ps` to check that all containers are running cleanly.

* **3. Run the tests to verify everything works**
  * Run `python benchmarks/smoke_test_e2e.py` to test the full pipeline end-to-end.
  * You can also run `python benchmarks/verify_jwt_auth.py`, `python benchmarks/verify_adversarial.py`, `python benchmarks/latency_test.py`, and `python benchmarks/scoring_load_test.py` to check security, speed, and load handling.

* **4. Open and use the Analyst Dashboard UI**
  * Open the `ui` folder, run `npm install`, and run `npm run dev`.
  * Go to `http://localhost:5173` in your browser.
  * Filter transactions (`ALL`, `BLOCK`, `REVIEW`, `APPROVE`), send test transactions/probes, check `SHAP` risk reasons, and override decisions (`APPROVE`, `REVIEW`, `BLOCK`) when needed.
  * Any override you make is saved in PostgreSQL (`audit_logs`) and added to `ml/data/analyst_overrides.jsonl`.

* **5. Stop the services when you finish**
  * Run `docker compose down` to shut down the Docker containers cleanly.
