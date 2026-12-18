"""Result presentation, fairness verification and report export."""
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stat_tests import chi_square_goodness_of_fit, mean, one_sample_t_test

RESET = "\033[0m"
# Colours by prize rank in draw order: First = red, Second = blue, Third = green.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    def __init__(self):
        self.results = {}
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
        overall_mean = mean([e["score"] for e in employees]) if employees else 0.0
        winner_points = [w["score"] for w in winners]
        winner_mean = mean(winner_points) if winner_points else 0.0

        points_test = None
        if len(winner_points) >= 2:
            t_value, p_value = one_sample_t_test(winner_points, overall_mean)
            points_test = {
                "name": "One-sample t-test",
                "statistic": t_value,
                "p_value": p_value,
                "df": len(winner_points) - 1,
            }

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
                "name": "Chi-square goodness-of-fit test",
                "statistic": statistic,
                "p_value": p_value,
                "df": df,
            }

        p_values = [t["p_value"] for t in (points_test, dept_test) if t is not None]
        reasonable = all(p >= SIGNIFICANCE_LEVEL for p in p_values) if p_values else None
        small_expected = any(r["expected"] < 5 for r in dept_rows) if winners else False
        return {
            "winner_count": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "points_test": points_test,
            "dept_test": dept_test,
            "dept_rows": dept_rows,
            "reasonable": reasonable,
            "small_expected": small_expected,
        }

    @staticmethod
    def _verdict(p_value):
        if p_value >= SIGNIFICANCE_LEVEL:
            return "Consistent with random selection (p >= 0.05)."
        return "Statistically significant deviation detected (p < 0.05)."

    def _render_fairness_report(self, employees):
        m = self._compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Total employees: {len(employees)}",
            f"Unique winners: {m['winner_count']}",
            f"Overall mean participation points: {m['overall_mean']:.2f}",
            f"Winners mean participation points: {m['winner_mean']:.2f}",
        ]
        pt = m["points_test"]
        if pt:
            lines.append(
                f"Test 1 - {pt['name']} (winners' points vs overall mean): "
                f"t = {pt['statistic']:.4f}, df = {pt['df']}, p = {pt['p_value']:.4f}"
            )
            lines.append(f"  -> {self._verdict(pt['p_value'])}")
        else:
            lines.append("Test 1 - skipped: at least 2 winners are required.")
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
                "the chi-square approximation may be less accurate."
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
        if m["reasonable"] is None:
            lines.append("Overall assessment: NOT ASSESSABLE (insufficient data for statistical tests).")
        elif m["reasonable"]:
            lines.append("Overall assessment: REASONABLE - results are consistent with random selection.")
        else:
            lines.append("Overall assessment: NOT REASONABLE - a review of the draw is recommended.")
        return lines
