import math
from collections import Counter

from modules.statistics_tests import z_test_mean, chi_square_gof_test
from utils.console import colorize, rank_color, format_table
from utils.file_utils import FileUtils

ALPHA = 0.05
REPORT_PREFIX = "lottery_results"


class ResultDisplay:
    """Presents draw results and generates the fairness report."""

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------ helpers
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _result_entries(self):
        """List of (text, color_name_or_None) tuples describing grouped results."""
        entries = []
        if not self.results:
            entries.append(("No draw results available.", None))
            return entries

        headers = ["#", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]
        for rank, (prize_name, winners) in enumerate(self.results.items()):
            color = rank_color(rank)
            entries.append((f"== {prize_name} ==  ({len(winners)} winner(s))", color))
            if not winners:
                entries.append(("  No winners (draw terminated or no eligible candidates).", color))
            else:
                rows = [
                    [str(i), e["name"], e["employee_id"], e["employee_id"][:2],
                     str(e["score"]), str(e["tenure"])]
                    for i, e in enumerate(winners, 1)
                ]
                for line in format_table(headers, rows):
                    entries.append(("  " + line, color))
            entries.append(("", None))
        return entries

    def _fairness_lines(self, employees):
        lines = ["== Fairness Report ==", f"Significance level: alpha = {ALPHA}", ""]
        if not employees:
            lines.append("No employee data available.")
            lines.append("Randomness mark: FAIL (results look unreasonable: no data to evaluate).")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            lines.append("Randomness mark: FAIL (results look unreasonable: no winners to evaluate).")
            return lines

        # 1) Participation points: Z-test of winners' mean vs overall mean
        all_scores = [e["score"] for e in employees]
        n_all = len(all_scores)
        overall_mean = sum(all_scores) / n_all
        population_std = (sum((x - overall_mean) ** 2 for x in all_scores) / n_all) ** 0.5
        winner_scores = [e["score"] for e in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)

        lines.append("1) Z-test: mean participation points of winners vs. overall mean")
        lines.append(f"   Overall mean points : {overall_mean:.2f} (n = {n_all}, sigma = {population_std:.4f})")
        lines.append(f"   Winners mean points : {winner_mean:.2f} (n = {len(winner_scores)})")
        z_value, z_p = z_test_mean(winner_mean, overall_mean, population_std, len(winner_scores))
        points_ok = z_p >= ALPHA
        if math.isinf(z_value):
            lines.append(f"   z = {'inf' if z_value > 0 else '-inf'}, p-value = {z_p:.4f}")
        else:
            lines.append(f"   z = {z_value:.4f}, p-value = {z_p:.4f} (two-sided)")
        lines.append(
            "   Result: " + ("no significant deviation from the overall mean."
                             if points_ok else "significant deviation from the overall mean.")
        )
        lines.append("")

        # 2) Department representation: chi-squared goodness-of-fit test
        total_counts = Counter(e["employee_id"][:2] for e in employees)
        winner_counts = Counter(e["employee_id"][:2] for e in winners)
        n_win = len(winners)
        departments = sorted(total_counts)

        lines.append("2) Chi-squared test: department winner ratios vs. department proportions")
        headers = ["Department", "Share", "Winners", "Win ratio", "Expected"]
        rows = []
        observed = []
        expected = []
        for dept in departments:
            share = total_counts[dept] / n_all
            exp_count = n_win * share
            obs_count = winner_counts.get(dept, 0)
            observed.append(obs_count)
            expected.append(exp_count)
            rows.append([
                dept,
                f"{share * 100:.2f}%",
                str(obs_count),
                f"{obs_count / n_win * 100:.2f}%",
                f"{exp_count:.2f}",
            ])
        for line in format_table(headers, rows):
            lines.append("   " + line)

        if len(departments) < 2:
            dept_ok = True
            lines.append("   Only one department present; test not applicable.")
        else:
            chi2, df, chi_p = chi_square_gof_test(observed, expected)
            dept_ok = chi_p >= ALPHA
            lines.append(f"   chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
            lines.append(
                "   Result: " + ("winner distribution is consistent with department proportions."
                                 if dept_ok else "winner distribution deviates from department proportions.")
            )
            if any(e < 5 for e in expected):
                lines.append("   Note: some expected counts are below 5; the chi-squared approximation may be rough.")
        lines.append("")

        if points_ok and dept_ok:
            lines.append("Randomness mark: PASS (results look reasonable).")
        else:
            lines.append("Randomness mark: FAIL (results look unreasonable: statistically significant deviation detected).")
        return lines

    # ------------------------------------------------------------ public API
    def display_results(self):
        for text, color in self._result_entries():
            print(colorize(text, color))

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = ["Cheng Qingdao District 1 Lottery Report", ""]
        lines.append("== Draw Results ==")
        for text, _ in self._result_entries():
            lines.append(text)
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(REPORT_PREFIX, content)
