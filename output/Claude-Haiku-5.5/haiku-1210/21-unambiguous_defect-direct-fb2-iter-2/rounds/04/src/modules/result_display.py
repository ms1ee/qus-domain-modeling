"""Result presentation, fairness verification and report generation."""

import datetime
from collections import Counter

from modules.employee_manager import format_employee_table
from utils import stats
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    RESET = "\033[0m"
    # Colors by prize position: 1st red, 2nd blue, 3rd green, others default.
    PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}
    ALPHA = 0.01
    MIN_EXPECTED = 5.0
    REPORT_PREFIX = "lottery_result"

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
    def _pool_small_cells(self, observed, expected):
        """Pool cells whose expected count is below MIN_EXPECTED into one cell."""
        keep_o, keep_e = [], []
        small_o, small_e = 0, 0.0
        for o, e in zip(observed, expected):
            if e >= self.MIN_EXPECTED:
                keep_o.append(o)
                keep_e.append(e)
            else:
                small_o += o
                small_e += e
        if small_e > 0:
            keep_o.append(small_o)
            keep_e.append(small_e)
        return keep_o, keep_e

    def _evaluate(self, employees):
        """Run both fairness tests. Returns a dict with the statistics and the mark."""
        if not employees:
            return None
        total = len(employees)
        scores_all = [e["score"] for e in employees]
        overall_mean = stats.mean(scores_all)
        overall_sigma = stats.population_std(scores_all)
        winners = self._unique_winners()
        if not winners:
            return {"empty": True, "total": total, "winners": 0}

        winner_scores = [w["score"] for w in winners]
        winner_mean = stats.mean(winner_scores)
        z_stat, p_points = stats.z_test_mean(winner_scores, overall_mean, overall_sigma)

        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_won = Counter(w["employee_id"][:2] for w in winners)
        m = len(winners)
        observed, expected, depts = [], [], []
        for dept in sorted(dept_total):
            share = dept_total[dept] / total
            depts.append((dept, dept_won.get(dept, 0), share, m * share))
            observed.append(dept_won.get(dept, 0))
            expected.append(m * share)

        pooled_o, pooled_e = self._pool_small_cells(observed, expected)
        chi2, df, p_chi = stats.chi_square_gof(pooled_o, pooled_e)

        passed = ((p_points is None or p_points >= self.ALPHA)
                  and (p_chi is None or p_chi >= self.ALPHA))
        return {
            "empty": False, "total": total, "winners": m,
            "overall_mean": overall_mean, "overall_sigma": overall_sigma,
            "winner_mean": winner_mean, "z": z_stat, "p_points": p_points,
            "depts": depts, "chi2": chi2, "df": df, "p_chi": p_chi,
            "pooled": len(pooled_o) != len(observed),
            "mark": "PASS" if passed else "FAIL",
        }

    def mark_randomness(self, employees):
        """Return the automatic randomness mark: 'PASS' or 'FAIL'."""
        info = self._evaluate(employees)
        if info is None or info["empty"]:
            return "FAIL"
        return info["mark"]

    def _fairness_lines(self, employees):
        lines = ["=" * 64, "FAIRNESS REPORT", "=" * 64]
        if not employees:
            lines.append("No employee data available.")
            return lines

        all_positions = sum(len(w) for w in self._results.values())
        info = self._evaluate(employees)
        lines.append(f"Total employees: {info['total'] if info else len(employees)}")
        lines.append(f"Total winning positions: {all_positions}")
        lines.append(f"Unique winners: {info['winners'] if info else 0}")
        if info is None or info["empty"]:
            lines.append("No winners to evaluate.")
            return lines

        # Test 1: Z-test of winners' mean participation points vs overall mean.
        lines.append("")
        lines.append("[1] Mean participation points: Z-test")
        lines.append(f"    Overall mean points  : {info['overall_mean']:.4f}")
        lines.append(f"    Overall std deviation: {info['overall_sigma']:.4f}")
        lines.append(f"    Winners' mean points : {info['winner_mean']:.4f}")
        if info["p_points"] is None:
            lines.append("    p-value: N/A")
        else:
            lines.append(f"    z = {info['z']:.4f}, p-value = {info['p_points']:.4f}")

        # Test 2: Chi-squared test of department winner ratios vs proportions.
        lines.append("")
        lines.append("[2] Department representation: Chi-squared test")
        for dept, obs, share, exp in info["depts"]:
            lines.append(f"    Dept {dept}: winners {obs} ({obs / info['winners'] * 100:.2f}%) | "
                         f"proportion {share * 100:.2f}% | expected {exp:.2f}")
        if info["pooled"]:
            lines.append(f"    Note: departments with expected count < {self.MIN_EXPECTED:g} "
                         f"were pooled into one cell.")
        if info["p_chi"] is None:
            lines.append("    p-value: N/A (fewer than two cells after pooling)")
        else:
            lines.append(f"    chi2 = {info['chi2']:.4f}, df = {info['df']}, "
                         f"p-value = {info['p_chi']:.4f}")

        # Verdict / randomness marking
        lines.append("")
        lines.append(f"Randomness Automatic Mark: [{info['mark']}]")
        if info["mark"] == "PASS":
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
        """Save the report to lottery_result_YYYYMMDD_HHMMSS.txt in the current
        directory and return that filename."""
        content = self.generate_report_content(employees)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self.REPORT_PREFIX}_{stamp}.txt"
        self._file_utils.write_text(filename, content)
        return filename
