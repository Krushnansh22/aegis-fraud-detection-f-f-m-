import os

base = r"C:\Users\ADMIN\Documents\EDI PROJECT\aegis"
dirs = [
    r"backend\app\api\v1",
    r"backend\app\core",
    r"backend\app\db",
    r"backend\app\models",
    r"backend\app\schemas",
    r"backend\app\services",
    r"backend\app\worker",
    r"backend\alembic\versions",
    r"frontend\src\app\(dashboard)\dashboard",
    r"frontend\src\app\(dashboard)\alerts\[alertId]",
    r"frontend\src\app\(dashboard)\accounts\[accountId]",
    r"frontend\src\app\(dashboard)\transactions",
    r"frontend\src\app\(dashboard)\cases",
    r"frontend\src\app\(dashboard)\graph",
    r"frontend\src\app\(dashboard)\data-import",
    r"frontend\src\app\auth\login",
    r"frontend\src\app\auth\register",
    r"frontend\src\components\layout",
    r"frontend\src\components\ui",
    r"frontend\src\lib",
    r"frontend\src\store",
    r"ml\temporal",
    r"ml\behavioral",
    r"ml\graph",
    r"ml\fusion",
    r"ml\verification",
    r"ml\explainability",
    r"ml\llm",
    r"data\sample",
    r"docker\api",
    r"docker\web",
    r"docker\nginx",
    r"docker\postgres",
    r"tests",
    r"scripts",
]

for d in dirs:
    os.makedirs(os.path.join(base, d), exist_ok=True)

print("ALL_DIRS_CREATED")
