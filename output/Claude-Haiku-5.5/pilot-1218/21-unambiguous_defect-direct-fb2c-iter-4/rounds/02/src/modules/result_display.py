"""Result presentation, fairness verification and report generation."""
import math
import statistics
import sys
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.formatting import format_table
from utils.stats_utils import chi_square_test, mean

SIGNIFICANCE_LEVEL = 0.05
RESET_COLOR = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green
REPORT_TITLE = "Cheng Qingdao District 1 Lottery Report"


def z_test_two_sided(sample, mu, sigma):
    """Two-sided one-sample Z-test of the sample mean against mu with known sigma.

    Returns a dict with keys mean, statistic, p_value, or None if the sample is empty.
    """
    n = len(sample)
    if n < 1:
        return None
    sample_mean = sum(sample) / n
    if sigma <= 0:
        if sample_mean == mu:
            z_stat, p_value = 0.0, 1.0
        else:
            z_stat = math.inf if sample_mean > mu else -math.inf
            p_value = 0.0
    else:
        z_stat = (sample_mean - mu) / (sigma / math.sqrt(n))
        p_value = math.erfc(abs(z_stat) / math.sqrt(2.0))
    return {"mean": sample_mean, "statistic": z_stat, "p_value": p_value}


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with per-prize terminal colors."""
        if not self._results:
            print("No draw results available.")
            return
        use_color = sys.stdout.isatty()
        for idx, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[idx] if idx < len(PRIZE_COLORS) else None
            header = f"=== {name} ({len(winners)} winner(s)) ==="
            print(self._colorize(header, color, use_color))
            if not winners:
                print(self._colorize("  No winners (draw terminated or no candidates).",
                                     color, use_color))
            else:
                rows = [
                    [i, w["name"], w["employee_id"], get_department(w["employee_id"]),
                     w["score"], w["tenure"]]
                    for i, w in enumerate(winners, start=1)
                ]
                table = format_table(
                    ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"],
                    rows)
                for line in table.splitlines():
                    print(self._colorize(line, color, use_color))
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        fairness = self.compute_fairness(employees)
        print("\n".join(self._fairness_lines(fairness)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT file."""
        lines = [
            REPORT_TITLE,
            "=" * len(REPORT_TITLE),
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Employee list size: {len(employees)}",
            "",
            "DRAW RESULTS",
            "-" * 60,
        ]
        if not self._results:
            lines.append("No draw results available.")
        for name, winners in self._results.items():
            lines.append(f"Prize: {name} ({len(winners)} winner(s))")
            if winners:
                rows = [
                    [i, w["name"], w["employee_id"], get_department(w["employee_id"]),
                     w["score"], w["tenure"]]
                    for i, w in enumerate(winners, start=1)
                ]
                lines.append(format_table(
                    ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"],
                    rows))
            else:
                lines.append("  No winners (draw terminated or no candidates).")
            lines.append("")
        lines.extend(self._fairness_lines(self.compute_fairness(employees)))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save draw results and fairness report as LotteryResults_YYYYMMDD_HHMMSS.txt.

        Returns the path of the saved file.
        """
        content = self.generate_report_content(employees)
        path = self._file_utils.build_results_path()
        self._file_utils.write_text(path, content)
        return path

    def compute_fairness(self, employees):
        """Compute the fairness statistics for the current results."""
        total = len(employees)
        population_scores = [e["score"] for e in employees]
        population_mean = mean(population_scores) if population_scores else 0.0
        population_sigma = (statistics.pstdev(population_scores)
                            if len(population_scores) > 1 else 0.0)
        winners = self._unique_winners()

        fairness = {
            "population_size": total,
            "population_mean_score": population_mean,
            "population_sigma": population_sigma,
            "winner_count": len(winners),
            "winner_mean_score": None,
            "z_test": None,
            "dept_rows": [],
            "chi_square": None,
            "verdict": "NO WINNERS TO EVALUATE",
            "passed": False,
        }

        dept_total = Counter(get_department(e["employee_id"]) for e in employees)
        dept_won = Counter(get_department(w["employee_id"]) for w in winners)
        for dept in sorted(dept_total):
            count = dept_total[dept]
            share = count / total
            expected = len(winners) * share
            fairness["dept_rows"].append({
                "department": dept,
                "headcount": count,
                "share": share,
                "winners": dept_won.get(dept, 0),
                "expected": expected,
            })

        if not winners:
            return fairness

        win_scores = [w["score"] for w in winners]
        fairness["winner_mean_score"] = mean(win_scores)
        fairness["z_test"] = z_test_two_sided(win_scores, population_mean, population_sigma)

        observed = [row["winners"] for row in fairness["dept_rows"]]
        expected = [row["expected"] for row in fairness["dept_rows"]]
        fairness["chi_square"] = chi_square_test(observed, expected)

        p_values = []
        if fairness["z_test"] is not None:
            p_values.append(fairness["z_test"]["p_value"])
        p_values.append(fairness["chi_square"]["p_value"])
        if all(p >= SIGNIFICANCE_LEVEL for p in p_values):
            fairness["passed"] = True
            fairness["verdict"] = ("PASS - Results look reasonable; randomness check passed "
                                   "(no significant deviation detected)")
        else:
            fairness["verdict"] = ("FAIL - Significant deviation detected; randomness check "
                                   "failed, review recommended")
        return fairness

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    def _fairness_lines(self, fairness):
        alpha = SIGNIFICANCE_LEVEL
        lines = ["FAIRNESS REPORT", "-" * 60]
        lines.append(f"Population size: {fairness['population_size']}")
        lines.append(f"Overall mean participation points: {fairness['population_mean_score']:.2f}")
        lines.append(f"Population standard deviation of points: {fairness['population_sigma']:.4f}")
        lines.append(f"Unique winners: {fairness['winner_count']}")
        if fairness["winner_count"] == 0:
            lines.append("No winners to evaluate.")
            lines.append(f"Randomness Check: {fairness['verdict']}")
            return lines

        lines.append(f"Winners' mean participation points: {fairness['winner_mean_score']:.2f}")
        lines.append("")
        lines.append("Test 1 - Z-test (winners' mean points vs. overall mean, "
                     "known population sigma)")
        z_test = fairness["z_test"]
        if z_test is None:
            lines.append("  Skipped: no winners.")
        else:
            outcome = ("no significant difference" if z_test["p_value"] >= alpha
                       else "significant difference")
            lines.append(f"  z = {z_test['statistic']:.4f}, two-sided p = {z_test['p_value']:.4f}")
            lines.append(f"  Result: {outcome} (alpha = {alpha})")
        lines.append("")
        lines.append("Test 2 - Chi-squared test (department winner counts vs. expected from "
                     "headcount share)")
        rows = [
            [r["department"], r["headcount"], f"{r['share'] * 100:.2f}%",
             r["winners"], f"{r['expected']:.2f}"]
            for r in fairness["dept_rows"]
        ]
        lines.append(format_table(
            ["Department", "Headcount", "Share", "Winners", "Expected winners"], rows))
        chi = fairness["chi_square"]
        outcome = ("no significant difference" if chi["p_value"] >= alpha
                   else "significant difference")
        lines.append(f"  chi-squared = {chi['statistic']:.4f}, df = {chi['df']}, "
                     f"p = {chi['p_value']:.4f}")
        lines.append(f"  Result: {outcome} (alpha = {alpha})")
        if chi["min_expected"] < 5:
            lines.append("  Note: some expected counts are below 5; the test is approximate.")
        lines.append("")
        lines.append(f"Randomness Check: {fairness['verdict']}")
        return lines

    @staticmethod
    def _colorize(text, color, use_color):
        if color and use_color:
            return f"{color}{text}{RESET_COLOR}"
        return text
