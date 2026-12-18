"""Result presentation, fairness report generation and TXT export."""

import math
from collections import Counter
from datetime import datetime

from modules.stats_tests import chi_square_sf, mean, population_std, z_test_two_sided_p
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green; others default.
PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")
ALPHA = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (significant deviation, p <= 0.05)"


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self, file_utils=None):
        self.results = {}
        self.file_utils = file_utils if file_utils is not None else FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: list(winners) for name, winners in results.items()}

    # ----- Result viewing -----
    def display_results(self):
        """Print winners grouped by prize with colors."""
        for line in self._result_lines(colored=True):
            print(line)

    def _result_lines(self, colored):
        if not self.results:
            return ["No draw results available."]
        lines = []
        for index, (prize, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            lines.append("{}=== {} ({} winner(s)) ==={}".format(color, prize, len(winners), reset))
            if not winners:
                lines.append("  (No winners)")
            else:
                lines.append("  {:<6}{:<16}{:<14}{:<8}{:<10}{:<12}".format(
                    "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(m)"))
                for number, emp in enumerate(winners, start=1):
                    lines.append("{}  {:<6}{:<16}{:<14}{:<8}{:<10}{:<12}{}".format(
                        color, number, emp["name"], emp["employee_id"], emp["employee_id"][:2],
                        emp["score"], emp["tenure"], reset))
            lines.append("")
        return lines

    # ----- Fairness analysis -----
    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_metrics(self, employees):
        winners = self._unique_winners()
        scores = [emp["score"] for emp in employees]
        metrics = {
            "winner_count": len(winners),
            "overall_mean": mean(scores) if scores else None,
            "winner_mean": mean([w["score"] for w in winners]) if winners else None,
            "z": None,
            "z_p": None,
        }
        if winners and scores:
            sd = population_std(scores)
            if sd > 0:
                z = (metrics["winner_mean"] - metrics["overall_mean"]) / (sd / math.sqrt(len(winners)))
                metrics["z"] = z
                metrics["z_p"] = z_test_two_sided_p(z)
            else:
                metrics["z"] = 0.0
                metrics["z_p"] = 1.0

        total = len(employees)
        dept_total = Counter(self._department(emp) for emp in employees)
        dept_win = Counter(self._department(w) for w in winners)
        winner_total = len(winners)
        rows = []
        chi2 = 0.0
        k = 0
        for dept in sorted(dept_total):
            share = dept_total[dept] / total
            expected = winner_total * share
            observed = dept_win.get(dept, 0)
            rows.append((dept, dept_total[dept], share, observed, expected))
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                k += 1
        df = k - 1
        chi_p = None
        chi_value = None
        if winner_total > 0 and df >= 1:
            chi_value = chi2
            chi_p = chi_square_sf(chi2, df)
        metrics.update({
            "dept_rows": rows,
            "chi2": chi_value,
            "df": df,
            "chi_p": chi_p,
        })
        return metrics

    @staticmethod
    def _verdict(p_value):
        if p_value is None:
            return "Not applicable"
        return CONSISTENT_TEXT if p_value > ALPHA else INCONSISTENT_TEXT

    def _fairness_lines(self, employees):
        if not employees:
            return ["No employee data available for fairness analysis."]
        metrics = self._fairness_metrics(employees)
        lines = ["=" * 60, "Fairness Report", "=" * 60,
                 "Total employees: {}".format(len(employees)),
                 "Total unique winners: {}".format(metrics["winner_count"])]
        if metrics["winner_count"] == 0:
            lines.append("No winners to evaluate.")
            return lines

        lines.append("")
        lines.append("[1] Participation points: Z-test (winners vs. overall mean)")
        lines.append("  Overall mean points : {:.4f}".format(metrics["overall_mean"]))
        lines.append("  Winners mean points : {:.4f}".format(metrics["winner_mean"]))
        if metrics["z"] is not None:
            lines.append("  Z statistic         : {:.4f}".format(metrics["z"]))
            lines.append("  p-value (two-sided) : {:.4f}".format(metrics["z_p"]))
            lines.append("  Verdict             : " + self._verdict(metrics["z_p"]))
        else:
            lines.append("  Not applicable (no variance in participation points).")

        lines.append("")
        lines.append("[2] Department representation: Chi-square test")
        lines.append("  {:<8}{:<12}{:<12}{:<10}{:<12}".format(
            "Dept", "Headcount", "Share", "Winners", "Expected"))
        for dept, headcount, share, observed, expected in metrics["dept_rows"]:
            lines.append("  {:<8}{:<12}{:<12}{:<10}{:<12.2f}".format(
                dept, headcount, "{:.2f}%".format(share * 100), observed, expected))
        if metrics["chi_p"] is not None:
            lines.append("  Chi-square (χ²)     : {:.4f}".format(metrics["chi2"]))
            lines.append("  Degrees of freedom  : {}".format(metrics["df"]))
            lines.append("  p-value             : {:.4f}".format(metrics["chi_p"]))
            lines.append("  Verdict             : " + self._verdict(metrics["chi_p"]))
        else:
            lines.append("  Not applicable (fewer than two departments with expected winners).")

        lines.append("")
        p_values = [p for p in (metrics["z_p"], metrics["chi_p"]) if p is not None]
        if p_values and all(p > ALPHA for p in p_values):
            lines.append("Overall conclusion: " + CONSISTENT_TEXT)
        elif p_values:
            lines.append("Overall conclusion: " + INCONSISTENT_TEXT)
        else:
            lines.append("Overall conclusion: Not enough data for a conclusion.")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ----- Export -----
    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        lines = ["Cheng Qingdao District 1 Lottery Results",
                 "Generated at: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                 ""]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self.file_utils.save_text(content)
