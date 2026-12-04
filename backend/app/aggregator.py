from typing import List

_SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


def aggregate(findings: List[dict]) -> List[dict]:
    return sorted(findings, key=lambda f: (_SEVERITY_ORDER.get(f["severity"], 3), f.get("line", 0)))


def summarize(findings: List[dict]) -> dict:
    counts = {"critical": 0, "warning": 0, "info": 0}
    for f in findings:
        if f["severity"] in counts:
            counts[f["severity"]] += 1

    if counts["critical"]:
        top = "critical"
    elif counts["warning"]:
        top = "warning"
    elif counts["info"]:
        top = "info"
    else:
        top = "clean"

    return {**counts, "total": len(findings), "top_severity": top}
