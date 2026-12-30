"""Route contract tests for the gateway and ML inference services.

The tests are static so they run in CI without importing the full application
or requiring a database, Redis, or model artifacts. They verify that every
route module is mounted, that documented endpoints exist, and that the
onboarding-risk route surface stays wired to its service helpers.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1_DIR = ROOT / "backend" / "app" / "api" / "v1"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
ROUTE_METHODS = {method.upper() for method in HTTP_METHODS}
ROUTE_RE = re.compile(r"`(GET|POST|PUT|PATCH|DELETE) ([^`]+)`")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _parse(path: Path) -> ast.Module:
    return ast.parse(_read(path))


def _decorator_route(node: ast.AST, owner: str) -> list[tuple[str, str]]:
    routes: list[tuple[str, str]] = []
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return routes
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        func = decorator.func
        if not isinstance(func, ast.Attribute):
            continue
        if not isinstance(func.value, ast.Name) or func.value.id != owner:
            continue
        if func.attr not in HTTP_METHODS or not decorator.args:
            continue
        path_arg = decorator.args[0]
        if isinstance(path_arg, ast.Constant) and isinstance(path_arg.value, str):
            routes.append((func.attr.upper(), path_arg.value))
    return routes


def _module_routes(path: Path) -> list[tuple[str, str, str]]:
    tree = _parse(path)
    routes: list[tuple[str, str, str]] = []
    for node in tree.body:
        for method, route_path in _decorator_route(node, "router"):
            routes.append((method, route_path, node.name))
    return routes


def _router_prefixes() -> dict[str, str]:
    tree = _parse(V1_DIR / "__init__.py")
    prefixes: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr != "include_router":
            continue
        if not node.args or not isinstance(node.args[0], ast.Attribute):
            continue
        module = node.args[0].value
        if not isinstance(module, ast.Name):
            continue
        prefix = ""
        for keyword in node.keywords:
            if (
                keyword.arg == "prefix"
                and isinstance(keyword.value, ast.Constant)
                and isinstance(keyword.value.value, str)
            ):
                prefix = keyword.value.value
        prefixes[module.id] = prefix
    return prefixes


def _gateway_routes() -> list[tuple[str, str]]:
    prefixes = _router_prefixes()
    routes: list[tuple[str, str]] = []
    for module, prefix in prefixes.items():
        for method, route_path, _name in _module_routes(V1_DIR / f"{module}.py"):
            routes.append((method, f"/api/v1{prefix}{route_path}"))
    return routes


def _app_routes_from(path: Path, owner: str) -> set[tuple[str, str]]:
    tree = _parse(path)
    routes: set[tuple[str, str]] = set()
    for node in tree.body:
        for method, route_path in _decorator_route(node, owner):
            routes.add((method, route_path))
    return routes


def _documented_routes(section: str, *, prefix: str = "") -> set[tuple[str, str]]:
    documented: set[tuple[str, str]] = set()
    for method, raw_path in ROUTE_RE.findall(section):
        path = raw_path.split("?", 1)[0]
        documented.add((method, f"{prefix}{path}"))
    return documented


def _sections() -> tuple[str, str, str]:
    text = _read(ROOT / "docs" / "api.md")
    gateway = text.split("## Gateway (`/api/v1`)", 1)[1].split("\n## ", 1)[0]
    service = text.split("## Service endpoints", 1)[1].split("\n## ", 1)[0]
    inference = text.split("## Inference service", 1)[1]
    return gateway, service, inference


def test_every_route_module_is_mounted_once_and_compiles():
    modules = {path.stem for path in V1_DIR.glob("*.py") if path.name != "__init__.py"}
    prefixes = _router_prefixes()
    assert set(prefixes) == modules, "gateway route module is missing from api_router"

    for module in sorted(modules):
        path = V1_DIR / f"{module}.py"
        compile(_read(path), str(path), "exec")
        routes = _module_routes(path)
        assert routes, f"{module} must define at least one router endpoint"
        prefix = prefixes[module]
        assert not prefix or prefix.startswith("/"), module
        assert not prefix.endswith("/"), module

    init_tree = _parse(V1_DIR / "__init__.py")
    included: list[str] = []
    for node in ast.walk(init_tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "include_router"
            and node.args
            and isinstance(node.args[0], ast.Attribute)
            and isinstance(node.args[0].value, ast.Name)
        ):
            included.append(node.args[0].value.id)
    assert len(included) == len(set(included)), "a route module is included more than once"

    config = _read(ROOT / "backend" / "app" / "core" / "config.py")
    assert 'API_V1_PREFIX: str = "/api/v1"' in config
    main = _read(ROOT / "backend" / "app" / "main.py")
    assert "app.include_router(api_router, prefix=settings.API_V1_PREFIX)" in main


def test_gateway_route_paths_and_methods_are_unique_and_valid():
    routes = _gateway_routes()
    assert routes, "no gateway routes discovered"
    assert len(routes) == len(set(routes)), "duplicate gateway method/path pair"

    for method, path in routes:
        assert method in ROUTE_METHODS, method
        assert path.startswith("/api/v1/"), path
        assert "//" not in path, path
        assert not path.endswith("/") or path == "/", path
        assert "{" not in path or path.count("{") == path.count("}"), path


def test_gateway_documentation_matches_registered_routes():
    gateway_docs, _service_docs, _inference_docs = _sections()
    documented = _documented_routes(gateway_docs, prefix="/api/v1")
    actual = set(_gateway_routes())

    missing_in_docs = sorted(actual - documented)
    missing_in_code = sorted(documented - actual)
    assert not missing_in_docs, f"gateway routes missing from docs/api.md: {missing_in_docs}"
    assert not missing_in_code, f"docs/api.md lists unregistered gateway routes: {missing_in_code}"


def test_service_and_inference_documentation_matches_routes():
    _gateway_docs, service_docs, inference_docs = _sections()

    main_routes = _app_routes_from(ROOT / "backend" / "app" / "main.py", "app")
    assert {"/health", "/health/live", "/health/startup", "/health/ready", "/metrics"} <= {
        path for _method, path in main_routes
    }
    assert _documented_routes(service_docs) == main_routes

    inference_routes = _app_routes_from(ROOT / "src" / "api" / "app.py", "app")
    assert inference_routes == {
        ("GET", "/health"),
        ("POST", "/score"),
        ("POST", "/score-batch"),
        ("GET", "/replay-samples"),
        ("GET", "/schema"),
        ("GET", "/clusters"),
    }
    assert _documented_routes(inference_docs) == inference_routes


def test_onboarding_risk_and_recent_routes_are_wired():
    gateway = {(method, path): name for method, path, name in [
        (m, f"/api/v1{prefix}{p}", n)
        for module, prefix in _router_prefixes().items()
        for m, p, n in _module_routes(V1_DIR / f"{module}.py")
    ]}
    assert gateway[("GET", "/api/v1/accounts/{account_id}/risk-history")] == "get_account_risk_history"
    assert gateway[("GET", "/api/v1/analytics/overview")] == "get_overview"
    assert gateway[("POST", "/api/v1/ingestion/graph-import")] == "import_graph_json"
    assert gateway[("POST", "/api/v1/ingestion/graph-import/csv")] == "import_graph_csv"
    assert gateway[("POST", "/api/v1/ml/score")] == "score_live_event"
    assert gateway[("GET", "/api/v1/ml/models")] == "list_ml_models"
    assert gateway[("GET", "/api/v1/ml/clusters")] == "get_ml_clusters"
    assert gateway[("GET", "/api/v1/ml/schema")] == "get_batch_schema"
    assert gateway[("POST", "/api/v1/ml/score-batch")] == "score_batch_upload"
    assert gateway[("GET", "/api/v1/ml/continuous/status")] == "get_continuous_ml_status"

    accounts_tree = _parse(V1_DIR / "accounts_transactions.py")
    list_accounts = next(
        node
        for node in accounts_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "list_accounts"
    )
    account_params = {arg.arg for arg in list_accounts.args.args + list_accounts.args.kwonlyargs}
    assert {"new_account_only", "kyc_status"} <= account_params

    accounts_source = _read(V1_DIR / "accounts_transactions.py")
    analytics_source = _read(V1_DIR / "analytics_graph.py")
    for symbol in ("load_account_risk_map", "new_account_condition"):
        assert symbol in accounts_source
    for symbol in ("load_account_risk_map", "onboarding_condition", "summarize_onboarding_overview"):
        assert symbol in analytics_source

    onboarding_service = _read(ROOT / "backend" / "app" / "services" / "onboarding_risk.py")
    for symbol in (
        "KYC_REVIEW_STATES",
        "def load_account_risk_map",
        "def onboarding_condition",
        "def new_account_condition",
        "def summarize_onboarding_overview",
    ):
        assert symbol in onboarding_service

    gateway_docs, _service_docs, _inference_docs = _sections()
    for marker in (
        "new_account_only",
        "kyc_status",
        "onboarding_risk_score",
        "risk_drivers",
        "onboarding_reason_counts",
        "precision",
        "recall",
    ):
        assert marker in gateway_docs, f"docs/api.md missing route detail: {marker}"
