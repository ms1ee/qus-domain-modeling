"""Result presentation, fairness analysis and report generation."""

import math
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from .statistics_utils import mean, sample_std, t_two_sided_p, chi_square_p


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    # Colors by prize rank in draw order: 1st red, 2nd blue, 3rd green, others default
    RANK_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
    RESET = "\033[0m"
    ALPHA = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        self._results = dict(results) if results else {}

    def has_results(self):
        return bool(self._results)

    def _all_winners(self):
        return [w for winners in self._results.values() for w in winners]

    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def display_results(self):
        """Print draw results grouped by prize with color coding."""
        if not self._results:
            print("No draw results available.")
            return
        print("\n========== Draw Results ==========")
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = self.RANK_COLORS[rank] if rank < len(self.RANK_COLORS) else ""
            reset = self.RESET if color else ""
            print(f"\n{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners (draw terminated for this prize).{reset}")
                continue
            for index, emp in enumerate(winners, start=1):
                print(
                    f"{color}  {index:>3}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._department(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
        print("==================================")

    def _results_lines(self):
        lines = ["DRAW RESULTS", "-" * 60]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self._results.items():
            lines.append(f"{prize_name} ({len(winners)} winner(s)):")
            if not winners:
                lines.append("  No winners (draw terminated for this prize).")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {index:>3}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._department(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
            lines.append("")
        return lines

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _analyze(self, employees):
        winners = self._all_winners()
        population_size = len(employees)
        pop_scores = [e["score"] for e in employees]
        pop_mean = mean(pop_scores) if pop_scores else 0.0

        info = {
            "winner_count": len(winners),
            "population_count": population_size,
            "population_mean": pop_mean,
            "winner_mean": None,
            "winner_std": None,
            "t_stat": None,
            "t_p": None,
            "dept_rows": [],
            "chi2": None,
            "chi2_df": None,
            "chi2_p": None,
            "notes": [],
            "verdict": "",
        }

        if population_size == 0 or len(winners) < 2:
            info["verdict"] = (
                "INSUFFICIENT DATA - at least two winners are required for statistical tests."
            )
            return info

        # Test 1: winners' mean participation points vs overall mean (one-sample t-test)
        w_scores = [w["score"] for w in winners]
        n = len(w_scores)
        w_mean = mean(w_scores)
        w_std = sample_std(w_scores)
        info["winner_mean"] = w_mean
        info["winner_std"] = w_std
        if w_std == 0.0:
            t_stat = 0.0 if abs(w_mean - pop_mean) < 1e-12 else math.inf
        else:
            t_stat = (w_mean - pop_mean) / (w_std / math.sqrt(n))
        t_p = t_two_sided_p(t_stat, n - 1)
        info["t_stat"] = t_stat
        info["t_p"] = t_p

        # Test 2: department winner ratios vs department proportions (chi-square GOF)
        pop_counts = Counter(self._department(e) for e in employees)
        win_counts = Counter(self._department(w) for w in winners)
        chi2 = 0.0
        small_expected = False
        rows = []
        for dept in sorted(pop_counts):
            pop_count = pop_counts[dept]
            win_count = win_counts.get(dept, 0)
            expected = n * pop_count / population_size
            if expected < 5:
                small_expected = True
            chi2 += (win_count - expected) ** 2 / expected
            rows.append((
                dept,
                pop_count,
                pop_count / population_size * 100.0,
                win_count,
                win_count / n * 100.0,
                expected,
            ))
        info["dept_rows"] = rows
        info["chi2"] = chi2
        df = len(pop_counts) - 1
        info["chi2_df"] = df
        chi2_p = chi_square_p(chi2, df) if df >= 1 else None
        info["chi2_p"] = chi2_p

        # Notes
        if small_expected:
            info["notes"].append(
                "Some expected department counts are below 5; the chi-square approximation may be unreliable."
            )
        info["notes"].append(
            "Points- or tenure-based prizes intentionally favor certain employees, so "
            "deviations from the population may be by design."
        )
        info["notes"].append(
            "Each win is treated as one observation; repeated wins make observations less independent."
        )

        passed = t_p >= self.ALPHA and (chi2_p is None or chi2_p >= self.ALPHA)
        if passed:
            info["verdict"] = (
                "REASONABLE - no statistically significant deviation detected (alpha = 0.05)."
            )
        else:
            info["verdict"] = (
                "ATTENTION - statistically significant deviation detected; review the "
                "weighting rules and draw records."
            )
        return info

    def _fairness_lines(self, employees):
        info = self._analyze(employees)
        lines = ["FAIRNESS REPORT", "-" * 60]
        lines.append(f"Total employees: {info['population_count']}")
        lines.append(f"Total winners (win records): {info['winner_count']}")
        lines.append(f"Overall mean participation points: {info['population_mean']:.4f}")

        if info["winner_mean"] is None:
            lines.append("")
            lines.append("Verdict: " + info["verdict"])
            return lines

        lines.append("")
        lines.append("Test 1: Participation points of winners vs overall mean")
        lines.append("  Method: one-sample t-test (two-sided, alpha = 0.05)")
        lines.append(f"  Winners' mean points: {info['winner_mean']:.4f}")
        lines.append(f"  Winners' standard deviation: {info['winner_std']:.4f}")
        lines.append(f"  t statistic: {info['t_stat']:.4f}")
        lines.append(f"  p-value: {info['t_p']:.4f}")

        lines.append("")
        lines.append("Test 2: Department winner ratios vs department proportions")
        lines.append("  Method: chi-square goodness-of-fit test (alpha = 0.05)")
        lines.append(
            f"  {'Dept':<8}{'Headcount':>10}{'Share%':>10}{'Winners':>10}{'Win%':>10}{'Expected':>12}"
        )
        for dept, pop_count, pop_pct, win_count, win_pct, expected in info["dept_rows"]:
            lines.append(
                f"  {dept:<8}{pop_count:>10}{pop_pct:>9.2f}%{win_count:>10}"
                f"{win_pct:>9.2f}%{expected:>12.2f}"
            )
        lines.append(f"  chi-square statistic: {info['chi2']:.4f}")
        if info["chi2_p"] is None:
            lines.append("  p-value: not applicable (only one department)")
        else:
            lines.append(f"  degrees of freedom: {info['chi2_df']}")
            lines.append(f"  p-value: {info['chi2_p']:.4f}")

        lines.append("")
        if info["notes"]:
            lines.append("Notes:")
            for note in info["notes"]:
                lines.append(f"  - {note}")
            lines.append("")
        lines.append("Verdict: " + info["verdict"])
        return lines

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        """Print the fairness report (English)."""
        print()
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        header = [
            "CHENGQINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            "",
        ]
        body = self._results_lines() + [""] + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the report to a timestamped TXT file in the current directory
        and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.make_timestamped_path(
            os.getcwd(), "lottery_report", ".txt"
        )
        self._file_utils.write_text(path, content)
        return os.path.abspath(path)
