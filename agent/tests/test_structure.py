"""The agent's structure: one module talks to the backend, and imports run one way."""

import ast
from pathlib import Path

AGENT = Path(__file__).parent.parent

ALLOWED = {
    "api.py": set(),
    "context.py": {"api"},
    "tools.py": {"api", "context"},
    "undercover.py": {"api"},
    "harness.py": {"api", "context", "tools", "undercover"},
    "__main__.py": {"harness"},
    "__init__.py": set(),
}


def modules():
    return {path.name: ast.parse(path.read_text()) for path in AGENT.glob("*.py")}


def imports(tree):
    """Every module a file imports, with agent modules named without 'agent.'."""
    found = set()
    for node in ast.walk(tree):
        whole = isinstance(node, ast.Import)
        if whole or isinstance(node, ast.ImportFrom) and node.module == "agent":
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.removeprefix("agent."))
    return found


def test_only_the_api_module_talks_to_the_backend():
    for name, tree in modules().items():
        if name == "api.py":
            continue
        paths = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value.startswith("/")
        ]
        assert "httpx" not in imports(tree), f"{name} calls the backend directly"
        assert not paths, f"{name} has backend paths: {paths}"


def test_modules_depend_in_one_direction():
    for name, tree in modules().items():
        used = {module for module in imports(tree) if f"{module}.py" in ALLOWED}
        assert used <= ALLOWED[name], f"{name} imports {used - ALLOWED[name]}"
