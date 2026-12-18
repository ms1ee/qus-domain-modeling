"""Terminal helpers: ANSI colors and table formatting."""

RESET = "\033[0m"

COLOR_CODES = {
    "red": "\033[91m",
    "blue": "\033[94m",
    "green": "\033[92m",
    "default": "",
}


def colorize(text: str, color: str) -> str:
    """Wrap text in an ANSI color code. Unknown or default colors return plain text."""
    code = COLOR_CODES.get(color, "")
    if not code:
        return text
    return f"{code}{text}{RESET}"


def format_employee_table(employees: list, start_index: int = 1) -> list:
    """Return formatted table lines (header + rows) for a list of employee dicts."""
    header = (f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6}"
              f"{'Points':>8} {'Tenure(m)':>10}")
    lines = [header, "-" * len(header)]
    for offset, emp in enumerate(employees):
        lines.append(
            f"{start_index + offset:>4}  {emp['name']:<12} {emp['employee_id']:<12} "
            f"{emp['employee_id'][:2]:<6}{emp['score']:>8} {emp['tenure']:>10}"
        )
    return lines
