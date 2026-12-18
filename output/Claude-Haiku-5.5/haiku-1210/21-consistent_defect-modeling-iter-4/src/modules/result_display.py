"""Result presentation, fairness reporting and TXT export."""
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.statistics_utils import chi_square_test, mean, z_test

SIGNIFICANCE_LEVEL = 0.05
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green
COLOR_RESET = "\033[0m"


class ResultDisplay:
    """Displays draw results and fairness reports, and exports them to TXT."""

    def __init__(self):
        self._results = {}

    def set_results(self, results):
        self._results = {name: [dict(w) for w in winners] for name, winners in results.items()}

    def display_fairness_report(self, employees):
        print(self._render_fairness(employees))

    def generate_report_content(self, employees):
        generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sections = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {generated}",
            "",
            self._render_results(colored=False),
            "",
            self._render_fairness(employees),
        ]
        return "\n".join(sections) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return FileUtils().save_text_report(content)

    def display_results(self):
        print(self._render_results(colored=True))

    # ----- rendering -----

    def _render_results(self, colored):
        if not self._results:
            return "No draw results available."
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if colored and position < len(PRIZE_COLORS) else ""
            reset = COLOR_RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners (draw terminated or insufficient candidates).{reset}")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {winner['employee_id'][:2]} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    def _render_fairness(self, employees):
        if not employees:
            return "Fairness report unavailable: no employee data."
        metrics = self._compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Employees in list: {metrics['total']}",
            f"Unique winners: {metrics['unique_winners']}",
        ]
        if metrics["no_winners"]:
            lines.append(metrics["conclusion"])
            return "\n".join(lines)

        lines += [
            "",
            "[Z-test: participation points, winners vs. overall]",
            f"  Winners' mean points : {metrics['winners_mean']:.2f}",
            f"  Overall mean points  : {metrics['overall_mean']:.2f}",
            f"  z statistic          : {metrics['z']:.4f}",
            f"  p-value (two-sided)  : {metrics['z_p']:.4f}",
            "",
            "[Chi-square test: department winner ratios vs. department proportions]",
            f"  {'Dept':<8}{'Headcount':>10}{'Expected':>12}{'Observed':>10}",
        ]
        for code, headcount, expected, observed in metrics["dept_rows"]:
            lines.append(f"  {code:<8}{headcount:>10}{expected:>12.2f}{observed:>10}")
        lines += [
            f"  chi2 value         : {metrics['chi2']:.4f}",
            f"  degrees of freedom : {metrics['df']}",
            f"  p-value            : {metrics['chi_p']:.4f}",
            "",
            f"Conclusion: {metrics['conclusion']}",
        ]
        return "\n".join(lines)

    # ----- computation -----

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        total = len(employees)
        metrics = {"total": total, "unique_winners": len(winners), "no_winners": False}
        if not winners:
            metrics["no_winners"] = True
            metrics["conclusion"] = "No winners drawn; fairness tests are not applicable."
            return metrics

        overall_points = [e["score"] for e in employees]
        overall_mean = mean(overall_points)
        winner_points = [w["score"] for w in winners]
        winners_mean = mean(winner_points)
        z_stat, z_p = z_test(winner_points, overall_points)

        headcount = Counter(e["employee_id"][:2] for e in employees)
        observed_counts = Counter(w["employee_id"][:2] for w in winners)
        codes = sorted(headcount)
        observed = [observed_counts.get(code, 0) for code in codes]
        expected = [len(winners) * headcount[code] / total for code in codes]
        chi2, df, chi_p = chi_square_test(observed, expected)
        dept_rows = [
            (code, headcount[code], expected[i], observed[i]) for i, code in enumerate(codes)
        ]

        if z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL:
            conclusion = "Statistically consistent with randomness"
        else:
            conclusion = "Statistically inconsistent with randomness (further review recommended)"

        metrics.update(
            {
                "winners_mean": winners_mean,
                "overall_mean": overall_mean,
                "z": z_stat,
                "z_p": z_p,
                "chi2": chi2,
                "df": df,
                "chi_p": chi_p,
                "dept_rows": dept_rows,
                "conclusion": conclusion,
            }
        )
        return metrics
