"""Result presentation, fairness report and TXT export."""

from collections import Counter
from datetime import datetime

from modules.fairness import FairnessAnalyzer
from utils.file_utils import FileUtils


PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
RESET_COLOR = "\033[0m"


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store draw results (dict of prize name -> list of employees)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color=True):
        """Print results grouped by prize."""
        if not self._results:
            print("No draw results available.")
            return
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total prizes: {len(self._results)}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_results(content)

    def _result_lines(self, use_color):
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""

            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  No winners (insufficient candidates or no draw).{reset}")
            else:
                header = (
                    f"{'Index':<7}{'Name':<16}{'Employee ID':<14}"
                    f"{'Dept':<7}{'Points':<9}{'Tenure(m)':<10}"
                )
                lines.append(f"{color}{header}{reset}")
                for index, winner in enumerate(winners, start=1):
                    row = (
                        f"{index:<7}{winner['name']:<16}{winner['employee_id']:<14}"
                        f"{winner['employee_id'][:2]:<7}{winner['score']:<9}{winner['tenure']:<10}"
                    )
                    lines.append(f"{color}{row}{reset}")
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        winners = [w for group in self._results.values() for w in group]
        lines = [
            "=== Fairness Report ===",
            f"Total employees: {len(employees)}",
            f"Total winner records: {len(winners)}",
        ]
        if not employees or not winners:
            lines.append("Fairness test not applicable: no winners or no employees.")
            return lines

        # Z-test on participation points
        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z, p_z = FairnessAnalyzer.z_test(winner_scores, population_scores)
        winner_mean = sum(winner_scores) / len(winner_scores)
        overall_mean = sum(population_scores) / len(population_scores)

        lines.append("")
        lines.append("[Z-test] Mean participation points of winners vs overall mean")
        lines.append(f"  Winners mean: {winner_mean:.2f}")
        lines.append(f"  Overall mean: {overall_mean:.2f}")
        lines.append(f"  Z = {z:.4f}, p-value = {p_z:.4f}")
        lines.append(f"  Result: {FairnessAnalyzer.verdict(p_z)}")

        # Chi-square test on department ratios
        population_counts = Counter(e["employee_id"][:2] for e in employees)
        observed_counts = Counter(w["employee_id"][:2] for w in winners)
        total_population = sum(population_counts.values())
        total_winners = len(winners)

        lines.append("")
        lines.append("[Chi-square] Department winner ratio vs department proportion")
        lines.append(f"  {'Dept':<8}{'Winners':<10}{'Win %':<10}{'Headcount':<11}{'Share %':<10}")
        for dept in sorted(population_counts):
            won = observed_counts.get(dept, 0)
            headcount = population_counts[dept]
            lines.append(
                f"  {dept:<8}{won:<10}{won / total_winners * 100:<10.2f}"
                f"{headcount:<11}{headcount / total_population * 100:<10.2f}"
            )

        chi2, df, p_chi = FairnessAnalyzer.chi_square(observed_counts, population_counts)
        if df < 1:
            lines.append("  Only one department present; chi-square test not applicable.")
        else:
            lines.append(f"  chi² = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
            lines.append(f"  Result: {FairnessAnalyzer.verdict(p_chi)}")

        lines.append("")
        overall_ok = p_z > FairnessAnalyzer.ALPHA and (df < 1 or p_chi > FairnessAnalyzer.ALPHA)
        if overall_ok:
            lines.append("Overall conclusion: Statistically consistent with randomness")
        else:
            lines.append("Overall conclusion: Statistically inconsistent with randomness (review required)")
        return lines
