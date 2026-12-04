"""
Wraps pylint (general quality) and bandit (security) and normalizes their
very different JSON formats into one shared finding shape:
{source, tool, severity, line, message, suggestion, category, confidence}

Severity is collapsed to the three tiers the UI actually displays:
critical / warning / info.
"""

import json
import os
import subprocess
import tempfile
from typing import List

_PYLINT_SEVERITY = {"F": "critical", "E": "critical", "W": "warning", "R": "info", "C": "info"}
_BANDIT_SEVERITY = {"HIGH": "critical", "MEDIUM": "warning", "LOW": "info"}


def _run_pylint(filepath: str) -> List[dict]:
    findings = []
    try:
        result = subprocess.run(
            ["pylint", "--output-format=json", "--disable=all",
             "--enable=E,F,W,unused-variable,undefined-variable", filepath],
            capture_output=True, text=True, timeout=20,
        )
        raw = result.stdout.strip()
        if not raw:
            return findings
        for issue in json.loads(raw):
            msg_type = (issue.get("type") or "")[:1].upper()
            findings.append({
                "source": "static_analysis", "tool": "pylint",
                "severity": _PYLINT_SEVERITY.get(msg_type, "info"),
                "line": issue.get("line", 1),
                "message": issue.get("message", ""),
                "suggestion": None,
                "category": issue.get("symbol", "style"),
                "confidence": None,
            })
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        pass
    return findings


def _run_bandit(filepath: str) -> List[dict]:
    findings = []
    try:
        result = subprocess.run(
            ["bandit", "-f", "json", filepath],
            capture_output=True, text=True, timeout=20,
        )
        data = json.loads(result.stdout or "{}")
        for issue in data.get("results", []):
            findings.append({
                "source": "static_analysis", "tool": "bandit",
                "severity": _BANDIT_SEVERITY.get(issue.get("issue_severity", "LOW"), "info"),
                "line": issue.get("line_number", 1),
                "message": issue.get("issue_text", ""),
                "suggestion": None,
                "category": "security",
                "confidence": None,
            })
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        pass
    return findings


def analyze(code: str, filename: str) -> List[dict]:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as tmp:
        tmp.write(code)
        tmp_path = tmp.name
    try:
        return _run_pylint(tmp_path) + _run_bandit(tmp_path)
    finally:
        os.unlink(tmp_path)
