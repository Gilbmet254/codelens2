"""
This is what makes the Rules Engine tab real rather than decorative: every
active Rule row is actually executed against submitted code. Regex rules
scan line by line; the two checks that had `pattern: null` in the original
mockup ("Max Function Length", "Unused Imports") are implemented as genuine
AST passes instead of being left as unimplemented placeholders.
"""

import ast
import re
from typing import List

from .models import Rule

MAX_FUNCTION_LINES = 50


def _run_regex_rule(rule: Rule, code: str) -> List[dict]:
    if not rule.pattern:
        return []
    try:
        pattern = re.compile(rule.pattern, re.IGNORECASE)
    except re.error:
        return []

    findings = []
    for i, line in enumerate(code.splitlines(), start=1):
        if pattern.search(line):
            findings.append({
                "source": "rule_engine", "tool": f"rule:{rule.name}",
                "severity": rule.severity, "line": i,
                "message": rule.description or rule.name,
                "suggestion": None, "category": rule.category, "confidence": None,
            })
    return findings


def _run_max_function_length(rule: Rule, code: str) -> List[dict]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    findings = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", node.lineno)
            length = end - node.lineno + 1
            if length > MAX_FUNCTION_LINES:
                findings.append({
                    "source": "rule_engine", "tool": f"rule:{rule.name}",
                    "severity": rule.severity, "line": node.lineno,
                    "message": f"Function '{node.name}' is {length} lines long (exceeds {MAX_FUNCTION_LINES}).",
                    "suggestion": "Consider splitting this function into smaller pieces.",
                    "category": rule.category, "confidence": None,
                })
    return findings


def _run_unused_imports(rule: Rule, code: str) -> List[dict]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    imported: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported[alias.asname or alias.name.split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    imported[alias.asname or alias.name] = node.lineno

    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}

    findings = []
    for name, lineno in imported.items():
        if name not in used:
            findings.append({
                "source": "rule_engine", "tool": f"rule:{rule.name}",
                "severity": rule.severity, "line": lineno,
                "message": f"Import '{name}' appears to be unused.",
                "suggestion": "Remove the unused import.",
                "category": rule.category, "confidence": None,
            })
    return findings


_CHECKS = {
    "regex": _run_regex_rule,
    "ast_function_length": _run_max_function_length,
    "ast_unused_imports": _run_unused_imports,
}


def analyze(active_rules: List[Rule], code: str, filename: str) -> List[dict]:
    findings: List[dict] = []
    for rule in active_rules:
        check = _CHECKS.get(rule.check_type)
        if check is None:
            continue
        findings += check(rule, code)
    return findings
