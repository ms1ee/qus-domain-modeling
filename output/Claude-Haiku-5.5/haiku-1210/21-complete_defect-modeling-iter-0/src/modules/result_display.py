"""Result presentation, fairness verification and report generation."""

import math
from datetime import datetime

from modules.employee_manager import get_department_code
from utils.file_utils import FileUtils
from utils.table_formatter import format_table


PRIZE_COLORS = ("red", "blue", "green")
ANSI_CODES = {"red": "31", "blue": "34", "green": "32"}
ANSI_RESET = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05
RESULT_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    def __init__(self) -> None:
        self._file_utils = FileUtils()
        self._results: dict[str, list[dict]] = {}
        self._drawn_at: datetime | None = None

    @property
    def results(self) -> dict[str, list[dict]]:
        return {name: list(winners) for name, winners in self._results.items()}

    @property
    def drawn_at(self) -> datetime | None:
        return self._drawn_at

    def set_results(self, results: dict) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}
        self._drawn_at = datetime.now()

    def has_results(self) -> bool:
        return any(self._results.values())

    @staticmethod
    def get_display_color(position: int) -> str:
        """Color by prize rank: first red, second blue, third green, others default."""
        if 0 <= position < len(PRIZE_COLORS):
            return PRIZE_COLORS[position]
        return "default"

    # ------------------------------------------------------------------
    # Result viewing
    # ------------------------------------------------------------------
    def display_results(self, use_color: bool = True) -> None:
        if not self._results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self._results.items()):
            start, end = self._color_codes(self.get_display_color(position), use_color)
            print(f"{start}=== {prize_name} ({len(winners)} winner(s)) ==={end}")
            if winners:
                for line in format_table(RESULT_HEADERS, self._result_rows(winners)):
                    print(f"{start}{line}{end}")
            else:
                print(f"{start}(no winners){end}")
            print()

    @staticmethod
    def _color_codes(color: str, use_color: bool) -> tuple[str, str]:
        if use_color and color in ANSI_CODES:
            return f"\033[{ANSI_CODES[color]}m", ANSI_RESET
        return "", ""

    @staticmethod
    def _result_rows(winners: list[dict]) -> list[list]:
        return [
            [i, e["name"], e["employee_id"], get_department_code(e["employee_id"]),
             e["score"], e["tenure"]]
            for i, e in enumerate(winners, start=1)
        ]

    # ------------------------------------------------------------------
    # Fairness verification
    # ------------------------------------------------------------------
    def _unique_winners(self) -> list[dict]:
        seen: set[str] = set()
        unique: list[dict] = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _calculate_fairness(self, employees: list[dict]) -> dict:
        n = len(employees)
        if n == 0:
            raise ValueError("Employee list is empty.")

        scores = [e["score"] for e in employees]
        overall_mean = sum(scores) / n
        sigma = math.sqrt(sum((s - overall_mean) ** 2 for s in scores) / n)

        winners = self._unique_winners()
        m = len(winners)
        winner_mean = None
        z_score = None
        p_value = None
        if m > 0:
            winner_mean = sum(w["score"] for w in winners) / m
            if sigma > 0:
                z_score = (winner_mean - overall_mean) / (sigma / math.sqrt(m))
                # Two-tailed p-value of the standard normal distribution.
                p_value = math.erfc(abs(z_score) / math.sqrt(2))
            else:
                z_score = 0.0
                p_value = 1.0

        dept_headcount: dict[str, int] = {}
        for employee in employees:
            code = get_department_code(employee["employee_id"])
            dept_headcount[code] = dept_headcount.get(code, 0) + 1
        dept_winners: dict[str, int] = {}
        for winner in winners:
            code = get_department_code(winner["employee_id"])
            dept_winners[code] = dept_winners.get(code, 0) + 1

        departments = []
        for code in sorted(dept_headcount):
            headcount = dept_headcount[code]
            winner_count = dept_winners.get(code, 0)
            departments.append({
                "code": code,
                "headcount": headcount,
                "proportion": headcount / n,
                "winner_count": winner_count,
                "winner_ratio": winner_count / m if m else 0.0,
            })

        return {
            "overall_mean": overall_mean,
            "winner_count": m,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "departments": departments,
        }

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        summary = self._calculate_fairness(employees)
        lines = ["==== Fairness Report ===="]
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total unique winners: {summary['winner_count']}")
        lines.append(f"Overall mean participation points: {summary['overall_mean']:.4f}")

        if summary["winner_count"] == 0:
            lines.append("No winners were drawn; the Z-test cannot be computed.")
        else:
            lines.append(f"Winner mean participation points: {summary['winner_mean']:.4f}")
            lines.append(f"Z-score: {summary['z_score']:.4f}")
            lines.append(f"P-value (two-tailed): {summary['p_value']:.4f}")
            if summary["p_value"] < SIGNIFICANCE_LEVEL:
                lines.append(
                    f"Conclusion: the winners' mean differs significantly from the overall mean "
                    f"at alpha = {SIGNIFICANCE_LEVEL}."
                )
            else:
                lines.append(
                    f"Conclusion: no significant difference between the winners' mean and the "
                    f"overall mean at alpha = {SIGNIFICANCE_LEVEL}."
                )

        lines.append("")
        lines.append("Department winner ratios vs. department proportions:")
        rows = [
            [d["code"], d["headcount"], f"{d['proportion'] * 100:.2f}%",
             d["winner_count"], f"{d['winner_ratio'] * 100:.2f}%",
             f"{(d['winner_ratio'] - d['proportion']) * 100:+.2f}%"]
            for d in summary["departments"]
        ]
        lines.extend(format_table(
            ["Dept", "Headcount", "Proportion", "Winners", "Winner Ratio", "Difference"], rows
        ))
        return lines

    def display_fairness_report(self, employees: list[dict]) -> None:
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------------
    # Report generation and saving
    # ------------------------------------------------------------------
    def generate_report_content(self, employees: list[dict]) -> str:
        lines = ["Cheng Qingdao District 1 Lottery Report"]
        lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        if self._drawn_at:
            lines.append(f"Drawn at: {self._drawn_at.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        lines.append("==== Draw Results ====")
        if not self._results:
            lines.append("No draw results available.")
        for position, (prize_name, winners) in enumerate(self._results.items()):
            lines.append(f"[{prize_name}] ({len(winners)} winner(s)) - color: "
                         f"{self.get_display_color(position)}")
            if winners:
                lines.extend(format_table(RESULT_HEADERS, self._result_rows(winners)))
            else:
                lines.append("(no winners)")
            lines.append("")

        if employees:
            lines.extend(self._fairness_lines(employees))
        else:
            lines.append("No employee data available for the fairness report.")
        lines.append("")
        return "\n".join(lines)

    def save_report(self, employees: list[dict]) -> str:
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("lottery_report")
        return self._file_utils.write_text(path, content)
