from collections import Counter
from datetime import datetime

from utils.colors import colorize
from utils.file_utils import FileUtils
from utils.stats import department_of, z_test_mean

RANK_COLORS = {0: "red", 1: "blue", 2: "green"}
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------------ results
    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        print("=" * 70)
        print("Draw Results")
        print("=" * 70)
        for rank, (prize_name, winners) in enumerate(self.results.items()):
            color = RANK_COLORS.get(rank)
            print(colorize(f"[{prize_name}] ({len(winners)} winner(s))", color))
            if not winners:
                print(colorize("  (no winners)", color))
            for index, winner in enumerate(winners, start=1):
                line = (
                    f"  {index:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
                print(colorize(line, color))
            print()

    def generate_results_content(self):
        lines = [
            "=" * 70,
            "Draw Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 70,
        ]
        if not self.results:
            lines.append("No draw results available.")
        for prize_name, winners in self.results.items():
            lines.append("")
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {index:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
        return "\n".join(lines) + "\n"

    def save_results(self):
        path = self.file_utils.build_output_path("draw_results")
        return self.file_utils.write_text(path, self.generate_results_content())

    # ------------------------------------------------------------------ fairness
    def _collect_winners(self):
        unique = {}
        for winners in self.results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def display_fairness_report(self, employees):
        print(self.generate_report_content(employees))

    def generate_report_content(self, employees):
        population = list(employees)
        winners = self._collect_winners()
        lines = [
            "=" * 70,
            "Lottery Fairness Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 70,
            f"Population size: {len(population)}",
            f"Unique winners: {len(winners)}",
            "",
            "[1] Z-test: participation points of winners vs. overall mean",
        ]

        if not population:
            lines.append("  Skipped: no employee data.")
        elif not winners:
            lines.append("  Skipped: no winners.")
        else:
            points = [e["score"] for e in population]
            result = z_test_mean([w["score"] for w in winners], points)
            p_value = result["p_value"]
            if p_value < SIGNIFICANCE_LEVEL:
                conclusion = "Significant difference (p < 0.05)."
            else:
                conclusion = "No significant difference (p >= 0.05)."
            lines.extend(
                [
                    f"  Overall mean points:   {result['population_mean']:.4f}",
                    f"  Winners mean points:   {result['sample_mean']:.4f}",
                    f"  Overall std deviation: {result['sigma']:.4f}",
                    f"  Z statistic:           {result['z']:.4f}",
                    f"  p-value (two-sided):   {p_value:.4f}",
                    f"  Conclusion:            {conclusion}",
                    "  Note: winners are drawn without replacement; the test is an approximation.",
                ]
            )

        lines.append("")
        lines.append("[2] Department winner ratios vs. department proportions")
        if not population:
            lines.append("  Skipped: no employee data.")
        elif not winners:
            lines.append("  Skipped: no winners.")
        else:
            pop_counts = Counter(department_of(e["employee_id"]) for e in population)
            win_counts = Counter(department_of(w["employee_id"]) for w in winners)
            total_pop = len(population)
            total_win = len(winners)
            lines.append(
                f"  {'Dept':<8}{'Headcount':>10}{'Pop. share':>13}"
                f"{'Winners':>10}{'Win. share':>13}{'Difference':>13}"
            )
            for dept in sorted(pop_counts):
                pop_share = pop_counts[dept] / total_pop
                win_count = win_counts.get(dept, 0)
                win_share = win_count / total_win
                diff = win_share - pop_share
                lines.append(
                    f"  {dept:<8}{pop_counts[dept]:>10}{pop_share * 100:>12.2f}%"
                    f"{win_count:>10}{win_share * 100:>12.2f}%{diff * 100:>+12.2f}%"
                )

        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        path = self.file_utils.build_output_path("fairness_report")
        return self.file_utils.write_text(path, self.generate_report_content(employees))
