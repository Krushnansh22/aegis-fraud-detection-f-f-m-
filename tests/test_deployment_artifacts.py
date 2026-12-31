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

    # Model registry artifacts and reports are baked into the images so no
    # host bind mounts are required at deploy time.
    inference = _read("Dockerfile.inference")
    assert "COPY ml/models" in inference
    api = _read("docker/api/Dockerfile")
    assert "COPY reports" in api
    assert "COPY ml" in api
    assert "entrypoint.sh" in api


def test_compose_profiles_and_loopback_ports_are_safe():
    compose = _yaml("docker-compose.yml")
    services = compose["services"]

    # Core production stack started by a single `docker compose up -d`.
    for name in ("caddy", "postgres", "redis", "ml-service", "api", "worker", "beat", "web"):
        assert name in services, f"missing core service: {name}"
        assert not services[name].get("profiles"), f"{name} must not be profile-gated"
    assert "migrate" not in services, "migrations now run in the api entrypoint"

    web_build = services["web"]["build"]
    assert web_build["context"] == "."
    assert web_build["dockerfile"] == "docker/web/Dockerfile"

    # Only Caddy publishes ports; everything else stays on the private network.
    for name, service in services.items():
        ports = service.get("ports", [])
        if name == "caddy":
            assert any(str(p).startswith("80:") for p in ports)
            assert any(str(p).startswith("443:") for p in ports)
        elif service.get("profiles"):
            assert all(str(p).startswith("127.0.0.1:") for p in ports), name
        else:
            assert not ports, f"{name} must not publish host ports"

    # Optional backends stay behind explicit profiles.
    for name in ("kafka-consumer", "neo4j", "clickhouse", "redpanda", "prometheus", "ollama"):
        assert services[name].get("profiles"), f"{name} must be profile-gated"

    # A single root .env feeds every backend service; internal wiring is
    # injected by Compose, and secrets are required (fail fast if missing).
    compose_text = _read("docker-compose.yml")
    anchor = compose_text.split("x-backend-env: &backend-env", 1)[1].split("\nservices:", 1)[0]
    for key in ("DATABASE_URL", "ML_SERVICE_URL", "REDIS_HOST", "SECRET_KEY", "AEGIS_PII_MASK_SALT"):
        assert key in anchor, key
    for name in ("api", "worker", "beat", "kafka-consumer"):
        assert "env_file" not in services[name], name
        env = services[name].get("environment") or {}
        assert "DATABASE_URL" in env and "ML_SERVICE_URL" in env, name
        if name != "kafka-consumer":
            assert env.get("AEGIS_AUTO_MIGRATE") == ("true" if name == "api" else "false")
    for receiver in ("postgres", "redis"):
        assert "condition" in str(services["api"]["depends_on"][receiver])
    assert services["worker"]["depends_on"]["api"]["condition"] == "service_healthy"
    assert services["caddy"]["depends_on"]["web"]["condition"] == "service_healthy"

    for required in ("SECRET_KEY:?", "AEGIS_PII_MASK_SALT:?", "DATABASE_URL:?", "DB_PASSWORD:?", "DOMAIN:?"):
        assert required in _read("docker-compose.yml"), required

    # No host bind mounts for model artifacts or reports.
    for name in ("api", "worker", "ml-service", "web"):
        for volume in services[name].get("volumes", []):
            assert "ml/models" not in str(volume), name
            assert "/models" not in str(volume), name
            assert "reports" not in str(volume), name

    # Deploy directory ships everything the single-command deploy needs.
    for path in (
        "deploy/Caddyfile",
        "deploy/.env.example",
        "deploy/bootstrap.sh",
        "deploy/README.md",
    ):
        assert (ROOT / path).is_file(), path
    caddy = _read("deploy/Caddyfile")
    assert "reverse_proxy api:8000" in caddy
    assert "reverse_proxy web:3000" in caddy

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

    # Auto-deploy workflow builds/pushes images and restarts the droplet stack.
    deploy = _yaml(".github/workflows/deploy.yml")
    assert deploy["permissions"]["packages"] == "write"
    deploy_on = deploy.get("on") or deploy.get(True)
    assert set(deploy_on["push"]["branches"]) == {"main"}
    deploy_images = {item["image"] for item in deploy["jobs"]["build"]["strategy"]["matrix"]["include"]}
    assert deploy_images == {"api", "inference", "web"}
    assert deploy["jobs"]["deploy"]["needs"] == "build"
    assert "deploy" in deploy["jobs"]
    deploy_text = _read(".github/workflows/deploy.yml")
    assert "ghcr.io" in deploy_text
    assert "docker compose pull" in deploy_text
    assert "docker compose up -d" in deploy_text
    assert "appleboy/ssh-action" in deploy_text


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
    # Registry models and reports must reach the image build context.
    assert "ml/models/**/*.pt" not in dockerignore
    assert "ml/models/**/*.joblib" not in dockerignore
    assert "!ml/models/*.joblib" in dockerignore
    assert "!reports/" in dockerignore

    gitignore = _read(".gitignore")
    for entry in (".env", "*.env.local", "*.db", "/models/", "data/raw/", "kaggle.json"):
        assert entry in gitignore
    # No stale references to removed docs or packaging.
    assert "electron" not in gitignore.lower()
    assert "docs/incursion2027" not in gitignore
