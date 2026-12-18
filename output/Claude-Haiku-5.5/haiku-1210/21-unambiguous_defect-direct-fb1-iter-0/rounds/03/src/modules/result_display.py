"""Result presentation, fairness analysis and TXT report generation."""

from collections import Counter
from datetime import datetime

from utils.console import colorize
from utils.file_utils import FileUtils
from utils.stats import chi_square_test, mean, one_sample_t_test

SIGNIFICANCE_LEVEL = 0.05
PRIZE_COLORS = ("red", "blue", "green")


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self, file_utils: FileUtils = None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    def set_results(self, results: dict) -> None:
        """results: as returned by LotteryEngine.execute_lottery."""
        self.results = dict(results) if results else {}

    # ---------------------------------------------------------- result views
    def _group_lines(self, prize_name: str, winners: list) -> list:
        lines = [f"=== {prize_name} ({len(winners)} winner(s)) ==="]
        if not winners:
            lines.append("  No winners drawn for this prize.")
            return lines
        header = (f"  {'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6}"
                  f"{'Points':>8} {'Tenure(m)':>10}")
        lines.append(header)
        lines.append("  " + "-" * (len(header) - 2))
        for index, emp in enumerate(winners, start=1):
            lines.append(
                f"  {index:>4}  {emp['name']:<12} {emp['employee_id']:<12} "
                f"{emp['employee_id'][:2]:<6}{emp['score']:>8} {emp['tenure']:>10}"
            )
        return lines

    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else "default"
            for line in self._group_lines(prize_name, winners):
                print(colorize(line, color))
            print()

    def _results_text_lines(self) -> list:
        if not self.results:
            return ["No draw results available."]
        lines = []
        for prize_name, winners in self.results.items():
            lines.extend(self._group_lines(prize_name, winners))
            lines.append("")
        return lines

    # ------------------------------------------------------------ fairness
    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees: list) -> list:
        lines = ["=== FAIRNESS REPORT ===", "-" * 60]
        if not employees:
            lines.append("No employee data available. Fairness analysis skipped.")
            return lines

        winners = self._unique_winners()
        total = len(employees)
        if not winners:
            lines.append("No winners were drawn. Fairness analysis skipped.")
            return lines

        verdict_checks = []

        # Test 1: mean participation points of winners vs overall mean
        # (one-sample t-test)
        overall_mean = mean([e["score"] for e in employees])
        winner_scores = [w["score"] for w in winners]
        winner_mean = mean(winner_scores)
        lines.append("1) Mean participation points (one-sample t-test)")
        lines.append(f"   Overall mean points of all employees: {overall_mean:.2f} (N={total})")
        lines.append(f"   Mean points of prize winners        : {winner_mean:.2f} (N={len(winners)})")
        if len(winners) >= 2:
            t_stat, df, p_value = one_sample_t_test(winner_scores, overall_mean)
            lines.append(f"   t-statistic = {t_stat:.4f}, degrees of freedom = {df}, "
                         f"p-value = {p_value:.4f}")
            points_ok = p_value >= SIGNIFICANCE_LEVEL
            lines.append("   Winners' mean points are "
                         + ("consistent with" if points_ok else "significantly different from")
                         + " the overall mean.")
        else:
            lines.append("   Too few winners for a t-test (at least 2 are needed); not tested.")
            points_ok = True
        verdict_checks.append(points_ok)

        # Test 2: department winner ratios vs department proportions
        # (chi-square goodness-of-fit test)
        lines.append("")
        lines.append("2) Department winner ratios vs department proportions (chi-square test)")
        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_won = Counter(w["employee_id"][:2] for w in winners)
        departments = sorted(dept_total)
        n_winners = len(winners)
        header = (f"   {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}"
                  f"{'Win ratio':>11}{'Expected':>10}")
        lines.append(header)
        expected_values = []
        for dept in departments:
            expected = n_winners * dept_total[dept] / total
            expected_values.append(expected)
            lines.append(
                f"   {dept:<6}{dept_total[dept]:>10}{dept_total[dept] / total:>12.2%}"
                f"{dept_won.get(dept, 0):>9}{dept_won.get(dept, 0) / n_winners:>11.2%}"
                f"{expected:>10.2f}"
            )
        if len(departments) >= 2:
            observed = [dept_won.get(d, 0) for d in departments]
            chi2, df, p_value = chi_square_test(observed, expected_values)
            lines.append(f"   chi-square = {chi2:.4f}, degrees of freedom = {df}, "
                         f"p-value = {p_value:.4f}")
            if any(e < 5 for e in expected_values):
                lines.append("   Note: some expected counts are below 5; the test is approximate.")
            dept_ok = p_value >= SIGNIFICANCE_LEVEL
            lines.append("   Department winner ratios are "
                         + ("consistent with" if dept_ok else "significantly different from")
                         + " department proportions.")
        else:
            lines.append("   Only one department present; chi-square test not applicable.")
            dept_ok = True
        verdict_checks.append(dept_ok)

        # Verdict
        lines.append("")
        lines.append(f"Significance level: {SIGNIFICANCE_LEVEL}")
        if all(verdict_checks):
            lines.append("Verdict: The result looks reasonable. The draw shows no statistically "
                         "significant unfairness.")
        else:
            lines.append("Verdict: The result should be reviewed. A statistically significant "
                         "deviation was detected; random draws can still produce this by chance.")
        return lines

    # ---------------------------------------------------------- public output
    def display_fairness_report(self, employees: list) -> None:
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees: list) -> str:
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "=" * 60,
            "",
        ]
        body = (self._results_text_lines() + ["=" * 60]
                + self._fairness_lines(employees))
        return "\n".join(header + body) + "\n"

    def save_report(self, employees: list) -> str:
        content = self.generate_report_content(employees)
        path = self.file_utils.build_timestamped_path("lottery_report", "txt")
        return self.file_utils.write_text(path, content)
