"""Result presentation, fairness report and TXT export."""

from datetime import datetime

from modules.statistics import chi_square_test, mean, z_test
from utils.console import colorize
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them."""

    SIGNIFICANCE = 0.05
    PRIZE_COLORS = ["red", "blue", "green"]

    def __init__(self):
        self.results = {}

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self.results = dict(results or {})

    # ------------------------------------------------------------------ #
    # Console output
    # ------------------------------------------------------------------ #
    def display_results(self):
        """Print winners grouped by prize with colours per prize rank."""
        if not self.results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else None
            print(colorize(f"--- {prize_name} ({len(winners)} winner(s)) ---", color))
            if not winners:
                print("  (no winners)")
                continue
            print(colorize(self._table_header(), color))
            for position, winner in enumerate(winners, start=1):
                print(colorize(self._table_row(position, winner), color))
        print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------------ #
    # Report content and export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        """Return the text of the TXT report (results + fairness report)."""
        employees = list(employees or [])
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "",
        ]
        for prize_name, winners in self.results.items():
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append(self._table_header())
                for position, winner in enumerate(winners, start=1):
                    lines.append(self._table_row(position, winner))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt; return its path."""
        content = self.generate_report_content(employees)
        path = FileUtils().build_result_path(datetime.now())
        FileUtils().write_text(path, content)
        return path

    # ------------------------------------------------------------------ #
    # Fairness computation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _department_code(employee_id):
        return employee_id[:2]

    def _all_winners(self):
        winners = []
        for prize_winners in self.results.values():
            winners.extend(prize_winners)
        return winners

    def _fairness_lines(self, employees):
        employees = list(employees or [])
        lines = ["=== Fairness Report ==="]
        winners = self._all_winners()
        if not employees:
            lines.append("No employee data; fairness report unavailable.")
            return lines
        if not winners:
            lines.append("No winners drawn; fairness report unavailable.")
            return lines

        # Z-test on participation points.
        winner_scores = [w["score"] for w in winners]
        population_scores = [e["score"] for e in employees]
        z_score, p_z = z_test(winner_scores, population_scores)
        lines.append("Z-test (participation points of winners vs. overall):")
        lines.append(f"  Winner mean points: {mean(winner_scores):.2f}")
        lines.append(f"  Overall mean points: {mean(population_scores):.2f}")
        lines.append(f"  z = {z_score:.4f}, p-value = {p_z:.4f}")

        # Chi-square test on department distribution.
        total_people = len(employees)
        headcount = {}
        for emp in employees:
            code = self._department_code(emp["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1
        winner_counts = {}
        for winner in winners:
            code = self._department_code(winner["employee_id"])
            winner_counts[code] = winner_counts.get(code, 0) + 1

        n_winners = len(winners)
        departments = sorted(headcount)
        observed = [winner_counts.get(code, 0) for code in departments]
        expected = [headcount[code] / total_people * n_winners for code in departments]
        chi2, p_chi, df = chi_square_test(observed, expected)

        lines.append("Chi-square test (department winner ratios vs. department proportions):")
        lines.append(f"  chi2 = {chi2:.4f}, degrees of freedom = {df}, p-value = {p_chi:.4f}")
        lines.append(f"  {'Dept':<6} {'Proportion':>12} {'Winner ratio':>14}")
        for code in departments:
            proportion = headcount[code] / total_people
            winner_ratio = winner_counts.get(code, 0) / n_winners
            lines.append(f"  {code:<6} {proportion:>12.2%} {winner_ratio:>14.2%}")

        consistent = p_z > self.SIGNIFICANCE and p_chi > self.SIGNIFICANCE
        if consistent:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append(
                "Conclusion: Not statistically consistent with randomness "
                "(p <= 0.05 in at least one test)"
            )
        return lines

    # ------------------------------------------------------------------ #
    # Table formatting
    # ------------------------------------------------------------------ #
    @staticmethod
    def _table_header():
        return (f"  {'No.':>4}  {'Name':<16} {'Employee ID':<12} {'Dept':<5} "
                f"{'Points':>8} {'Tenure(m)':>10}")

    def _table_row(self, position, winner):
        return (
            f"  {position:>4}  {winner['name']:<16} {winner['employee_id']:<12} "
            f"{self._department_code(winner['employee_id']):<5} "
            f"{winner['score']:>8} {winner['tenure']:>10}"
        )
