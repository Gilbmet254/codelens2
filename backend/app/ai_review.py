"""
AI review layer. Reviews specifically for what static tools and regex rules
can't catch: logic errors, design issues, readability. Asked to self-report
a confidence score so the Settings page's "Confidence Threshold" slider has
something real to filter on.
"""

import json
import os
from typing import List

import anthropic

_REVIEW_PROMPT = """You are an experienced senior software engineer reviewing a pull request.

Review the following {language} code for logic errors, design issues, readability
and maintainability concerns that a static linter or regex rule would NOT
catch. Do not flag pure formatting/style issues.

Respond with ONLY a JSON array, no prose, no markdown fences. Each element:
- "line": integer line number (best estimate; 1 for file-level comments)
- "severity": one of "critical", "warning", "info"
- "message": a concise, specific review comment (1-2 sentences)
- "suggestion": a short, concrete fix suggestion, or null
- "category": one of "logic", "design", "readability", "maintainability", "performance"
- "confidence": your confidence in this finding, a number from 0.0 to 1.0

Return [] if there is nothing worth flagging.

Filename: {filename}

Code:
```
{code}
```"""


def analyze(code: str, filename: str, language: str = "Python") -> List[dict]:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return []

    try:
        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1500,
            messages=[{"role": "user", "content": _REVIEW_PROMPT.format(filename=filename, code=code, language=language)}],
        )
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        items = json.loads(text)
    except Exception:
        return []

    findings = []
    for item in items:
        severity = item.get("severity")
        if severity not in ("critical", "warning", "info"):
            continue
        findings.append({
            "source": "ai_review", "tool": "claude-review",
            "severity": severity, "line": item.get("line", 1),
            "message": item.get("message", ""), "suggestion": item.get("suggestion"),
            "category": item.get("category", "general"),
            "confidence": item.get("confidence", 1.0),
        })
    return findings
