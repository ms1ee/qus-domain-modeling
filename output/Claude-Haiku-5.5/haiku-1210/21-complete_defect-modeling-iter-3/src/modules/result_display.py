"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    RANK_COLORS = {
        0: "\033[31m",  # First Prize: red
        1: "\033[34m",  # Second Prize: blue
        2: "\033[32m",  # Third Prize: green
    }
    RESET = "\033[0m"

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: dict of prize name -> list of employee dicts (as returned by execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self.RANK_COLORS.get(position, "")
            reset = self.RESET if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners (draw terminated due to insufficient candidates).{reset}")
            else:
                header = f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}"
                print(f"{color}{header}{reset}")
                for index, e in enumerate(winners, start=1):
                    print(
                        f"{color}  {index:<5}{e['name']:<16}{e['employee_id']:<14}"
                        f"{e['employee_id'][:2]:<6}{e['score']:<9}{e['tenure']:<10}{reset}"
                    )
            print()

    def display_fairness_report(self, employees):
        print(self.generate_report_content(employees))

    def generate_results_content(self):
        """Plain-text version of the draw results (no color codes)."""
        lines = [
            "=" * 70,
            "Cheng Qingdao District 1 Lottery - Draw Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 70,
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append("")
            lines.append(f"=== {prize_name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  No winners (draw terminated due to insufficient candidates).")
                continue
            lines.append(f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}")
            for index, e in enumerate(winners, start=1):
                lines.append(
                    f"  {index:<5}{e['name']:<16}{e['employee_id']:<14}"
                    f"{e['employee_id'][:2]:<6}{e['score']:<9}{e['tenure']:<10}"
                )
        return "\n".join(lines) + "\n"

    def generate_report_content(self, employees):
        """Build the full fairness report text."""
        winners = self._unique_winners()
        analysis = self._analyzer.analyze(employees, winners)
        alpha = analysis["significance_level"]

        lines = [
            "=" * 70,
            "Cheng Qingdao District 1 Lottery - Fairness Report",
            f"Generated at: {analysis['generated_at'].strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 70,
            f"Total participants: {analysis['total']}",
            f"Unique winners: {analysis['winner_count']}",
            "",
            "--- Z-test: participation points of winners vs overall mean ---",
            f"Overall mean points: {analysis['population_mean']:.4f}",
            f"Overall standard deviation: {analysis['population_std']:.4f}",
        ]
        if analysis["winner_count"] == 0:
            lines += [
                "Winners' mean points: N/A",
                "Z-score: N/A",
                "p-value (two-sided): N/A",
                "Conclusion: No winners; the test was not performed.",
            ]
        else:
            p_value = analysis["p_value"]
            if p_value < alpha:
                conclusion = (
                    f"The winners' mean points differ significantly from the overall mean "
                    f"(alpha = {alpha})."
                )
            else:
                conclusion = (
                    f"No significant difference detected between the winners' mean points and "
                    f"the overall mean (alpha = {alpha})."
                )
            lines += [
                f"Winners' mean points: {analysis['winner_mean']:.4f}",
                f"Z-score: {analysis['z_score']:.4f}",
                f"p-value (two-sided): {p_value:.4f}",
                f"Conclusion: {conclusion}",
            ]

        lines += [
            "",
            "--- Department winner ratios vs department proportions ---",
            f"{'Dept':<6}{'Headcount':<11}{'Expected %':<12}{'Winners':<9}{'Winner %':<11}{'Difference':<11}",
        ]
        for dept in analysis["departments"]:
            expected = dept["expected_ratio"] * 100
            actual = dept["winner_ratio"] * 100
            lines.append(
                f"{dept['code']:<6}{dept['headcount']:<11}{expected:<12.2f}"
                f"{dept['winner_count']:<9}{actual:<11.2f}{actual - expected:+.2f}"
            )
        lines.append("=" * 70)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the fairness report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path("fairness_report")
        return self._file_utils.write_text(path, content)

    def save_results(self):
        """Save the draw results as a TXT file and return its path."""
        content = self.generate_results_content()
        path = self._file_utils.build_result_path("draw_results")
        return self._file_utils.write_text(path, content)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique
