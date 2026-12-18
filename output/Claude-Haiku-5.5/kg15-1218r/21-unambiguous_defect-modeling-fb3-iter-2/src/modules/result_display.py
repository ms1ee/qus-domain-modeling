"""Result presentation: colored winner lists, fairness report and TXT export."""

from datetime import datetime

from modules.fairness import FairnessAnalyzer
from utils.console import colorize
from utils.file_utils import FileUtils

PRIZE_COLORS = ["red", "blue", "green"]  # First, second, third prize; others use default color
REPORT_FILE_PREFIX = "lottery_result"


class ResultDisplay:
    """Displays draw results and the fairness report."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()
        self.analyzer = FairnessAnalyzer()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery (order preserved)."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self.results)

    # ----- results view ------------------------------------------------
    def show_results(self):
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            title = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            print(colorize(title, color))
            if not winners:
                print("  (no winners: draw terminated or no eligible candidates)")
                continue
            print(self._table_header())
            for row in self._table_rows(winners):
                print(row)
            print()

    @staticmethod
    def _table_header():
        return f"  {'No.':<6}{'Name':<16}{'Employee ID':<14}{'Dept':<7}{'Points':<9}{'Tenure(m)':<10}"

    @staticmethod
    def _table_rows(winners):
        rows = []
        for index, employee in enumerate(winners, start=1):
            rows.append(
                f"  {index:<6}{employee['name']:<16}{employee['employee_id']:<14}"
                f"{employee['employee_id'][:2]:<7}{employee['score']:<9}{employee['tenure']:<10}"
            )
        return rows

    # ----- fairness report ---------------------------------------------
    def _fairness_lines(self, result):
        lines = []
        lines.append("[Fairness Analysis] significance level alpha = 0.05")
        if result.is_reasonable is None:
            lines.append("  Not evaluated: no winners were drawn.")
            return lines
        lines.append(
            f"  Winners' mean participation points: {result.winner_mean_points:.2f} "
            f"| Overall mean: {result.overall_mean_points:.2f}"
        )
        for test in result.tests:
            lines.append(f"  Test: {test.test_name}")
            lines.append(
                f"    statistic = {test.statistic:.4f}, p-value = {test.p_value:.4f}, "
                f"significant = {'Yes' if test.significant else 'No'}"
            )
        lines.append("  Department comparison:")
        lines.append(
            f"    {'Dept':<8}{'Headcount':>10}{'Expected %':>12}{'Winners':>9}{'Actual %':>10}"
        )
        for row in result.department_rows:
            lines.append(
                f"    {row.code:<8}{row.headcount:>10}{row.expected_share * 100:>11.2f}%"
                f"{row.winners:>9}{row.actual_share * 100:>9.2f}%"
            )
        for note in result.notes:
            lines.append(f"  Note: {note}")
        return lines

    @staticmethod
    def _verdict_text(result):
        if result.is_reasonable is None:
            return "Randomness marking: NOT EVALUATED (no winners)"
        if result.is_reasonable:
            return (
                "Randomness marking: RANDOM - PASS. The results are reasonable and "
                "statistically random (no significant deviation detected)."
            )
        return (
            "Randomness marking: NOT RANDOM - FAIL. The results are not reasonable "
            "(REVIEW RECOMMENDED: a significant deviation was detected)."
        )

    def _analyze(self, employees, now):
        """Run the fairness analysis and stamp it with the single report timestamp."""
        result = self.analyzer.analyze(employees, self.results)
        result.generated_at = now
        return result

    def display_fairness_report(self, employees):
        """Print the fairness report in English. employees: full list of employee dicts."""
        result = self._analyze(employees, datetime.now())
        print("=" * 70)
        print("FAIRNESS REPORT")
        print("=" * 70)
        for line in self._fairness_lines(result):
            print(line)
        verdict = self._verdict_text(result)
        if result.is_reasonable is None:
            print(verdict)
        elif result.is_reasonable:
            print(colorize(verdict, "green"))
        else:
            print(colorize(verdict, "red"))
        print("=" * 70)

    def _build_report(self, employees, now):
        result = self._analyze(employees, now)
        lines = []
        lines.append("=" * 70)
        lines.append("CHENG QINGDAO DISTRICT 1 LOTTERY - RESULTS AND FAIRNESS REPORT")
        lines.append("=" * 70)
        lines.append(f"Generated at: {now:%Y-%m-%d %H:%M:%S}")
        lines.append(f"Eligible employees: {len(employees)}")
        lines.append(f"Total winner entries: {result.winner_count}")
        lines.append("")
        lines.append("[Draw Results]")
        if not self.results:
            lines.append("  No draw results.")
        for prize_name, winners in self.results.items():
            lines.append(f"  {prize_name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("    (no winners)")
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"    {index}. {employee['name']} | ID {employee['employee_id']} | "
                    f"Dept {employee['employee_id'][:2]} | Points {employee['score']} | "
                    f"Tenure {employee['tenure']} months"
                )
        lines.append("")
        lines.extend(self._fairness_lines(result))
        lines.append("")
        lines.append(self._verdict_text(result))
        lines.append("=" * 70)
        return "\n".join(lines) + "\n"

    def generate_report_content(self, employees):
        """Text content of the TXT report (results and fairness analysis)."""
        return self._build_report(employees, datetime.now())

    def save_report(self, employees):
        """Save the TXT report with a timestamped file name. Returns the file path."""
        now = datetime.now()
        content = self._build_report(employees, now)
        return self.file_utils.save_timestamped_text(REPORT_FILE_PREFIX, content, when=now)
