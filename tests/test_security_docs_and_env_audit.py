"""Security defaults, environment audit coverage and documentation contracts."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_env_example_contains_no_real_secrets():
    env = _read(".env.example")
    values = {}
    for line in env.splitlines():
        if line.strip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()

    assert values["SECRET_KEY"].startswith("aegis_super_secret_jwt_key_development")
    assert values["AEGIS_PII_MASK_SALT"].startswith("CHANGE_ME")
    assert values["DB_PASSWORD"] == "CHANGE_ME"
    assert values["NEXT_PUBLIC_DEMO_MODE"] == "false"
    assert len(values) == 18, "keep .env.example limited to the core variables"
    for key in ("KAGGLE_USERNAME", "KAGGLE_KEY", "KAGGLE_API_TOKEN", "NEO4J_PASSWORD", "CLICKHOUSE_PASSWORD"):
        assert key not in values, f"{key} belongs in optional deployment overrides"
    assert not re.search(r"(sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})", env)


def test_production_guard_rejects_unsafe_defaults():
    config = _read("apps/api/app/core/config.py")
    assert "def validate_runtime_settings" in config
    for required in (
        "DEFAULT_SECRET_KEY",
        "SECRET_KEY must be a unique value of at least 32 characters",
        "DEBUG must be false in production",
        "ALLOWED_ORIGINS must list the trusted UI origins",
    ):
        assert required in config

    # The runtime guard must be invoked during app startup, not only defined.
    main = _read("apps/api/app/main.py")
    assert "validate_runtime_settings" in main


def test_operations_env_audit_covers_every_sample_variable():
    env_vars = {
        match.group(1)
        for line in _read(".env.example").splitlines()
        if (match := re.match(r"^([A-Z][A-Z0-9_]+)=", line.strip()))
    }
    ops = _read("docs/operations.md")
    audit_section = ops.split("## Environment audit and consolidation plan", 1)[1]
    audited = set(re.findall(r"^\|\s*`([A-Z][A-Z0-9_]+)`\s*\|", audit_section, re.MULTILINE))

    assert env_vars <= audited, f"un-audited sample variables: {sorted(env_vars - audited)}"
    assert len(audited) == 141, "the audit should retain every originally documented variable"
    assert len(env_vars) == 18
    assert "| Variable | Referenced in | Production | Development | Consolidation |" in audit_section
    assert "### Trimmed `.env.example`" in audit_section
    assert "no runtime values were changed" in audit_section
    # Unused DB_HOST/DB_PORT should remain out of the trimmed sample.
    assert "| `DB_HOST` |" in audit_section and "Drop from sample" in audit_section
    assert "| `DB_PORT` |" in audit_section
    assert "DB_HOST" not in env_vars and "DB_PORT" not in env_vars


def test_documentation_is_consolidated_and_has_no_event_language():
    root_docs = {p.name for p in ROOT.glob("*.md")}
    assert root_docs == {"README.md", "CHANGELOG.md", "license.md"}
    docs = {p.name for p in (ROOT / "docs").iterdir() if p.is_file()}
    assert docs == {"architecture.md", "api.md", "operations.md"}

    forbidden = re.compile(
        r"\b(hackathon|competition|phase one|phase two|phase 1|phase 2|mlh|devfolio|judge)\b",
        re.IGNORECASE,
    )
    for path in [ROOT / "README.md", ROOT / "CHANGELOG.md", ROOT / "license.md", *(ROOT / "docs").glob("*.md")]:
        assert not forbidden.search(path.read_text(encoding="utf-8")), f"event wording in {path.name}"


def test_readme_has_standard_sections_and_valid_local_links():
    readme = _read("README.md")
    for heading in (
        "# AEGIS",
        "## Overview",
        "## Key Features",
        "## Repository Structure",
        "## High-Level Workflow",
        "## Setup",
        "## Testing",
        "## License",
    ):
        assert heading in readme, f"README missing section: {heading}"

    # Both operating systems must have copy-pasteable setup instructions.
    assert "Windows (PowerShell)" in readme
    assert "macOS / Linux" in readme
    assert "uv venv env --python 3.12" in readme
    assert "env\\Scripts\\python.exe" in readme
    assert "env/bin/python" in readme
    assert "npm ci" in readme or "npm install" in readme
    assert "scripts/migrate_database.py" in readme

    # Level-0 workflow diagram must exist and show the core data path.
    assert "```mermaid" in readme
    diagram = readme.split("```mermaid", 1)[1].split("```", 1)[0]
    for node in ("Web Console", "API Gateway", "ML Inference", "Database"):
        assert node in diagram
    assert "flowchart" in diagram

    # Relative markdown links must not be broken.
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", readme):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        local = target.split("#", 1)[0]
        assert (ROOT / local).exists(), f"broken README link: {target}"


def test_readme_directory_structure_matches_repository():
    readme = _read("README.md")
    tree = readme.split("## Repository Structure", 1)[1].split("```", 2)[1]
    for directory in (
        "apps/web",
        "apps/api",
        "src",
        "ml",
        "configs",
        "docs",
        "scripts",
        "tests",
        "docker",
        ".github/workflows",
    ):
        assert (ROOT / directory).is_dir(), f"documented directory missing: {directory}"
        # Nested trees show "apps/" then "web/", so verify each path component.
        for part in directory.split("/"):
            assert f"{part}/" in tree, f"directory {directory} not described in README tree"
