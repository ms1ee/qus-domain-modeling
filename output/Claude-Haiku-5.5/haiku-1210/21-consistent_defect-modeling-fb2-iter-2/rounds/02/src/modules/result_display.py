import math
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import normal_two_tailed_p, chi_square_p_value

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05
REPORT_TITLE = "Cheng Qingdao District 1 Lottery System - Draw Results"


class ResultDisplay:
    """Displays draw results, computes the fairness report and saves TXT files."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        self._results = {
            name: [dict(w) for w in winners] for name, winners in results.items()
        }

    def show_results(self, use_color=True):
        print(self._format_results(use_color=use_color))

    def _format_results(self, use_color=True):
        if not self._results:
            return "No draw results available."
        lines = ["", "========== Draw Results =========="]
        for position, (name, winners) in enumerate(self._results.items()):
            color = ""
            reset = ""
            if use_color and position < len(PRIZE_COLORS):
                color = PRIZE_COLORS[position]
                reset = ANSI_RESET
            lines.append("")
            lines.append(f"{color}=== {name} ==={reset}")
            if not winners:
                lines.append("  (no winners)")
                continue
            lines.append(
                f"{'Index':>5}  {'Name':<12} {'Employee ID':<12} {'Dept':<6} "
                f"{'Points':>7} {'Tenure(m)':>10}"
            )
            for idx, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}{idx:>5}  {winner['name']:<12} {winner['employee_id']:<12} "
                    f"{self._department(winner):<6} {winner['score']:>7} "
                    f"{winner['tenure']:>10}{reset}"
                )
        lines.append("===================================")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Fairness
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        now = datetime.now()
        lines = [
            REPORT_TITLE,
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
            self._format_results(use_color=False),
            "",
        ]
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        now = datetime.now()
        content = self.generate_report_content(employees)
        return self._file_utils.write_result_file(content, when=now)

    def _collect_winners(self):
        winners = []
        for entries in self._results.values():
            winners.extend(entries)
        return winners

    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def _compute_fairness(self, employees):
        winners = self._collect_winners()
        report = {
            "winner_count": len(winners),
            "winner_mean": None,
            "population_mean": None,
            "z_score": None,
            "z_p": None,
            "dept_rows": [],
            "chi2": None,
            "df": 0,
            "chi2_p": None,
            "consistent": False,
        }
        if not employees or not winners:
            return report

        # Z-test on participation points: winners' mean vs overall mean.
        points = [e["score"] for e in employees]
        pop_mean = sum(points) / len(points)
        pop_var = sum((x - pop_mean) ** 2 for x in points) / len(points)
        pop_std = math.sqrt(pop_var)
        winner_points = [w["score"] for w in winners]
        winner_mean = sum(winner_points) / len(winner_points)
        if pop_std == 0:
            z = 0.0
        else:
            z = (winner_mean - pop_mean) / (pop_std / math.sqrt(len(winner_points)))
        z_p = normal_two_tailed_p(z)

        # Chi-square test on department winner distribution.
        total = len(employees)
        headcount = Counter(self._department(e) for e in employees)
        winner_counts = Counter(self._department(w) for w in winners)
        n_winners = len(winners)
        chi2 = 0.0
        rows = []
        for code in sorted(headcount):
            share = headcount[code] / total
            expected = n_winners * share
            observed = winner_counts.get(code, 0)
            chi2 += (observed - expected) ** 2 / expected
            rows.append(
                {
                    "code": code,
                    "headcount": headcount[code],
                    "share": share,
                    "observed": observed,
                    "win_share": observed / n_winners,
                    "expected": expected,
                }
            )
        df = len(headcount) - 1
        chi2_p = chi_square_p_value(chi2, df)

        report.update(
            {
                "winner_mean": winner_mean,
                "population_mean": pop_mean,
                "z_score": z,
                "z_p": z_p,
                "dept_rows": rows,
                "chi2": chi2,
                "df": df,
                "chi2_p": chi2_p,
                "consistent": z_p > SIGNIFICANCE_LEVEL and chi2_p > SIGNIFICANCE_LEVEL,
            }
        )
        return report

    def _fairness_lines(self, employees):
        report = self._compute_fairness(employees)
        lines = ["", "========== Fairness Report =========="]
        if report["winner_count"] == 0:
            lines.append("No winners available; fairness report cannot be generated.")
            lines.append("=====================================")
            return lines

        lines.append(f"Total participants: {len(employees)}")
        lines.append(f"Total winner entries: {report['winner_count']}")
        lines.append("")
        lines.append("[1] Participation points - Z-test (winners vs. overall)")
        lines.append(f"  Overall mean points : {report['population_mean']:.4f}")
        lines.append(f"  Winners' mean points: {report['winner_mean']:.4f}")
        lines.append(f"  Z-score             : {report['z_score']:.4f}")
        lines.append(f"  p-value             : {report['z_p']:.4f}")
        lines.append("")
        lines.append("[2] Department winner ratio - Chi-square test")
        lines.append(
            f"  {'Dept':<6} {'Headcount':>9} {'Share':>8} {'Winners':>8} "
            f"{'Win share':>10} {'Expected':>9}"
        )
        for row in report["dept_rows"]:
            lines.append(
                f"  {row['code']:<6} {row['headcount']:>9} {row['share'] * 100:>7.2f}% "
                f"{row['observed']:>8} {row['win_share'] * 100:>9.2f}% "
                f"{row['expected']:>9.2f}"
            )
        lines.append(f"  chi-square value    : {report['chi2']:.4f}")
        lines.append(f"  degrees of freedom  : {report['df']}")
        lines.append(f"  p-value             : {report['chi2_p']:.4f}")
        lines.append("")
        if report["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05)")
        lines.append("=====================================")
        return lines
