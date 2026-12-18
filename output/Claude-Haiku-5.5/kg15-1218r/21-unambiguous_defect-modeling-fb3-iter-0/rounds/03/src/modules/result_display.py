"""Result presentation, fairness verification and report export."""
import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stat_tests import chi_square_goodness_of_fit, mean

RESET = "\033[0m"
# Colours by prize rank in draw order: First = red, Second = blue, Third = green.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
SIGNIFICANCE_LEVEL = 0.05


def z_test_mean(sample, population_mean, population_std):
    """Two-sided one-sample Z-test with known population standard deviation.

    Returns (z statistic, two-sided p-value).
    """
    sample = list(sample)
    n = len(sample)
    if n < 1:
        raise ValueError("At least one observation is required for a Z-test.")
    sample_mean = mean(sample)
    if population_std <= 0:
        if sample_mean == population_mean:
            return 0.0, 1.0
        return math.copysign(math.inf, sample_mean - population_mean), 0.0
    z_value = (sample_mean - population_mean) / (population_std / math.sqrt(n))
    p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
    return z_value, min(1.0, max(0.0, p_value))


def population_std(values):
    """Population standard deviation (n denominator)."""
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    def __init__(self):
        self.results = {}
        self.is_reasonable = None
        self.fairness = None
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color=True):
        """Print winners grouped by prize with colours."""
        print("\n".join(self._render_results(use_color)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._render_fairness_report(employees)))

    def generate_report_content(self, employees):
        """Text content of the TXT report (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._render_results(use_color=False))
        lines.append("")
        lines.extend(self._render_fairness_report(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report with a timestamped name. Returns the file path."""
        content = self.generate_report_content(employees)
        file_name = FileUtils.timestamped_file_name("lottery_report", "txt")
        return self._file_utils.write_text(file_name, content)

    # ----- results -----

    def _render_results(self, use_color):
        if not self.results:
            return ["No draw results available. Please run a lottery first."]
        lines = ["=== Lottery Results ==="]
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if (use_color and position < len(PRIZE_COLORS)) else ""
            reset = RESET if color else ""
            group = [f"--- {prize_name} ({len(winners)} winner(s)) ---"]
            if not winners:
                group.append("  No winners.")
            else:
                group.append(
                    f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<8}"
                    f"{'Points':<8}{'Tenure(m)':<10}"
                )
                for index, emp in enumerate(winners, start=1):
                    group.append(
                        f"  {index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                        f"{self._department(emp):<8}{emp['score']:<8}{emp['tenure']:<10}"
                    )
            lines.extend(f"{color}{row}{reset}" for row in group)
            lines.append("")
        return lines

    # ----- fairness -----

    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        total = len(employees)
        all_points = [e["score"] for e in employees]
        overall_mean = mean(all_points) if employees else 0.0
        overall_std = population_std(all_points) if employees else 0.0
        winner_points = [w["score"] for w in winners]
        winner_mean = mean(winner_points) if winner_points else 0.0

        tests = []
        points_test = None
        if winner_points:
            z_value, p_value = z_test_mean(winner_points, overall_mean, overall_std)
            points_test = {
                "name": "Z-test (known population standard deviation)",
                "test_name": "Z-test",
                "statistic": z_value,
                "p_value": p_value,
                "df": None,
            }
            tests.append(points_test)

        headcount = Counter(self._department(e) for e in employees)
        winners_by_dept = Counter(self._department(w) for w in winners)
        dept_rows = []
        for code in sorted(headcount):
            share = headcount[code] / total if total else 0.0
            expected = share * len(winners)
            won = winners_by_dept.get(code, 0)
            dept_rows.append({
                "code": code,
                "headcount": headcount[code],
                "share": share,
                "winners": won,
                "expected": expected,
                "win_ratio": won / len(winners) if winners else 0.0,
            })

        dept_test = None
        if winners and len(dept_rows) >= 2:
            observed = [r["winners"] for r in dept_rows]
            expected = [r["expected"] for r in dept_rows]
            statistic, p_value, df = chi_square_goodness_of_fit(observed, expected)
            dept_test = {
                "name": "Chi-squared goodness-of-fit test",
                "test_name": "Chi-squared goodness-of-fit test",
                "statistic": statistic,
                "p_value": p_value,
                "df": df,
            }
            tests.append(dept_test)

        p_values = [t["p_value"] for t in tests]
        reasonable = all(p >= SIGNIFICANCE_LEVEL for p in p_values) if p_values else None
        self.is_reasonable = reasonable
        small_expected = any(r["expected"] < 5 for r in dept_rows) if winners else False
        result = {
            "generated_at": datetime.now(),
            "winner_count": len(winners),
            "winner_mean_points": winner_mean,
            "overall_mean_points": overall_mean,
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "tests": tests,
            "points_test": points_test,
            "dept_test": dept_test,
            "dept_rows": dept_rows,
            "is_reasonable": reasonable,
            "reasonable": reasonable,
            "small_expected": small_expected,
        }
        self.fairness = result
        return result

    @staticmethod
    def _verdict(p_value):
        if p_value >= SIGNIFICANCE_LEVEL:
            return "Consistent with random selection (p >= 0.05)."
        return "Statistically significant deviation detected (p < 0.05)."

    def _render_fairness_report(self, employees):
        m = self._compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {m['generated_at']:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            f"Unique winners: {m['winner_count']}",
            f"Overall mean participation points: {m['overall_mean_points']:.2f}",
            f"Winners mean participation points: {m['winner_mean_points']:.2f}",
        ]
        pt = m["points_test"]
        if pt:
            lines.append(
                f"Test 1 - {pt['name']} (winners' points vs overall mean): "
                f"z = {pt['statistic']:.4f}, p = {pt['p_value']:.4f}"
            )
            lines.append(f"  -> {self._verdict(pt['p_value'])}")
        else:
            lines.append("Test 1 - skipped: no winners.")
        dt = m["dept_test"]
        if dt:
            lines.append(
                f"Test 2 - {dt['name']} (department winner counts vs headcount proportion): "
                f"chi2 = {dt['statistic']:.4f}, df = {dt['df']}, p = {dt['p_value']:.4f}"
            )
            lines.append(f"  -> {self._verdict(dt['p_value'])}")
        else:
            lines.append("Test 2 - skipped: insufficient winners or departments.")
        if m["small_expected"]:
            lines.append(
                "Note: some expected department counts are below 5; "
                "the chi-squared approximation may be less accurate."
            )
        lines.append("Department breakdown:")
        lines.append(
            f"  {'Dept':<8}{'Headcount':<11}{'Share %':<10}{'Winners':<9}"
            f"{'Win ratio %':<13}{'Expected':<10}"
        )
        for row in m["dept_rows"]:
            lines.append(
                f"  {row['code']:<8}{row['headcount']:<11}{row['share'] * 100:<10.2f}"
                f"{row['winners']:<9}{row['win_ratio'] * 100:<13.2f}{row['expected']:<10.2f}"
            )
        if m["is_reasonable"] is None:
            lines.append("Randomness check: NOT ASSESSABLE (insufficient data for statistical tests).")
            lines.append("Overall assessment: NOT ASSESSABLE (insufficient data for statistical tests).")
        elif m["is_reasonable"]:
            lines.append("Randomness check: PASSED (result marked as reasonable).")
            lines.append("Overall assessment: REASONABLE - results are consistent with random selection.")
        else:
            lines.append("Randomness check: FAILED (result marked as not reasonable).")
            lines.append("Overall assessment: NOT REASONABLE - a review of the draw is recommended.")
        return lines
