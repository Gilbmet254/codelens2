MAX_LINES = 1000


class CodeTooLongError(ValueError):
    pass


def check_code_length(code: str) -> None:
    line_count = code.count("\n") + 1
    if line_count > MAX_LINES:
        raise CodeTooLongError(
            f"Submission has {line_count} lines, which exceeds the {MAX_LINES}-line limit. "
            "Split it into smaller files or review it in parts."
        )
