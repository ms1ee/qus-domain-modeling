"""Result presentation, fairness analysis and TXT export."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.formatting import format_table

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # 1st red, 2nd blue, 3rd green
PRIZE_COLOR_NAMES = ["red", "blue", "green"]
SIGNIFICANCE_LEVEL = 0.05
RESULT_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


def _normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _department_of(employee_id):
    """Department code: first 2 characters of the employee ID (as text)."""
    return str(employee_id)[:2]


class ResultDisplay:
    def __init__(self, file_utils=None, use_color=True):
        self._file_utils = file_utils or FileUtils()
        self._use_color = use_color
        self._results = {}

    def set_results(self, results):
        """results: dict prize name -> list of winner dicts, as returned by execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()} if results else {}

    # ----- results -------------------------------------------------------

    @staticmethod
    def color_for_position(position):
        """Returns the color name for the prize at a 0-based draw position."""
        if position < len(PRIZE_COLOR_NAMES):
            return PRIZE_COLOR_NAMES[position]
        return "default"

    def _color_code(self, position):
        if position < len(PRIZE_COLORS):
            return PRIZE_COLORS[position]
        return ""

    def _colorize(self, text, code):
        if self._use_color and code:
            return f"{code}{text}{ANSI_RESET}"
        return text

    @staticmethod
    def _prize_block(prize_name, winners):
        lines = [f"[{prize_name}] - {len(winners)} winner(s)"]
        if not winners:
            lines.append("  No winners (draw terminated or no eligible candidates).")
        else:
            rows = [
                [i, w["name"], str(w["employee_id"]), _department_of(w["employee_id"]), w["score"], w["tenure"]]
                for i, w in enumerate(winners, start=1)
            ]
            table = format_table(RESULT_HEADERS, rows)
            lines.extend("  " + line for line in table.splitlines())
        return "\n".join(lines)

    def display_results(self):
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for position, (prize_name, winners) in enumerate(self._results.items()):
            block = self._prize_block(prize_name, winners)
            print(self._colorize(block, self._color_code(position)))
            print()

    def results_text(self) -> str:
        header = f"Draw Results - generated at {datetime.now():%Y-%m-%d %H:%M:%S}"
        blocks = [self._prize_block(name, winners) for name, winners in self._results.items()]
        if not blocks:
            blocks = ["No draw results available."]
        return "\n".join([header, "=" * len(header), ""] + ["\n\n".join(blocks)]) + "\n"

    def save_results(self) -> str:
        path = self._file_utils.generate_filename("draw_results")
        return self._file_utils.write_text(path, self.results_text())

    # ----- fairness ------------------------------------------------------

    def _collect_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                key = str(winner["employee_id"])
                if key not in seen:
                    seen.add(key)
                    unique.append(winner)
        return unique

    def _fairness_stats(self, employees, winners):
        """Z-test of winners' mean participation points against the overall mean.

        Uses the sample standard deviation (n-1) of all employees as sigma.
        Returns None when there are no winners.
        """
        if not winners:
            return None
        scores = [float(e["score"]) for e in employees]
        n_all = len(scores)
        overall_mean = sum(scores) / n_all
        if n_all > 1:
            variance = sum((x - overall_mean) ** 2 for x in scores) / (n_all - 1)
        else:
            variance = 0.0
        sigma = math.sqrt(variance)

        winner_scores = [float(w["score"]) for w in winners]
        n_w = len(winner_scores)
        winner_mean = sum(winner_scores) / n_w

        if sigma == 0:
            z = 0.0
        else:
            z = (winner_mean - overall_mean) / (sigma / math.sqrt(n_w))
        p_value = 2.0 * (1.0 - _normal_cdf(abs(z)))
        p_value = min(max(p_value, 0.0), 1.0)
        return {
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "sigma": sigma,
            "z": z,
            "p": p_value,
            "n_winners": n_w,
        }

    @staticmethod
    def _department_rows(employees, winners):
        total = len(employees)
        total_winners = len(winners)
        headcount = Counter(_department_of(e["employee_id"]) for e in employees)
        win_counts = Counter(_department_of(w["employee_id"]) for w in winners)
        rows = []
        for code in sorted(headcount):
            proportion = headcount[code] / total
            winner_ratio = win_counts.get(code, 0) / total_winners if total_winners else 0.0
            rows.append((code, headcount[code], proportion, win_counts.get(code, 0), winner_ratio))
        return rows

    def generate_report_content(self, employees) -> str:
        now = datetime.now()
        lines = [
            "=" * 70,
            "Lottery Fairness Report",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "=" * 70,
        ]
        if not employees:
            lines.append("No employee data available.")
            return "\n".join(lines) + "\n"

        winners = self._collect_winners()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winners: {len(winners)}")
        lines.append("")

        stats = self._fairness_stats(employees, winners)
        lines.append("1. Participation points Z-test (winners vs. overall mean)")
        if stats is None:
            lines.append("   No winners drawn; the fairness test cannot be performed.")
        else:
            lines.append(f"   Overall mean points:   {stats['overall_mean']:.4f}")
            lines.append(f"   Winners' mean points:  {stats['winner_mean']:.4f}")
            lines.append(f"   Sample std dev:        {stats['sigma']:.4f}")
            lines.append(f"   Winner sample size:    {stats['n_winners']}")
            lines.append(f"   Z-score:               {stats['z']:.4f}")
            lines.append(f"   Two-tailed p-value:    {stats['p']:.4f}")
            if stats["p"] < SIGNIFICANCE_LEVEL:
                conclusion = (
                    "Winners' mean points differ significantly from the overall mean "
                    f"(p < {SIGNIFICANCE_LEVEL})."
                )
            else:
                conclusion = (
                    "No significant difference between winners' mean points and the overall mean "
                    f"(p >= {SIGNIFICANCE_LEVEL})."
                )
            lines.append(f"   Conclusion: {conclusion}")
        lines.append("")

        lines.append("2. Department winner ratios vs. department proportions")
        rows = self._department_rows(employees, winners)
        table_rows = [
            [
                code,
                headcount,
                f"{proportion * 100:.2f}%",
                win_count,
                f"{winner_ratio * 100:.2f}%",
                f"{(winner_ratio - proportion) * 100:+.2f}%",
            ]
            for code, headcount, proportion, win_count, winner_ratio in rows
        ]
        table = format_table(
            ["Department", "Headcount", "Dept proportion", "Winners", "Winner ratio", "Difference"],
            table_rows,
        )
        lines.extend("   " + line for line in table.splitlines())
        lines.append("")
        lines.append(
            "Note: the Z-test assumes points are approximately normally distributed and "
            "uses the sample standard deviation as sigma."
        )
        return "\n".join(lines) + "\n"

    def display_fairness_report(self, employees):
        print(self.generate_report_content(employees))

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        path = self._file_utils.generate_filename("fairness_report")
        return self._file_utils.write_text(path, content)
