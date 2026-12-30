"""Deployment, container and CI/CD contract tests.

These tests are intentionally static: they catch configuration drift and
deployment regressions without requiring Docker or network access.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _yaml(path: str) -> dict:
    return yaml.safe_load(_read(path))


def test_single_python_requirements_file_is_authoritative():
    requirements = _read("requirements.txt")
    for removed in (
        "requirements-ml.txt",
        "requirements-optional.txt",
        "backend/requirements.txt",
    ):
        assert not (ROOT / removed).exists(), f"{removed} should not be recreated"

    # The single requirements file must list direct dependencies only; the
    # transitive graph is resolved by pip.
    for package in (
        "fastapi==",
        "uvicorn==",
        "sqlalchemy==",
        "asyncpg==",
        "aiosqlite==",
        "alembic==",
        "celery[redis]==",
        "redis==",
        "pandas==",
        "numpy==",
        "scikit-learn==",
        "lightgbm==",
        "xgboost==",
        "torch==",
        "xrpl-py==",
        "aiokafka==",
        "python-multipart==",
        "pytest==",
    ):
        assert package in requirements, f"missing direct pin: {package}"

    pinned = [
        line
        for line in requirements.splitlines()
        if line.strip() and not line.lstrip().startswith(("--", "#"))
    ]
    assert len(pinned) <= 50, f"requirements.txt has grown back to {len(pinned)} pins"
    assert "mlflow-skinny==" in requirements
    assert "mlflow==" not in requirements

    # CPU-only PyTorch must not pull CUDA wheels into Linux containers.
    assert "torch==2.14.1+cpu" in requirements
    assert "download.pytorch.org/whl/cpu" in requirements
    assert "+cu" not in requirements


def test_dockerfiles_share_lockfile_and_run_unprivileged():
    dockerfiles = [
        "Dockerfile.inference",
        "docker/api/Dockerfile",
        "docker/api/Dockerfile.kafka",
        "docker/web/Dockerfile",
    ]
    for path in dockerfiles:
        text = _read(path)
        assert "USER " in text, f"{path} must switch to a non-root user"
        assert not re.search(r"^\s*USER\s+root\b", text, re.MULTILINE), path
        assert "HEALTHCHECK" in text, f"{path} should define a health check"
        assert "requirements-ml.txt" not in text
        assert "requirements-optional.txt" not in text
        assert "backend/requirements.txt" not in text

    for path in dockerfiles[:3]:
        text = _read(path)
        assert "COPY requirements.txt" in text
        assert "pip install --no-cache-dir -r requirements.txt" in text
        assert "python:3.12-slim" in text

    web = _read("docker/web/Dockerfile")
    assert web.count("FROM node:22-alpine") == 3
    assert "COPY frontend" in web
    assert "npm ci --ignore-scripts" in web


def test_compose_profiles_and_loopback_ports_are_safe():
    compose = _yaml("docker-compose.yml")
    services = compose["services"]

    for name in ("redis", "ml-service", "migrate", "api", "worker", "beat", "web"):
        assert name in services, f"missing core service: {name}"
    assert "postgres" in services, "optional local PostgreSQL service should remain available"
    assert services["postgres"].get("profiles"), "postgres must be profile-gated"
    assert "local-db" in services["postgres"]["profiles"]

    web_build = services["web"]["build"]
    assert web_build["context"] == "."
    assert web_build["dockerfile"] == "docker/web/Dockerfile"

    # Development services must not expose database/broker/API ports publicly.
    for name in ("postgres", "redis", "ml-service", "api", "web"):
        ports = services[name].get("ports", [])
        assert ports, f"{name} should publish a local port"
        assert all(str(p).startswith("127.0.0.1:") for p in ports), name

    # Optional backends stay behind explicit profiles.
    for name in ("neo4j", "clickhouse", "redpanda", "prometheus", "ollama"):
        assert services[name].get("profiles"), f"{name} must be profile-gated"

    # Backend services load their own env file; Compose never interpolates
    # backend secrets from a shared root .env.
    for name in ("migrate", "api", "worker", "beat", "kafka-consumer"):
        assert services[name].get("env_file") == ["backend/.env"], name
        env = services[name].get("environment") or {}
        for key in ("DATABASE_URL", "SECRET_KEY", "AEGIS_PII_MASK_SALT", "ENVIRONMENT", "DEBUG"):
            assert key not in env, f"{name} must read {key} from backend/.env"
        assert "postgres:5432" not in str(env), name
        depends_on = services[name].get("depends_on") or {}
        assert "postgres" not in depends_on, f"{name} must not depend on optional postgres"

    compose_text = _read("docker-compose.yml")
    assert "DATABASE_URL:?" not in compose_text
    assert "SECRET_KEY:?" not in compose_text
    assert "AEGIS_PII_MASK_SALT:?" not in compose_text

    # Runtime model artifacts are mounted read-only where the gateway, worker
    # and inference service consume them.
    for name in ("api", "worker", "ml-service"):
        volumes = services[name].get("volumes", [])
        assert any("ml/models:/app/ml/models:ro" in str(v) for v in volumes), name
    for name in ("api", "worker", "ml-service"):
        volumes = services[name].get("volumes", [])
        assert any("models:/app/models:ro" in str(v) for v in volumes), name

    assert not (ROOT / "docker-compose.timescale.yml").exists()
    assert "timescale" not in _read("docker-compose.yml").lower()


def test_ci_and_release_workflows_cover_required_checks():
    ci = _yaml(".github/workflows/ci.yml")
    jobs = ci["jobs"]
    assert {"backend", "frontend", "docker"} <= set(jobs)

    ci_text = _read(".github/workflows/ci.yml")
    assert "pip install -r requirements.txt" in ci_text
    assert "pytest" in ci_text
    assert "npm run build" in ci_text
    assert "docker/build-push-action" in ci_text
    assert "requirements-ml.txt" not in ci_text
    assert "requirements-optional.txt" not in ci_text

    # Every retained test file must run in CI.
    for suite in (
        "test_deployment_artifacts.py",
        "test_ml_consolidation.py",
        "test_routes.py",
        "test_security_docs_and_env_audit.py",
    ):
        assert (ROOT / "tests" / suite).is_file()
    assert str(jobs["backend"]).count("pytest -q --tb=short tests") == 1

    release = _yaml(".github/workflows/release.yml")
    assert release["permissions"]["packages"] == "write"
    images = {item["image"] for item in release["jobs"]["publish"]["strategy"]["matrix"]["include"]}
    assert images == {"api", "kafka-consumer", "inference", "web"}
    assert "ghcr.io" in _read(".github/workflows/release.yml")


def test_ignore_files_protect_secrets_data_and_build_artifacts():
    dockerignore = _read(".dockerignore")
    for entry in (
        ".env",
        "**/.env",
        "**/.env.local",
        "**/*.db",
        "*.py[cod]",
        "frontend/node_modules/",
        "frontend/.next/",
    ):
        assert entry in dockerignore
    assert "ml/models/**/*.pt" in dockerignore
    assert "ml/models/**/*.joblib" in dockerignore

    gitignore = _read(".gitignore")
    for entry in (".env", "*.env.local", "*.db", "/models/", "data/raw/", "kaggle.json"):
        assert entry in gitignore
    # No stale references to removed docs or packaging.
    assert "electron" not in gitignore.lower()
    assert "docs/incursion2027" not in gitignore
