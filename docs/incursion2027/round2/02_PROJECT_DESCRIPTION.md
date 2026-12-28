# 02 — Project Description (Round 2)

Use these blocks verbatim in submission forms (character/word limits differ per field). All descriptions are honest about the scope: **verified locally on synthetic and public data; no live deployment, no real-bank data, no production claim.**

---

## One-liner (used on the title card and README)

> **AEGIS v3 turns a transaction stream into explainable fraud alerts — real ML scoring, mule-network graph exploration, case investigation and a hash-chained audit trail, verified locally.**

## 50-word version

AEGIS v3 is an explainable anti-mule fraud intelligence prototype. Synthetic transactions flow through a transactional outbox into a real ML scoring service; flagged events become analyst-review alerts, mule hubs are explored as a graph, cases are investigated, and every step lands in a hash-chained audit trail. Verified locally only.

## 100-word version

AEGIS v3 is an explainable anti-mule fraud intelligence prototype for analysts who need to follow money across accounts, not just score single transactions. A bounded simulator batch is ingested through the stock unified-ingestion path and written to a transactional outbox. A real consumer records monitoring evidence and calls a standalone ML inference service; flagged events above the alert threshold become analyst-review alerts. Analysts create a case, explore the mule hub in the graph, run a local investigation, record a human decision and re-verify the hash-chained audit log. Everything shown is synthetic data on a local SQLite profile, not a production system.

## 250-word version

**Problem.** A single transfer looks ordinary; the network behind it does not. Mule networks split, forward and cash out stolen money through account chains that rules rarely connect. Investigators need a traceable path from transaction to evidence-backed decision.

**What AEGIS v3 does.** AEGIS is a working prototype of that workflow. A deterministic simulator emits synthetic transactions in bounded batches. The stock unified-ingestion service stores them and writes a `transaction.ingested` outbox row in the same transaction. A local outbox runner (stand-in for Celery; Redis is absent) invokes the real consumer, which records monitoring evidence and calls the standalone ML service over HTTP. Flagged events above the alert threshold become analyst-review alerts. The analyst can score one event live with SHAP reasons, explore the mule hub on the graph page, create a case from an alert, run a local investigation, record a human decision, and re-verify the audit hash chain.

**What was verified (Round 2 recording).** A seeded prior-day stream of 12 legitimate payments produced 12 decisions and 0 flags. Two ticks added 24 events: the first 12 scored clean, the second produced 6 flags and 6 alerts. A live PaySim score returned 100% Critical with `full_drain_flag` as top driver. A hub graph of 14 accounts and 16 links was explored; alert → case → investigation → decision → audit verification ran in the console.

**Limits.** Synthetic data only; PaySim scores are inflated by a simulator artifact; SQLite laptop profile; Redis, Neo4j, Kafka, ClickHouse and TimescaleDB were not running; the model registry reports DEGRADED. No live deployment or bank integration exists.

## 500-word version

**(working prototype).**

**The problem.** Financial-crime investigators do not struggle to see a single suspicious payment; they struggle to see the network around it. Money moves from a victim into a mule account, splits across several accounts, merges again and cashes out within hours. A useful system has to connect the stream, the model score, the network evidence and the analyst's decision in one traceable workflow.

**What we built.** AEGIS v3 is a working prototype of that workflow: a Next.js analyst console, a FastAPI gateway and a standalone ML inference service, running locally against one isolated SQLite database. A deterministic synthetic fixture seeds 35 accounts and 77 baseline transactions; a prior-day stream of 12 legitimate payments is processed before recording so monitoring evidence and an account risk timeline are real, not mocked.

**How a live event flows.** When the analyst clicks "Tick now", the simulator emits a bounded synthetic batch. The stock unified-ingestion service persists them and writes a `transaction.ingested` outbox row in the same database transaction. A local outbox runner — a documented stand-in for Celery/Redis — calls the application's real consumer. The consumer records monitoring evidence and calls the ML service over HTTP with the PaySim dataset. Scores and decisions are stored in `ml_scored_events` and `continuous_ml_decisions`; flagged events above the alert threshold become `CONTINUOUS_ML_TRANSACTION_RISK` alerts and an audit event.

**What the recording shows.** The prior-day stream is scored 12 times with zero flags. In the day-of wave, the first tick adds 12 legitimate payments (24 cumulative decisions, still zero flags); the second tick adds 12 events — four full-drain transfers, a hub sweep, a cash-out, four partial structuring transfers and three small transfers — producing 6 flags and 6 alerts. A single PaySim event is scored live and returns 100% Critical with `full_drain_flag` as its top driver. On the graph page the hub `SYN-ACC-MULE-HUB-01` is explored to 14 accounts and 16 links. From the Live ML Scored Alerts panel the analyst creates a case, runs a local investigation (it abstains for human review), confirms the mule, and re-verifies the hash-chained audit log. System Health and the Models page are shown as they are, including DEGRADED registry entries and disabled optional services.

**What is verified and what is not.** Earlier v3 evidence verifies 25 TPS sustained ingestion, 0 rows lost in backup/restore and failure drills, 13/13 tabular models re-scored with serving parity ≤ 4.9e-7 and 0 hard leakage, ULB ROC-AUC 0.979 with about 11 false alerts per 1,000 legitimate accounts, and 69/69 frontend unit tests. Not claimed: production or banking-grade readiness, real customer data, live deployment, or sustained 50–250 TPS. PaySim's near-perfect scores are inflated by the `full_drain_flag` artifact; BAF PR-AUC ≈ 0.20, IEEE-CIS ≈ 0.52, IBM AML ≈ 0.38. Redis, Neo4j, Kafka, ClickHouse, TimescaleDB and XRPL were not running in this profile. AEGIS is an analyst-review aid: it never freezes accounts or blocks payments autonomously.

---

*Word counts measured by script (`evidence/recording_logs/description_word_counts.txt`): one-liner 25; “50-word” block 49; “100-word” block 101; “250-word” block 257; “500-word” block 481. If a form enforces a hard limit, trim the final sentences of the longer blocks first.*
