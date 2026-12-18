"""Result presentation, fairness report generation and TXT export."""

import sys
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import mean, one_sample_t_test, chi_square_goodness_of_fit


def _department_of(employee):
    emp_id = str(employee.get("employee_id", ""))
    return emp_id[:2]


def _score_of(employee):
    try:
        return float(employee.get("score", 0))
    except (TypeError, ValueError):
        return 0.0


class ResultDisplay:
    RESET = "\033[0m"
    # Rank by draw order: 1st = red, 2nd = blue, 3rd = green, others = default.
    PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")
    SIGNIFICANCE_LEVEL = 0.05
    REPORT_PREFIX = "lottery_report"

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {
            name: list(winners or []) for name, winners in (results or {}).items()
        }

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def _color_for_rank(self, rank):
        if rank < len(self.PRIZE_COLORS):
            return self.PRIZE_COLORS[rank]
        return ""

    @staticmethod
    def _format_row(index, emp):
        return (
            f"{index:>3}. {emp.get('name', '')} | ID: {emp.get('employee_id', '')} | "
            f"Dept: {_department_of(emp)} | Points: {emp.get('score', '')} | "
            f"Tenure: {emp.get('tenure', '')} months"
        )

    def _results_lines(self):
        lines = []
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize, winners in self._results.items():
            lines.append(f"--- {prize} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  No winners (draw terminated or no eligible candidates).")
            for idx, emp in enumerate(winners, 1):
                lines.append("  " + self._format_row(idx, emp))
            lines.append("")
        return lines

    def _compute_fairness(self, employees):
        employees = list(employees or [])
        winners = self._all_winners()
        total = len(employees)
        alpha = self.SIGNIFICANCE_LEVEL

        overall_mean = mean([_score_of(e) for e in employees]) if employees else 0.0
        winner_scores = [_score_of(w) for w in winners]
        winner_mean = mean(winner_scores) if winner_scores else 0.0
        if winner_scores:
            pts_stat, pts_p, pts_df = one_sample_t_test(winner_scores, overall_mean)
        else:
            pts_stat, pts_p, pts_df = 0.0, 1.0, 0

        headcounts = Counter(_department_of(e) for e in employees)
        winner_counts = Counter(_department_of(w) for w in winners)
        departments = sorted(headcounts)
        rows = []
        observed = []
        expected = []
        for dept in departments:
            proportion = headcounts[dept] / total if total else 0.0
            exp_count = len(winners) * proportion
            obs_count = winner_counts.get(dept, 0)
            rows.append((dept, headcounts[dept], proportion, exp_count, obs_count))
            observed.append(obs_count)
            expected.append(exp_count)

        if winners and total:
            dept_stat, dept_p, dept_df = chi_square_goodness_of_fit(observed, expected)
        else:
            dept_stat, dept_p, dept_df = 0.0, 1.0, 0

        reasonable = pts_p >= alpha and dept_p >= alpha
        return {
            "winner_count": len(winners),
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "points_stat": pts_stat,
            "points_p": pts_p,
            "points_df": pts_df,
            "dept_stat": dept_stat,
            "dept_p": dept_p,
            "dept_df": dept_df,
            "dept_rows": rows,
            "reasonable": reasonable,
        }

    def _fairness_lines(self, employees, generated_at):
        f = self._compute_fairness(employees)
        alpha = self.SIGNIFICANCE_LEVEL
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {generated_at:%Y-%m-%d %H:%M:%S}",
            f"Total winners drawn: {f['winner_count']}",
            "",
            "[1] Participation points test (one-sample t-test)",
            f"  Winner mean points: {f['winner_mean']:.4f}",
            f"  Overall mean points: {f['overall_mean']:.4f}",
            f"  t statistic: {f['points_stat']:.4f} (df = {f['points_df']})",
            f"  p-value: {f['points_p']:.4f}",
            "",
            "[2] Department representation test (chi-square goodness of fit)",
            f"  Chi-square statistic: {f['dept_stat']:.4f} (df = {f['dept_df']})",
            f"  p-value: {f['dept_p']:.4f}",
            "  Department breakdown (dept | headcount | proportion | expected | observed):",
        ]
        for dept, headcount, proportion, exp_count, obs_count in f["dept_rows"]:
            lines.append(
                f"    {dept} | {headcount} | {proportion * 100:.2f}% | "
                f"{exp_count:.2f} | {obs_count}"
            )
        lines.append("")
        if f["reasonable"]:
            lines.append(
                f"Verdict: REASONABLE - both tests are non-significant (p >= {alpha})."
            )
        else:
            lines.append(
                f"Verdict: NOT CONFIRMED AS REASONABLE - at least one test is significant "
                f"(p < {alpha}); review the draw."
            )
        return lines

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def display_results(self):
        """Print winners grouped by prize with colors (1st red, 2nd blue, 3rd green)."""
        if not self._results:
            print("No draw results available.")
            return
        use_color = sys.stdout.isatty()
        print("\n=== Draw Results ===")
        for rank, (prize, winners) in enumerate(self._results.items()):
            color = self._color_for_rank(rank) if use_color else ""
            reset = self.RESET if color else ""
            print(f"{color}--- {prize} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                print("  No winners (draw terminated or no eligible candidates).")
            for idx, emp in enumerate(winners, 1):
                print(f"{color}  {self._format_row(idx, emp)}{reset}")
            print()

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees, datetime.now()):
            print(line)

    def generate_report_content(self, employees):
        generated_at = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {generated_at:%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._results_lines())
        lines.extend(self._fairness_lines(employees, generated_at))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(self.REPORT_PREFIX, content, "txt")
