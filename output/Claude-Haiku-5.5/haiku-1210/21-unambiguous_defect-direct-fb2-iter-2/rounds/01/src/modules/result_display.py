"""Result presentation, fairness verification and report generation."""

from collections import Counter

from modules.employee_manager import format_employee_table
from utils import stats
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    RESET = "\033[0m"
    # Colors by prize position: 1st red, 2nd blue, 3rd green, others default.
    PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}
    ALPHA = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (dict of prize name -> list of employees)."""
        self._results = {name: [dict(e) for e in winners]
                         for name, winners in results.items()}

    # ------------------------------------------------------------ results
    def display_results(self):
        """Print the colored results grouped by prize."""
        print(self._render_results(color=True))

    def _render_results(self, color):
        if not self._results:
            return "No draw results available."
        blocks = []
        for position, (prize, winners) in enumerate(self._results.items()):
            code = self.PRIZE_COLORS.get(position, "") if color else ""
            reset = self.RESET if (color and code) else ""
            block = [f"{code}== {prize} ({len(winners)} winner(s)) =={reset}"]
            if winners:
                table = format_employee_table(winners)
                block.extend(f"{code}{line}{reset}" for line in table.splitlines())
            else:
                block.append(f"{code}(no winners: draw terminated or not enough candidates){reset}")
            blocks.append("\n".join(block))
        return "\n\n".join(blocks)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    # ------------------------------------------------------------ fairness
    def _fairness_lines(self, employees):
        lines = ["=" * 64, "FAIRNESS REPORT", "=" * 64]
        if not employees:
            lines.append("No employee data available.")
            return lines

        total = len(employees)
        scores_all = [e["score"] for e in employees]
        overall_mean = stats.mean(scores_all)
        overall_sigma = stats.population_std(scores_all)
        all_positions = sum(len(w) for w in self._results.values())
        winners = self._unique_winners()
        lines.append(f"Total employees: {total}")
        lines.append(f"Total winning positions: {all_positions}")
        lines.append(f"Unique winners: {len(winners)}")
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        # Test 1: Z-test of winners' mean participation points vs overall mean.
        lines.append("")
        lines.append("[1] Mean participation points: Z-test")
        lines.append(f"    Overall mean points  : {overall_mean:.4f}")
        lines.append(f"    Overall std deviation: {overall_sigma:.4f}")
        winner_scores = [w["score"] for w in winners]
        winner_mean = stats.mean(winner_scores)
        lines.append(f"    Winners' mean points : {winner_mean:.4f}")
        z_stat, p_points = stats.z_test_mean(winner_scores, overall_mean, overall_sigma)
        lines.append(f"    z = {z_stat:.4f}, p-value = {p_points:.4f}")

        # Test 2: Chi-squared test of department winner ratios vs proportions.
        lines.append("")
        lines.append("[2] Department representation: Chi-squared test")
        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_won = Counter(w["employee_id"][:2] for w in winners)
        observed, expected = [], []
        small_expected = False
        m = len(winners)
        for dept in sorted(dept_total):
            share = dept_total[dept] / total
            exp = m * share
            obs = dept_won.get(dept, 0)
            if exp < 5:
                small_expected = True
            observed.append(obs)
            expected.append(exp)
            lines.append(f"    Dept {dept}: winners {obs} ({obs / m * 100:.2f}%) | "
                         f"proportion {share * 100:.2f}% | expected {exp:.2f}")
        chi2, df, p_chi = stats.chi_square_gof(observed, expected)
        if p_chi is None:
            lines.append("    p-value: N/A (only one department)")
        else:
            lines.append(f"    chi2 = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
        if small_expected:
            lines.append("    Note: some expected counts are below 5; the Chi-squared "
                         "approximation is approximate.")

        # Verdict / randomness marking
        lines.append("")
        reasonable = ((p_points is None or p_points >= self.ALPHA)
                      and (p_chi is None or p_chi >= self.ALPHA))
        if reasonable:
            lines.append(f"Randomness check: PASS - results look reasonable "
                         f"(no significant deviation at alpha = {self.ALPHA}).")
        else:
            lines.append(f"Randomness check: FAIL - significant deviation detected "
                         f"(alpha = {self.ALPHA}); review recommended.")
        lines.append("Note: points-based and tenure-based weighting intentionally favour "
                     "employees with higher values, so deviations may be expected by design.")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------ report/file
    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        parts = [
            "LOTTERY REPORT - Cheng Qingdao District 1",
            "=" * 64,
            "DRAW RESULTS",
            "=" * 64,
            self._render_results(color=False),
            "",
        ]
        parts.extend(self._fairness_lines(employees))
        return "\n".join(parts) + "\n"

    def save_report(self, employees):
        """Save the report to a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report")
        return self._file_utils.write_text(path, content)
