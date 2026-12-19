"""Display, fairness verification and export of lottery results."""

import math
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import mean, sample_std, chi_square_p_value


class ResultDisplay:
    """Presents draw results and produces the fairness report."""

    ALPHA = 0.05
    RESET_CODE = "\033[0m"
    # Colours by prize position: 1st red, 2nd blue, 3rd green, others default.
    PRIZE_COLORS = {1: "\033[31m", 2: "\033[34m", 3: "\033[32m"}

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results) if results else {}

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    @staticmethod
    def _colors_enabled():
        return "NO_COLOR" not in os.environ

    def _colorize(self, text, code):
        if code is None or not self._colors_enabled():
            return text
        return f"{code}{text}{self.RESET_CODE}"

    def _result_lines(self, color=True):
        if not self._results:
            return ["No draw results available."]
        lines = ["---- Draw Results ----"]
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            code = self.PRIZE_COLORS.get(position) if color else None
            lines.append(self._colorize(f"[{prize_name}] ({len(winners)} winner(s))", code))
            if not winners:
                lines.append(self._colorize("  (no winners)", code))
            for index, emp in enumerate(winners, start=1):
                line = (
                    f"  {index}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
                lines.append(self._colorize(line, code))
            lines.append("")
        return lines

    def show_results(self):
        """Print winners grouped by prize with colours."""
        print("\n".join(self._result_lines(color=True)))

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    @staticmethod
    def _two_sided_z_pvalue(z_value):
        """Two-sided p-value of the standard normal distribution."""
        return math.erfc(abs(z_value) / math.sqrt(2.0))

    def _compute_fairness(self, employees):
        winners = self._all_winners()
        total = len(employees)
        n_win = len(winners)

        all_scores = [float(e["score"]) for e in employees]
        overall_mean = mean(all_scores) if all_scores else 0.0
        win_scores = [float(w["score"]) for w in winners]
        winner_mean = mean(win_scores) if win_scores else None

        # Test 1: two-sided Z-test, winners' mean points vs overall mean points.
        # Population standard deviation of all employees is the reference sigma.
        z_value = None
        z_p = None
        if n_win >= 1 and total >= 2:
            sigma = math.sqrt(sum((x - overall_mean) ** 2 for x in all_scores) / total)
            if sigma == 0:
                z_p = 1.0 if math.isclose(winner_mean, overall_mean) else 0.0
            else:
                z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(n_win))
                z_p = self._two_sided_z_pvalue(z_value)

        # Test 2: chi-squared goodness of fit, winner department counts vs headcount shares.
        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_win = Counter(w["employee_id"][:2] for w in winners)
        dept_rows = []
        chi2 = 0.0
        categories = 0
        small_expected = False
        for dept in sorted(dept_total):
            count = dept_total[dept]
            expected = n_win * count / total if total else 0.0
            observed = dept_win.get(dept, 0)
            if expected > 0:
                categories += 1
                chi2 += (observed - expected) ** 2 / expected
                if expected < 5:
                    small_expected = True
            dept_rows.append(
                {
                    "dept": dept,
                    "headcount": count,
                    "headcount_share": count / total if total else 0.0,
                    "winners": observed,
                    "winner_share": observed / n_win if n_win else 0.0,
                }
            )
        chi2_df = categories - 1
        chi2_p = None
        if n_win > 0 and chi2_df >= 1:
            chi2_p = chi_square_p_value(chi2, chi2_df)
        else:
            chi2_df = None
            chi2 = None

        p_values = [p for p in (z_p, chi2_p) if p is not None]
        if not p_values:
            status = "INCONCLUSIVE"
            marking = "INCONCLUSIVE"
            verdict = "INCONCLUSIVE - not enough winners to run the statistical tests."
        elif all(p >= self.ALPHA for p in p_values):
            status = "PASS"
            marking = "REASONABLE"
            verdict = (
                "PASS - the randomness check passed; the results look reasonable "
                "(no significant deviation at alpha = 0.05)."
            )
        else:
            status = "FAIL"
            marking = "UNREASONABLE"
            verdict = (
                "FAIL - the randomness check failed; the results do not look reasonable "
                "(significant deviation detected). Check the prize weighting rules and draw records."
            )

        return {
            "total": total,
            "winners": n_win,
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z_value": z_value,
            "z_p": z_p,
            "chi2": chi2,
            "chi2_df": chi2_df,
            "chi2_p": chi2_p,
            "dept_rows": dept_rows,
            "small_expected": small_expected,
            "status": status,
            "marking": marking,
            "verdict": verdict,
        }

    def _fairness_lines(self, employees):
        stats = self._compute_fairness(employees)
        lines = [
            "=" * 60,
            "FAIRNESS REPORT",
            "=" * 60,
            f"Total employees: {stats['total']}",
            f"Total winner entries: {stats['winners']}",
        ]
        if stats["winners"] == 0:
            lines.append("No winners to evaluate.")
            lines.append("")
            lines.append(f"Randomness marking: {stats['status']}")
            lines.append(f"Result marking: {stats['marking']}")
            lines.append(f"Verdict: {stats['verdict']}")
            return lines

        lines.append("")
        lines.append("1) Participation points: winners vs overall population (Z-test)")
        lines.append(f"   Overall mean points: {stats['overall_mean']:.2f}")
        lines.append(f"   Winners mean points: {stats['winner_mean']:.2f}")
        if stats["z_p"] is None:
            lines.append("   Z-test: not applicable (population has no variance)")
        else:
            if stats["z_value"] is None:
                lines.append(f"   Z-test: winners have identical points; p-value = {stats['z_p']:.4f}")
            else:
                lines.append(
                    f"   Z-test: z = {stats['z_value']:.3f}, p-value = {stats['z_p']:.4f}"
                )

        lines.append("")
        lines.append("2) Department winner ratios vs department headcount proportions")
        lines.append(f"   {'Dept':<6}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Win share':>12}")
        for row in stats["dept_rows"]:
            lines.append(
                f"   {row['dept']:<6}{row['headcount']:>10}"
                f"{row['headcount_share'] * 100:>9.2f}%"
                f"{row['winners']:>10}"
                f"{row['winner_share'] * 100:>11.2f}%"
            )
        if stats["chi2_p"] is None:
            lines.append("   Chi-squared test: not applicable (insufficient categories or winners)")
        else:
            lines.append(
                f"   Chi-squared goodness-of-fit test: chi2 = {stats['chi2']:.3f}, "
                f"df = {stats['chi2_df']}, p-value = {stats['chi2_p']:.4f}"
            )
        if stats["small_expected"]:
            lines.append("   Note: some expected counts are below 5; the chi-squared result is approximate.")

        lines.append("")
        lines.append(
            "Note: significant deviations are expected when a prize is weighted by "
            "points or tenure, so interpret the tests in light of the configured rules."
        )
        lines.append("")
        lines.append(f"Randomness marking: {stats['status']}")
        lines.append(f"Result marking: {stats['marking']}")
        lines.append(f"Verdict: {stats['verdict']}")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def generate_report_content(self, employees):
        """Return the full text of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._result_lines(color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path(FileUtils.RESULT_PREFIX)
        self._file_utils.write_text(path, content)
        return path
