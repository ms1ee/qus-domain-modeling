"""Result presentation, fairness analysis and report generation."""

import math
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import (
    chi_square_p_value,
    mean,
    population_std,
    two_sided_p_value,
)


class ResultDisplay:
    """Displays draw results and fairness reports."""

    RESET = "\033[0m"
    PRIZE_COLORS = {
        0: "\033[31m",  # First Prize: red
        1: "\033[34m",  # Second Prize: blue
        2: "\033[32m",  # Third Prize: green
    }

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}
        self.use_color = True

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: [dict(e) for e in winners]
                        for name, winners in results.items()}

    # --------------------------------------------------------- draw results
    def display_results(self):
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS.get(index, "") if self.use_color else ""
            reset = self.RESET if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for i, w in enumerate(winners, start=1):
                print(f"{color}  {i}. {w['name']} | {w['employee_id']} | "
                      f"{w['employee_id'][:2]} | points {w['score']} | "
                      f"tenure {w['tenure']} months{reset}")
            print()

    # ------------------------------------------------------------- helpers
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    def _results_lines(self):
        lines = ["Draw Results", "-" * 40]
        if not self.results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self.results.items():
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for i, w in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. Name: {w['name']} | ID: {w['employee_id']} | "
                    f"Department: {w['employee_id'][:2]} | Points: {w['score']} | "
                    f"Tenure: {w['tenure']} months"
                )
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        lines = ["Fairness Report", "=" * 40]
        population = list(employees or [])
        winners = self._unique_winners()

        if not population:
            lines.append("No employee data available.")
            return lines

        pop_scores = [float(e["score"]) for e in population]
        pop_mean = mean(pop_scores)
        pop_std = population_std(pop_scores)
        lines.append(f"Population size: {len(population)}")
        lines.append(f"Population mean points: {pop_mean:.4f}")
        lines.append(f"Population std deviation of points: {pop_std:.4f}")

        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        win_scores = [float(w["score"]) for w in winners]
        win_mean = mean(win_scores)
        n = len(win_scores)
        lines.append(f"Number of unique winners: {n}")
        lines.append(f"Winners' mean points: {win_mean:.4f}")

        # ---- Z-test: winners' mean points vs overall mean points
        lines.append("")
        lines.append("Z-test (winners' mean points vs overall mean points):")
        if len(population) < 2 or pop_std == 0:
            z_stat = 0.0
            p_value = 1.0
            lines.append("  Note: population points have no variance; "
                         "Z-test is degenerate (Z = 0, p = 1).")
        else:
            z_stat = (win_mean - pop_mean) / (pop_std / math.sqrt(n))
            p_value = two_sided_p_value(z_stat)
        lines.append(f"  Z statistic: {z_stat:.4f}")
        lines.append(f"  Two-sided p-value: {p_value:.4f}")
        if p_value < 0.05:
            lines.append("  Conclusion: the winners' mean points differ significantly "
                         "from the overall mean (p < 0.05).")
        else:
            lines.append("  Conclusion: no significant difference between the winners' "
                         "mean points and the overall mean (p >= 0.05).")

        # ---- Department table and chi-squared test
        pop_counts = {}
        for e in population:
            dept = e["employee_id"][:2]
            pop_counts[dept] = pop_counts.get(dept, 0) + 1
        win_counts = {}
        for w in winners:
            dept = w["employee_id"][:2]
            win_counts[dept] = win_counts.get(dept, 0) + 1

        total_pop = len(population)
        total_win = len(winners)

        lines.append("")
        lines.append("Department winner ratios vs department proportions:")
        lines.append(f"{'Dept':<6}{'Pop':>8}{'PopRatio':>12}{'Winners':>10}"
                     f"{'WinRatio':>12}{'Diff':>10}")

        chi2 = 0.0
        df_groups = 0
        for dept in sorted(set(pop_counts) | set(win_counts)):
            pc = pop_counts.get(dept, 0)
            wc = win_counts.get(dept, 0)
            pop_ratio = pc / total_pop
            win_ratio = wc / total_win
            lines.append(f"{dept:<6}{pc:>8}{pop_ratio * 100:>11.2f}%{wc:>10}"
                         f"{win_ratio * 100:>11.2f}%{(win_ratio - pop_ratio) * 100:>9.2f}%")
            expected = total_win * pop_ratio
            if expected > 0:
                chi2 += (wc - expected) ** 2 / expected
                df_groups += 1

        df = df_groups - 1
        chi_p = chi_square_p_value(chi2, df) if df > 0 else 1.0

        lines.append("")
        lines.append("Chi-squared test (winner department distribution vs population proportions):")
        lines.append(f"  Chi-squared statistic: {chi2:.4f}")
        lines.append(f"  Degrees of freedom: {max(df, 0)}")
        lines.append(f"  p-value: {chi_p:.4f}")
        if df <= 0:
            lines.append("  Conclusion: not enough departments to run the chi-squared test.")
        elif chi_p < 0.05:
            lines.append("  Conclusion: winner department distribution differs significantly "
                         "from department proportions (p < 0.05).")
        else:
            lines.append("  Conclusion: no significant difference between winner department "
                         "distribution and department proportions (p >= 0.05).")
        return lines

    # ----------------------------------------------------------- public API
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report content (results and fairness)."""
        header = [
            "Cheng Qingdao District 1 Lottery Result",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        body = self._results_lines() + [""] + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_timestamped_path(FileUtils.RESULT_FILE_PREFIX, ".txt")
        return self.file_utils.write_text(path, content)
