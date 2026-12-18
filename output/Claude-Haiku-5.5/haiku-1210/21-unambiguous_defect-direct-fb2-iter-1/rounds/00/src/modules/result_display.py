"""Draw result presentation, fairness analysis and TXT report generation."""

import datetime
from collections import Counter

from modules.employee_manager import department_of
from utils import statistics_utils as stats
from utils.console_utils import colorize
from utils.file_utils import FileUtils

ALPHA = 0.05

PRIZE_COLORS = {
    "first prize": "red",
    "second prize": "blue",
    "third prize": "green",
}


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------ helpers
    def _format_row(self, index: int, employee: dict) -> str:
        return (
            f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
            f"Dept: {department_of(employee)} | Points: {employee['score']} | "
            f"Tenure: {employee['tenure']} months"
        )

    def _prize_color(self, name: str) -> str:
        return PRIZE_COLORS.get(str(name).strip().lower(), "default")

    def _unique_winners(self) -> list:
        unique = {}
        for winners in self.results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    # ------------------------------------------------------------ terminal
    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        for name, winners in self.results.items():
            color = self._prize_color(name)
            lines = [f"[{name}] ({len(winners)} winner(s))"]
            if not winners:
                lines.append("  No winners: the draw was terminated due to insufficient candidates.")
            for index, winner in enumerate(winners, 1):
                lines.append("  " + self._format_row(index, winner))
            for line in lines:
                print(colorize(line, color))
            print()

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report (English)."""
        print("\n".join(self._fairness_section(employees)))

    # ------------------------------------------------------------ report text
    def _results_section(self) -> list:
        lines = ["DRAW RESULTS", "=" * 60]
        if not self.results:
            lines.append("No draw results available.")
        for name, winners in self.results.items():
            lines.append(f"[{name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners: the draw was terminated due to insufficient candidates.")
            for index, winner in enumerate(winners, 1):
                lines.append("  " + self._format_row(index, winner))
            lines.append("")
        return lines

    def _fairness_section(self, employees) -> list:
        lines = ["FAIRNESS REPORT", "=" * 60]
        if not employees:
            lines.append("No employee data available for fairness evaluation.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners were drawn; fairness cannot be evaluated.")
            return lines

        population_scores = [e["score"] for e in employees]
        population_mean = stats.mean(population_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = stats.mean(winner_scores)

        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Unique winners: {len(winners)}")
        lines.append(f"Significance level (alpha): {ALPHA}")
        lines.append("")
        lines.append("[Test 1] Participation points: winners' mean vs overall mean")
        lines.append(f"  Overall mean points : {population_mean:.2f}")
        lines.append(f"  Winners' mean points: {winner_mean:.2f}")
        points_ok = True
        if len(winners) >= 2:
            t_value, p_value, df = stats.one_sample_t_test(winner_scores, population_mean)
            points_ok = p_value >= ALPHA
            lines.append(
                f"  Method: one-sample t-test, df={df}, t={t_value:.4f}, p-value={p_value:.4f}"
            )
            lines.append(
                "  Conclusion: " + (
                    "no significant difference from the overall mean"
                    if points_ok else "significant difference detected"
                )
            )
        else:
            lines.append("  Skipped: at least 2 unique winners are required.")

        total = len(employees)
        winner_total = len(winners)
        population_depts = Counter(department_of(e) for e in employees)
        winner_depts = Counter(department_of(w) for w in winners)
        depts = sorted(population_depts)
        observed = [winner_depts.get(d, 0) for d in depts]
        expected = [winner_total * population_depts[d] / total for d in depts]

        lines.append("")
        lines.append("[Test 2] Department winner ratios vs department proportions")
        lines.append("  Dept | Headcount | Share    | Winners | Winner ratio | Expected winners")
        for dept, obs, exp in zip(depts, observed, expected):
            share = population_depts[dept] / total * 100
            ratio = obs / winner_total * 100
            lines.append(
                f"  {dept:<5}| {population_depts[dept]:<9} | {share:6.2f}% | "
                f"{obs:<7} | {ratio:10.2f}%  | {exp:.2f}"
            )
        dept_ok = True
        if len(depts) >= 2:
            chi2, df, p_value = stats.chi_square_gof(observed, expected)
            dept_ok = p_value >= ALPHA
            lines.append(
                f"  Method: chi-square goodness-of-fit, df={df}, "
                f"chi2={chi2:.4f}, p-value={p_value:.4f}"
            )
            if any(e < 5 for e in expected):
                lines.append("  Note: some expected counts are below 5; the approximation is rough.")
            lines.append(
                "  Conclusion: " + (
                    "winner distribution matches department proportions"
                    if dept_ok else "significant deviation from department proportions"
                )
            )
        else:
            lines.append("  Skipped: only one department is present.")

        lines.append("")
        if points_ok and dept_ok:
            lines.append("Verdict: REASONABLE - no statistically significant deviation was detected.")
        else:
            lines.append("Verdict: ATTENTION - a statistically significant deviation was detected; please review the draw.")
        lines.append(
            "Note: a non-significant result means no detectable bias in this sample; "
            "it does not prove the draw is fair."
        )
        return lines

    def generate_report_content(self, employees) -> str:
        """Full TXT content: header, draw results and fairness report."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            "",
        ]
        lines.extend(self._results_section())
        lines.append("")
        lines.extend(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text_report(content, "lottery_report")
