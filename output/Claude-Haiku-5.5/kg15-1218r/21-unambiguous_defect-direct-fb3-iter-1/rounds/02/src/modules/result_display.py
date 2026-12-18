"""Result presentation, fairness analysis and report generation."""
import sys
from datetime import datetime

from modules.lottery_engine import compute_weights
from utils.file_utils import FileUtils
from utils.stats_utils import mean, population_std, z_test_mean, chi_square_test

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05
LOW_EXPECTED_COUNT = 5
REPORT_PREFIX = "lottery_result"


def _fmt_p(p_value):
    return "<0.0001" if p_value < 0.0001 else f"{p_value:.4f}"


def _dept_of(employee):
    return str(employee.get("employee_id", ""))[:2]


class ResultDisplay:
    """Displays draw results and fairness reports; saves TXT reports."""

    def __init__(self, use_color=True):
        self.use_color = use_color
        self.results = {}
        self.prize_rules = {}
        self.file_utils = FileUtils()

    # ------------------------------------------------------------ data setup
    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def set_prize_rules(self, prizes):
        """Optional: weight rules per prize, used to build fair expectations in the fairness test."""
        self.prize_rules = {p["name"]: p["weight_rule"] for p in prizes}

    # --------------------------------------------------------- result viewing
    def display_results(self):
        """Print winners grouped by prize with colors (First: red, Second: blue, Third: green)."""
        if not self.results:
            print("No draw results available.")
            return
        use_color = self.use_color and sys.stdout.isatty()
        for line in self._render_results(use_color):
            print(line)

    def _render_results(self, use_color):
        lines = []
        for index, (name, winners) in enumerate(self.results.items()):
            header = f"=== {name} ({len(winners)} winner(s)) ==="
            if use_color and index < len(PRIZE_COLORS):
                header = f"{PRIZE_COLORS[index]}{header}{RESET_COLOR}"
            lines.append(header)
            if not winners:
                lines.append("  (no winners drawn)")
            for i, employee in enumerate(winners, 1):
                lines.append(self._format_winner(i, employee))
            lines.append("")
        return lines

    @staticmethod
    def _format_winner(index, employee):
        dept = _dept_of(employee)
        return (f"  {index:>3}. Name: {employee.get('name', '')} | "
                f"ID: {employee.get('employee_id', '')} | "
                f"Dept: {dept} | Points: {employee.get('score', '')} | "
                f"Tenure: {employee.get('tenure', '')} months")

    # ------------------------------------------------------------- fairness
    def _analyze(self, employees):
        if not self.results:
            return None
        employees = list(employees or [])

        records = []  # (prize name, employee)
        for name, winners in self.results.items():
            for employee in winners:
                records.append((name, employee))
        if not records:
            return None

        # Use the employee pool plus any winner's department so no lookup can fail.
        pool = employees if employees else [e for _, e in records]
        total_employees = len(pool)
        total_winners = len(records)
        overall_mean = mean(e["score"] for e in pool)
        overall_std = population_std([e["score"] for e in pool])
        winners_mean = mean(e["score"] for _, e in records)

        depts = sorted({_dept_of(e) for e in pool} | {_dept_of(e) for _, e in records})
        headcount = {d: 0 for d in depts}
        for e in pool:
            headcount[_dept_of(e)] += 1

        observed = {d: 0 for d in depts}
        for _, e in records:
            observed[_dept_of(e)] += 1

        # Expectations under each prize's own weighting rule (A-Res selection probabilities).
        expected_counts = {d: 0.0 for d in depts}
        expected_mean_sum = 0.0
        for name, winners in self.results.items():
            if not winners:
                continue
            rule = self.prize_rules.get(name, "equal")
            weights = compute_weights(pool, rule)
            expected_points = sum(w * e["score"] for w, e in zip(weights, pool))
            quantity = len(winners)
            expected_mean_sum += quantity * expected_points
            dept_probability = {d: 0.0 for d in depts}
            for w, e in zip(weights, pool):
                dept_probability[_dept_of(e)] += w
            for d in depts:
                expected_counts[d] += quantity * dept_probability[d]

        expected_mean = expected_mean_sum / total_winners
        points_test = z_test_mean(winners_mean, expected_mean, overall_std, total_winners)
        chi_test = chi_square_test([observed[d] for d in depts],
                                   [expected_counts[d] for d in depts])

        dept_rows = []
        for d in depts:
            dept_rows.append({
                "dept": d,
                "headcount": headcount[d],
                "share": headcount[d] / total_employees,
                "winners": observed[d],
                "expected": expected_counts[d],
                "win_ratio": observed[d] / total_winners,
            })

        reasonable = ((points_test is None or points_test["p_value"] >= SIGNIFICANCE_LEVEL)
                      and (chi_test is None or chi_test["p_value"] >= SIGNIFICANCE_LEVEL))
        low_expected = any(0 < row["expected"] < LOW_EXPECTED_COUNT for row in dept_rows)

        return {
            "total_employees": total_employees,
            "total_winners": total_winners,
            "overall_mean": overall_mean,
            "overall_std": overall_std,
            "winners_mean": winners_mean,
            "expected_mean": expected_mean,
            "points_test": points_test,
            "dept_rows": dept_rows,
            "chi_test": chi_test,
            "reasonable": reasonable,
            "low_expected": low_expected,
        }

    def _fairness_lines(self, employees):
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]
        analysis = self._analyze(employees)
        if analysis is None:
            lines.append("No winners or employee data available for analysis.")
            return lines

        lines.append(f"Total employees: {analysis['total_employees']}")
        lines.append(f"Total winner entries: {analysis['total_winners']}")
        lines.append("")

        lines.append("1) Participation points: Z-test, winners' mean vs overall mean")
        lines.append(f"   Overall mean points: {analysis['overall_mean']:.2f} "
                     f"(population std: {analysis['overall_std']:.4f})")
        lines.append(f"   Winners' mean points: {analysis['winners_mean']:.2f}")
        lines.append("   Expected winners' mean under configured weighting rules: "
                     f"{analysis['expected_mean']:.2f}")
        zt = analysis["points_test"]
        if zt is None:
            lines.append("   Z-test not applicable (no winners).")
        else:
            lines.append(f"   Z-test: z = {zt['z']:.4f}, n = {zt['n']}, p = {_fmt_p(zt['p_value'])}")
        lines.append("")

        lines.append("2) Department-wise winner ratios vs department proportions (Chi-squared test)")
        lines.append(f"   {'Dept':<6}{'Headcount':>10}{'Share %':>10}{'Winners':>9}"
                     f"{'Expected':>10}{'Win %':>9}")
        for row in analysis["dept_rows"]:
            lines.append(f"   {row['dept']:<6}{row['headcount']:>10}"
                         f"{row['share'] * 100:>9.2f}%{row['winners']:>9}"
                         f"{row['expected']:>10.2f}{row['win_ratio'] * 100:>8.2f}%")
        ct = analysis["chi_test"]
        if ct is None:
            lines.append("   Chi-squared test not applicable (fewer than 2 departments with expected counts).")
        else:
            lines.append("   Chi-squared test: "
                         f"chi2 = {ct['chi2']:.4f}, df = {ct['df']}, p = {_fmt_p(ct['p_value'])}")
        if analysis["low_expected"]:
            lines.append(f"   Note: some expected counts are below {LOW_EXPECTED_COUNT}; "
                         "the chi-squared approximation may be less accurate.")
        lines.append("")

        lines.append("3) Verdict")
        if analysis["reasonable"]:
            lines.append("   Verdict: the result is reasonable (PASS). No statistically significant "
                         f"deviation detected at alpha = {SIGNIFICANCE_LEVEL}.")
        else:
            lines.append("   Verdict: the result is not reasonable (FAIL). Statistically significant "
                         f"deviation detected at alpha = {SIGNIFICANCE_LEVEL}; review recommended.")
        lines.append("   Note: with small numbers of winners, deviations can occur by chance; "
                     "expectations account for each prize's weighting rule.")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------- reporting
    def generate_report_content(self, employees):
        """Full TXT report text: draw results and fairness report."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "DRAW RESULTS",
            "=" * 60,
        ]
        if self.results:
            lines.extend(self._render_results(False))
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as lottery_result_YYYYMMDD_HHMMSS.txt. Returns the file path."""
        content = self.generate_report_content(employees)
        return self.file_utils.save_with_timestamp(REPORT_PREFIX, content)
