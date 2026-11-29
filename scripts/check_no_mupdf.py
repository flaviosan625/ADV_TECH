"""Verificação obrigatória anti-MuPDF via pacotes, AST e binários (Issue #12 / #13 / #19)."""

from __future__ import annotations

import ast
import pathlib
import shutil
import sys
from importlib import metadata

FORBIDDEN_TOKENS = ("mupdf", "pymupdf", "fitz", "mutool")
ROOT = pathlib.Path(__file__).resolve().parent.parent


def _contains_forbidden(text: str) -> str | None:
    lowered = text.lower()
    for token in FORBIDDEN_TOKENS:
        if token in lowered:
            return token
    return None


def check_installed_packages() -> list[str]:
    """Retorna pacotes instalados no ambiente que contenham tokens proibidos."""
    violations: list[str] = []
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").lower()
        if _contains_forbidden(name):
            violations.append(f"installed-package:{name}")
    return violations


def check_system_binaries() -> list[str]:
    """Verifica se há binários CLI do MuPDF expostos no PATH."""
    violations: list[str] = []
    for binary in ("mutool", "mupdf"):
        found = shutil.which(binary)
        if found:
            violations.append(f"system-binary:{binary}={found}")
    return violations


def _check_python_ast(py_file: pathlib.Path) -> list[str]:
    """Analisa imports e chamadas dinâmicas em arquivos Python via AST."""
    violations: list[str] = []
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    rel = py_file.relative_to(ROOT)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _contains_forbidden(alias.name):
                    violations.append(f"{rel}:{node.lineno}:import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if _contains_forbidden(module):
                violations.append(f"{rel}:{node.lineno}:from {module}")
        elif isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            if func_name in {"import_module", "__import__"} and node.args:
                arg0 = node.args[0]
                if (
                    isinstance(arg0, ast.Constant)
                    and isinstance(arg0.value, str)
                    and _contains_forbidden(arg0.value)
                ):
                    violations.append(f"{rel}:{node.lineno}:{func_name}({arg0.value!r})")
    return violations


def check_project_files() -> list[str]:
    """Verifica pyproject.toml, Dockerfile e imports Python em src/ e tests/."""
    violations: list[str] = []

    pyproject = ROOT / "pyproject.toml"
    if pyproject.exists():
        for line_no, line in enumerate(pyproject.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.split("#", 1)[0].strip()
            if stripped and _contains_forbidden(stripped):
                violations.append(f"pyproject.toml:{line_no}:{stripped}")

    dockerfile = ROOT / "Dockerfile"
    if dockerfile.exists():
        for line_no, line in enumerate(dockerfile.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.split("#", 1)[0].strip()
            sanitized = stripped.replace("check_no_mupdf.py", "")
            if sanitized and _contains_forbidden(sanitized):
                violations.append(f"Dockerfile:{line_no}:{stripped}")

    for folder in ("src", "tests"):
        base = ROOT / folder
        if not base.exists():
            continue
        for py_file in base.rglob("*.py"):
            violations.extend(_check_python_ast(py_file))

    return violations


def main() -> int:
    violations = check_installed_packages() + check_system_binaries() + check_project_files()
    if violations:
        print("ERRO ANTI-MUPDF: dependências/referências proibidas encontradas:")
        for item in violations:
            print(f"  - {item}")
        return 1
    print("OK: nenhuma dependência ou importação MuPDF/PyMuPDF/fitz encontrada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
