"""Result presentation, fairness analysis and report export."""

import math
import sys
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import mean, sample_stdev, two_sided_t_pvalue, chi_square_sf


class ResultDisplay:
    """Displays lottery results and produces fairness reports."""

    ALPHA = 0.05
    RESET = "\033[0m"
    PRIZE_COLORS = {
        0: "\033[31m",  # First prize: red
        1: "\033[34m",  # Second prize: blue
        2: "\033[32m",  # Third prize: green
    }

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    # ------------------------------------------------------------- basics
    def set_results(self, results):
        self.results = dict(results) if results else {}

    @staticmethod
    def _dept(employee_id):
        return str(employee_id)[:2]

    def _winner_records(self):
        return [w for winners in self.results.values() for w in winners]

    # ------------------------------------------------------------ results
    def _result_lines(self, colored=False):
        if not self.results:
            return ["No draw results available."]
        lines = []
        for idx, (prize, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS.get(idx, "") if colored else ""
            reset = self.RESET if color else ""
            lines.append(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  (no winners drawn){reset}")
            for i, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {i}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._dept(emp['employee_id'])} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def display_results(self):
        colored = sys.stdout.isatty()
        print("\n==== Draw Results ====")
        print("\n".join(self._result_lines(colored=colored)))

    # ----------------------------------------------------------- fairness
    def _compute_fairness(self, employees):
        winners = self._winner_records()
        info = {"winner_count": len(winners), "population": len(employees), "valid": False}
        if not employees or not winners:
            return info
        info["valid"] = True

        pop_scores = [float(e["score"]) for e in employees]
        win_scores = [float(w["score"]) for w in winners]
        pop_mean = mean(pop_scores)
        win_mean = mean(win_scores)
        info["pop_mean"] = pop_mean
        info["win_mean"] = win_mean

        n = len(win_scores)
        info["t_stat"] = None
        info["t_df"] = n - 1
        info["t_p"] = None
        if n >= 2:
            se = sample_stdev(win_scores) / math.sqrt(n)
            if se == 0:
                info["t_p"] = 1.0 if abs(win_mean - pop_mean) < 1e-12 else 0.0
            else:
                t_stat = (win_mean - pop_mean) / se
                info["t_stat"] = t_stat
                info["t_p"] = two_sided_t_pvalue(t_stat, n - 1)

        pop_counts = Counter(self._dept(e["employee_id"]) for e in employees)
        win_counts = Counter(self._dept(w["employee_id"]) for w in winners)
        total_pop = len(employees)
        rows = []
        chi2 = 0.0
        small_expected = False
        for dept in sorted(pop_counts):
            expected = n * pop_counts[dept] / total_pop
            observed = win_counts.get(dept, 0)
            if expected < 5:
                small_expected = True
            chi2 += (observed - expected) ** 2 / expected
            rows.append({
                "dept": dept,
                "headcount": pop_counts[dept],
                "headcount_share": pop_counts[dept] / total_pop,
                "expected": expected,
                "observed": observed,
                "winner_share": observed / n,
            })
        info["dept_rows"] = rows
        info["small_expected"] = small_expected
        k = len(rows)
        info["chi2"] = chi2
        info["chi_df"] = k - 1
        info["chi_p"] = chi_square_sf(chi2, k - 1) if k >= 2 else None

        mean_ok = info["t_p"] is None or info["t_p"] >= self.ALPHA
        chi_ok = info["chi_p"] is None or info["chi_p"] >= self.ALPHA
        info["reasonable"] = mean_ok and chi_ok
        return info

    def _fairness_lines(self, employees):
        info = self._compute_fairness(employees)
        lines = ["==== Fairness Report ===="]
        if not info["valid"]:
            lines.append("No winners or no employees available; fairness analysis not performed.")
            return lines

        lines.append(f"Population size: {info['population']}")
        lines.append(f"Winner records analysed: {info['winner_count']}")
        lines.append("")
        lines.append("1) Participation points: winners vs overall mean")
        lines.append(f"   Overall mean points: {info['pop_mean']:.4f}")
        lines.append(f"   Winners' mean points: {info['win_mean']:.4f}")
        if info["t_p"] is None:
            lines.append("   One-sample t-test: not applicable (fewer than 2 winner records)")
        elif info["t_stat"] is None:
            lines.append("   One-sample t-test: winners have no variance; "
                         f"p-value = {info['t_p']:.4f}")
        else:
            lines.append(f"   One-sample t-test: t = {info['t_stat']:.4f}, "
                         f"df = {info['t_df']}, p = {info['t_p']:.4f}")
        lines.append("")
        lines.append("2) Department winner ratios vs department proportions")
        lines.append(f"   {'Dept':<8}{'Headcount':>10}{'Headcount%':>12}"
                     f"{'Expected':>10}{'Observed':>10}{'Winner%':>10}")
        for row in info["dept_rows"]:
            lines.append(
                f"   {row['dept']:<8}{row['headcount']:>10}"
                f"{row['headcount_share'] * 100:>11.2f}%"
                f"{row['expected']:>10.2f}{row['observed']:>10}"
                f"{row['winner_share'] * 100:>9.2f}%"
            )
        if info["chi_p"] is None:
            lines.append("   Chi-square test: not applicable (fewer than 2 departments)")
        else:
            lines.append(f"   Chi-square goodness-of-fit: chi2 = {info['chi2']:.4f}, "
                         f"df = {info['chi_df']}, p = {info['chi_p']:.4f}")
        if info["small_expected"]:
            lines.append("   Note: some expected counts are below 5; the chi-square "
                         "approximation is less precise.")
        lines.append("")
        if info["reasonable"]:
            lines.append("Conclusion: RESULT REASONABLE - no statistically significant "
                         f"deviation detected (alpha = {self.ALPHA}).")
        else:
            lines.append("Conclusion: DEVIATION DETECTED - a statistically significant "
                         f"deviation was found (alpha = {self.ALPHA}); review recommended.")
        return lines

    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------- export
    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "==== Draw Results ====",
        ]
        body = self._result_lines(colored=False)
        footer = [""] + self._fairness_lines(employees)
        return "\n".join(header + body + footer) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self.file_utils.build_timestamped_filename("lottery_report", "txt")
        return self.file_utils.write_text_file(filename, content)
