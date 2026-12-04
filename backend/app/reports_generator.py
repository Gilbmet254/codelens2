import csv
import io
from datetime import datetime

from fpdf import FPDF

from .models import Finding, PullRequest

# ---------- CSV ----------

def pr_report_csv(pr: PullRequest, findings: list[Finding]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["PR", pr.external_id, pr.title])
    writer.writerow(["Author", pr.author])
    writer.writerow(["Branch", f"{pr.branch} -> {pr.base}"])
    writer.writerow(["Severity", pr.severity])
    writer.writerow(["Issues found", pr.issues_count])
    writer.writerow([])
    writer.writerow(["Line", "Severity", "Source", "Tool", "Category", "Message", "Suggestion"])
    for f in findings:
        writer.writerow([f.line, f.severity, f.source, f.tool, f.category, f.message, f.suggestion or ""])
    return buf.getvalue().encode("utf-8")


def team_report_csv(data: dict) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Team code review report", data["range_label"]])
    writer.writerow([])
    writer.writerow(["Metric", "Value"])
    for k, v in data["metrics"].items():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["Issue type", "Category", "Severity", "Occurrences", "Affected PRs", "Trend"])
    for row in data["issue_types"]:
        writer.writerow([row["rule"], row["category"], row["severity"], row["occurrences"], row["prs"], row["trend"]])
    return buf.getvalue().encode("utf-8")


# ---------- PDF ----------

def _ascii(text: str) -> str:
    """fpdf2's built-in core fonts only support latin-1 — swap the handful of
    unicode punctuation marks we use for ASCII-safe equivalents rather than
    shipping a unicode font just for a dash and a middot."""
    return (text or "").replace("\u2014", "-").replace("\u2013", "-").replace("\u00b7", "-")


def _pdf_header(pdf: FPDF, title: str, subtitle: str) -> None:
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _ascii(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(110, 110, 110)
    pdf.cell(0, 6, _ascii(subtitle), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)


def pr_report_pdf(pr: PullRequest, findings: list[Finding]) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    _pdf_header(pdf, f"Code review report — {pr.external_id}", pr.title)

    pdf.set_font("Helvetica", "", 10)
    for label, value in [
        ("Author", pr.author), ("Branch", f"{pr.branch} -> {pr.base}"),
        ("Status", pr.status), ("Severity", pr.severity),
        ("Issues found", str(pr.issues_count)),
        ("Review time", f"{pr.review_duration_ms:.0f} ms"),
        ("Generated", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")),
    ]:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 7, label + ":")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 7, _ascii(value), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Findings", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)

    for f in findings:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(*_severity_color(f.severity))
        pdf.cell(0, 6, _ascii(f"[{f.severity.upper()}] Line {f.line} - {f.tool}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, _ascii(f.message))
        if f.suggestion:
            pdf.set_font("Helvetica", "I", 9)
            pdf.multi_cell(0, 5, _ascii(f"Suggested fix: {f.suggestion}"))
        pdf.ln(2)

    if not findings:
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, "No issues found - clean pass.", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def team_report_pdf(data: dict) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    _pdf_header(pdf, "Team code review report", data["range_label"])

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for k, v in data["metrics"].items():
        pdf.cell(60, 7, k + ":")
        pdf.cell(0, 7, str(v), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Top issue types", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(70, 6, "Rule")
    pdf.cell(35, 6, "Category")
    pdf.cell(25, 6, "Severity")
    pdf.cell(30, 6, "Occurrences")
    pdf.cell(0, 6, "Trend", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for row in data["issue_types"][:15]:
        pdf.cell(70, 6, _ascii(row["rule"])[:40])
        pdf.cell(35, 6, _ascii(row["category"]))
        pdf.cell(25, 6, _ascii(row["severity"]))
        pdf.cell(30, 6, str(row["occurrences"]))
        pdf.cell(0, 6, _ascii(row["trend"]), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def _severity_color(severity: str) -> tuple[int, int, int]:
    return {
        "critical": (220, 38, 38),
        "warning": (180, 130, 10),
        "info": (37, 99, 235),
    }.get(severity, (60, 60, 60))
