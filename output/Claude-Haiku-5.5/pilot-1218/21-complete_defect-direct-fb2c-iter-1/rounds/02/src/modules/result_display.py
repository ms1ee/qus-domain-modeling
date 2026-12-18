"""Result presentation, fairness verification and report generation."""

import math
from collections import Counter
from statistics import NormalDist, mean, stdev

from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
PRIZE_COLORS = {
    0: "\033[31m",  # First prize: red
    1: "\033[34m",  # Second prize: blue
    2: "\033[32m",  # Third prize: green
}

SIGNIFICANCE_LEVEL = 0.05
RANDOMNESS_CONSISTENT = "Statistically consistent with randomness"
RANDOMNESS_INCONSISTENT = "Not statistically consistent with randomness"


def _gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x) (stdlib only)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))
    # Continued fraction for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_squared_sf(statistic, degrees_of_freedom):
    """Survival function (p-value) of the chi-squared distribution."""
    if degrees_of_freedom <= 0:
        return None
    return _gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)


def randomness_mark(p_value):
    """Automatic marking: p > 0.05 is statistically consistent with randomness."""
    if p_value is None:
        return "Not evaluable"
    if p_value > SIGNIFICANCE_LEVEL:
        return RANDOMNESS_CONSISTENT
    return RANDOMNESS_INCONSISTENT


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    RESULT_FILE_PREFIX = "lottery_result"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict prize name -> list of employee dicts (order preserved)."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    # ------------------------------------------------------------------
    # Draw results display
    # ------------------------------------------------------------------
    def display_results(self):
        """Print winners grouped by prize with per-prize colours."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        print("\n=== 抽奖结果 ===")
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(index, "")
            reset = RESET_COLOR if color else ""
            print(f"{color}--- {prize_name} ---{reset}")
            if not winners:
                print(f"{color}（无中奖者）{reset}")
                continue
            print(f"{color}{self._table_header()}{reset}")
            for row_index, winner in enumerate(winners, start=1):
                print(f"{color}{self._table_row(row_index, winner)}{reset}")
            print()

    @staticmethod
    def _table_header():
        return f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<8}{'积分':<10}{'工龄(月)'}"

    @staticmethod
    def _table_row(index, winner):
        return (
            f"{index:<6}{winner['name']:<12}{winner['employee_id']:<12}"
            f"{winner['employee_id'][:2]:<8}{winner['score']:<10}{winner['tenure']}"
        )

    def _plain_results_text(self):
        lines = []
        if not self._results:
            lines.append("No draw results.")
            return "\n".join(lines)
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} ---")
            if not winners:
                lines.append("(no winners)")
            else:
                lines.append(
                    f"{'No.':<6}{'Name':<12}{'Employee ID':<14}{'Dept':<8}{'Points':<10}{'Tenure(months)'}"
                )
                for index, winner in enumerate(winners, start=1):
                    lines.append(
                        f"{index:<6}{winner['name']:<12}{winner['employee_id']:<14}"
                        f"{winner['employee_id'][:2]:<8}{winner['score']:<10}{winner['tenure']}"
                    )
            lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Fairness analysis
    # ------------------------------------------------------------------
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _compute_fairness(self, employees):
        records = list(employees or [])
        total = len(records)
        scores = [float(employee["score"]) for employee in records]
        overall_mean = mean(scores) if scores else 0.0
        overall_std = stdev(scores) if len(scores) > 1 else 0.0

        winners = self._unique_winners()
        winner_count = len(winners)
        winner_mean = mean(float(w["score"]) for w in winners) if winners else None

        # Z-test: winners' mean points vs. overall mean points.
        z_score = None
        p_value = None
        if winners and total > 0 and overall_std > 0:
            standard_error = overall_std / math.sqrt(winner_count)
            z_score = (winner_mean - overall_mean) / standard_error
            p_value = 2.0 * (1.0 - NormalDist().cdf(abs(z_score)))

        # Department-wise winner ratios vs. department proportions.
        dept_totals = Counter(employee["employee_id"][:2] for employee in records)
        dept_winners = Counter(winner["employee_id"][:2] for winner in winners)
        department_rows = []
        for dept in sorted(set(dept_totals) | set(dept_winners)):
            proportion = dept_totals[dept] / total if total else 0.0
            winner_ratio = dept_winners[dept] / winner_count if winner_count else 0.0
            department_rows.append({
                "department": dept,
                "headcount": dept_totals[dept],
                "proportion": proportion,
                "winners": dept_winners[dept],
                "winner_ratio": winner_ratio,
                "difference": winner_ratio - proportion,
            })

        # Chi-squared goodness-of-fit test: observed department winner counts
        # vs. expected counts (winner_count * department proportion).
        chi2_statistic = None
        chi2_df = None
        chi2_p_value = None
        expected_rows = [row for row in department_rows if row["proportion"] > 0]
        if winner_count > 0 and len(expected_rows) >= 2:
            chi2_statistic = 0.0
            for row in expected_rows:
                expected = winner_count * row["proportion"]
                chi2_statistic += (row["winners"] - expected) ** 2 / expected
            chi2_df = len(expected_rows) - 1
            chi2_p_value = chi_squared_sf(chi2_statistic, chi2_df)

        return {
            "total": total,
            "overall_mean": overall_mean,
            "overall_std": overall_std,
            "winner_count": winner_count,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "departments": department_rows,
            "chi2_statistic": chi2_statistic,
            "chi2_df": chi2_df,
            "chi2_p_value": chi2_p_value,
        }

    def mark_randomness(self, employees):
        """Return automatic marking results for the Z-test and chi-squared test."""
        stats = self._compute_fairness(employees)
        z_mark = randomness_mark(stats["p_value"])
        chi2_mark = randomness_mark(stats["chi2_p_value"])
        evaluated = [p for p in (stats["p_value"], stats["chi2_p_value"]) if p is not None]
        if not evaluated:
            overall = "Not evaluable"
        elif all(p > SIGNIFICANCE_LEVEL for p in evaluated):
            overall = RANDOMNESS_CONSISTENT
        else:
            overall = RANDOMNESS_INCONSISTENT
        return {
            "z_test_p_value": stats["p_value"],
            "z_test_mark": z_mark,
            "chi2_statistic": stats["chi2_statistic"],
            "chi2_p_value": stats["chi2_p_value"],
            "chi2_mark": chi2_mark,
            "overall_mark": overall,
        }

    def _fairness_section_text(self, employees):
        stats = self._compute_fairness(employees)
        marking = self.mark_randomness(employees)
        lines = ["=== Fairness Report ===", ""]
        lines.append(f"Total employees: {stats['total']}")
        lines.append(f"Total unique winners: {stats['winner_count']}")
        lines.append("")
        lines.append("1. Z-test: winners' participation points vs. overall mean")
        lines.append(f"   Overall mean points: {stats['overall_mean']:.4f}")
        lines.append(f"   Overall std deviation: {stats['overall_std']:.4f}")
        if stats["winner_count"] == 0:
            lines.append("   No winners available for the test.")
        else:
            lines.append(f"   Winners' mean points: {stats['winner_mean']:.4f}")
            if stats["z_score"] is None:
                lines.append("   Z-test not computable (zero variance in employee points).")
            else:
                lines.append(f"   Z-score: {stats['z_score']:.4f}")
                lines.append(f"   p-value (two-sided): {stats['p_value']:.4f}")
                lines.append(f"   Marking: {marking['z_test_mark']}")
        lines.append("")
        lines.append("2. Department winner ratio vs. department headcount proportion")
        if not stats["departments"]:
            lines.append("   No department data.")
        else:
            lines.append(
                f"   {'Dept':<8}{'Headcount':<12}{'Proportion':<14}{'Winners':<10}{'Win Ratio':<14}{'Difference'}"
            )
            for row in stats["departments"]:
                lines.append(
                    f"   {row['department']:<8}{row['headcount']:<12}{row['proportion']:<14.2%}"
                    f"{row['winners']:<10}{row['winner_ratio']:<14.2%}{row['difference']:+.2%}"
                )
        lines.append("")
        lines.append("3. Chi-squared test: department winners vs. expected (proportion-based)")
        if stats["chi2_statistic"] is None:
            lines.append("   Chi-squared test not computable (need winners in at least 2 departments).")
        else:
            lines.append(f"   Chi-squared value (χ²): {stats['chi2_statistic']:.4f}")
            lines.append(f"   Degrees of freedom: {stats['chi2_df']}")
            lines.append(f"   p-value: {stats['chi2_p_value']:.4f}")
            lines.append(f"   Marking: {marking['chi2_mark']}")
        lines.append("")
        lines.append(f"Overall randomness marking: {marking['overall_mark']}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print()
        print(self._fairness_section_text(employees))
        print()

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        sections = [
            "Cheng Qingdao District 1 Lottery Report",
            "=" * 60,
            "",
            "=== Draw Results ===",
            "",
            self._plain_results_text(),
            "=" * 60,
            "",
            self._fairness_section_text(employees),
            "",
        ]
        return "\n".join(sections)

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        path = self._file_utils.build_output_path(self.RESULT_FILE_PREFIX)
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(path, content)
