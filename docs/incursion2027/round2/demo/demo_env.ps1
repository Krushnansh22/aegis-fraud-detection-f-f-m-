# AEGIS Round 2 - Local demo profile environment (dot-source this file)
# Fresh isolated SQLite database + streaming/ML flags. No Docker, no Redis, no external services.
# All data in this profile is synthetic (simulator + demo fixture).

$script:RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
$script:DemoRuntime = Join-Path $script:RepoRoot ".runtime\round2_demo"
$script:DemoDbPath = Join-Path $script:DemoRuntime "aegis_demo.db"

$env:DATABASE_URL          = "sqlite+aiosqlite:///" + ($script:DemoDbPath -replace '\\', '/')
$env:ENVIRONMENT           = "development"
$env:DEBUG                 = "false"
$env:LLM_PROVIDER          = "none"

# Event plane (transactional outbox)
$env:EVENT_OUTBOX_ENABLED           = "true"
$env:EVENT_OUTBOX_CONSUMER_ENABLED  = "true"
$env:EVENT_OUTBOX_WORKER_ENABLED    = "true"
$env:EVENT_OUTBOX_POLL_INTERVAL_SECONDS = "1"

# Deep-pipeline account analysis cap (default 10). The 35-account demo fixture is
# small and synthetic, so every account gets a full multi-layer investigation.
$env:INGESTION_ANALYSIS_MAX_ACCOUNTS = "100"

# Continuous ingestion / monitoring (already true in repo .env, restated for clarity)
$env:SIMULATOR_ENABLED         = "true"
$env:UNIFIED_INGESTION_ENABLED = "true"
$env:LIVE_MONITORING_ENABLED   = "true"
$env:MULE_MONITORING_ENABLED   = "true"

# Continuous ML fast path: real ML inference service scoring + analyst-review alerts
$env:CONTINUOUS_ML_ENABLED         = "true"
$env:CONTINUOUS_ML_DATASET         = "paysim"
$env:CONTINUOUS_ML_ALERT_ENABLED   = "true"
$env:CONTINUOUS_ML_ALERT_THRESHOLD = "60"
$env:CONTINUOUS_ML_DEEP_ENABLED    = "false"

# Local-only audit anchor directory (isolated from the repo root anchors)
$env:AUDIT_ANCHOR_BACKEND = "local_file"
$env:AUDIT_ANCHOR_PATH    = (Join-Path $script:DemoRuntime "audit_anchors")
$env:AEGIS_PII_MASK_SALT  = "aegis-round2-demo-local-salt"

# Optional infrastructure stays OFF in this profile (not available on the demo host)
$env:REDIS_FEATURES_ENABLED = "false"
$env:NEO4J_PROJECTION_ENABLED = "false"
$env:NEO4J_GRAPH_READS_ENABLED = "false"
$env:CLICKHOUSE_ENABLED = "false"
$env:CLICKHOUSE_READS_ENABLED = "false"
$env:KAFKA_ENABLED = "false"
$env:KAFKA_CONSUMER_ENABLED = "false"
$env:TIMESCALE_ENABLED = "false"
$env:TIMESCALE_READS_ENABLED = "false"
$env:XRPL_CONTINUOUS_EVENTS_ENABLED = "false"
