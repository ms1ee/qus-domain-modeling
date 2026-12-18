"""Result presentation, fairness analysis and TXT export."""

import os
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, mean, one_sample_t_test


ALPHA = 0.05
RESET_COLOR = "\033[0m"
PRIZE_COLORS = [
    "\033[31m",  # first prize: red
    "\033[34m",  # second prize: blue
    "\033[32m",  # third prize: green
]
DEFAULT_OUTPUT_DIR = "lottery_reports"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self, file_utils=None, output_dir=DEFAULT_OUTPUT_DIR):
        self.results = {}
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.output_dir = output_dir

    # ------------------------------------------------------------- results
    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    def _unique_winners(self):
        seen = set()
        winners = []
        for group in self.results.values():
            for emp in group:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    winners.append(emp)
        return winners

    @staticmethod
    def _format_winner_line(index, emp):
        dept = str(emp["employee_id"])[:2]
        return (
            f"{index:>3}. {emp['name']:<12} ID: {emp['employee_id']:<10} "
            f"Dept: {dept:<3} Points: {emp['score']:>6} "
            f"Tenure: {emp['tenure']:>4} months"
        )

    def _result_lines(self, use_color):
        if not self.results:
            return ["No draw results available."]
        lines = []
        for position, (prize, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if (use_color and position < len(PRIZE_COLORS)) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners: not enough candidates, draw terminated)")
            for idx, emp in enumerate(winners, start=1):
                lines.append(f"{color}{self._format_winner_line(idx, emp)}{reset}")
            lines.append("")
        return lines

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        print("\n".join(self._result_lines(use_color=True)))

    # ------------------------------------------------------------ fairness
    def _analyze_fairness(self, employees):
        analysis = {
            "winners": 0,
            "winner_mean": None,
            "overall_mean": None,
            "points_test": None,
            "dept_test": None,
            "dept_rows": [],
            "conclusion": "INCONCLUSIVE",
            "note": None,
        }
        if not employees:
            analysis["note"] = "No employee data available."
            return analysis

        overall_mean = mean(e["score"] for e in employees)
        analysis["overall_mean"] = overall_mean

        winners = self._unique_winners()
        analysis["winners"] = len(winners)
        if not winners:
            analysis["note"] = "No winners to evaluate. Run the lottery first."
            return analysis

        winner_scores = [w["score"] for w in winners]
        winner_mean = mean(winner_scores)
        analysis["winner_mean"] = winner_mean

        t_stat, p_value, df = one_sample_t_test(winner_scores, overall_mean)
        if p_value is not None:
            analysis["points_test"] = {
                "name": "One-sample t-test (two-sided) on winners' points vs overall mean",
                "statistic": t_stat,
                "p_value": p_value,
                "df": df,
                "passed": p_value >= ALPHA,
            }

        headcount = {}
        for emp in employees:
            dept = str(emp["employee_id"])[:2]
            headcount[dept] = headcount.get(dept, 0) + 1
        winner_counts = {}
        for emp in winners:
            dept = str(emp["employee_id"])[:2]
            winner_counts[dept] = winner_counts.get(dept, 0) + 1

        total_emp = len(employees)
        total_win = len(winners)
        chi2 = 0.0
        small_expected = False
        for dept in sorted(headcount):
            proportion = headcount[dept] / total_emp
            expected = total_win * proportion
            observed = winner_counts.get(dept, 0)
            analysis["dept_rows"].append({
                "code": dept,
                "headcount": headcount[dept],
                "proportion": proportion,
                "winners": observed,
                "winner_ratio": observed / total_win,
            })
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            if expected < 5:
                small_expected = True

        df_chi = len(headcount) - 1
        if df_chi >= 1:
            p_chi = chi_square_sf(chi2, df_chi)
            analysis["dept_test"] = {
                "name": "Chi-square goodness-of-fit (winner ratios vs department proportions)",
                "statistic": chi2,
                "p_value": p_chi,
                "df": df_chi,
                "passed": p_chi >= ALPHA,
                "small_expected": small_expected,
            }

        tests = [t for t in (analysis["points_test"], analysis["dept_test"]) if t]
        if tests:
            analysis["conclusion"] = (
                "REASONABLE" if all(t["passed"] for t in tests) else "NOT REASONABLE"
            )
        return analysis

    def _fairness_lines(self, employees):
        analysis = self._analyze_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            f"Unique winners : {analysis['winners']}",
            f"Significance level (alpha): {ALPHA}",
        ]
        if analysis["note"]:
            lines.append(analysis["note"])
            return lines

        lines.append("")
        lines.append("[1] Participation points: winners vs overall")
        lines.append(f"  Winners' mean points: {analysis['winner_mean']:.2f}")
        lines.append(f"  Overall mean points : {analysis['overall_mean']:.2f}")
        pt = analysis["points_test"]
        if pt:
            lines.append(f"  Test     : {pt['name']}")
            lines.append(f"  t = {pt['statistic']:.4f}, df = {pt['df']}, p = {pt['p_value']:.4f}")
            lines.append(
                "  Result   : " + ("no significant difference (passed)"
                                    if pt["passed"] else "significant difference (failed)")
            )
        else:
            lines.append("  Test     : not computed (fewer than 2 winners)")

        lines.append("")
        lines.append("[2] Department representation: winner ratio vs headcount proportion")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}")
        for row in analysis["dept_rows"]:
            lines.append(
                f"  {row['code']:<6}{row['headcount']:>10}{row['proportion'] * 100:>11.2f}%"
                f"{row['winners']:>9}{row['winner_ratio'] * 100:>10.2f}%"
            )
        dt = analysis["dept_test"]
        if dt:
            lines.append(f"  Test     : {dt['name']}")
            lines.append(f"  chi2 = {dt['statistic']:.4f}, df = {dt['df']}, p = {dt['p_value']:.4f}")
            if dt["small_expected"]:
                lines.append("  Note     : some expected counts are below 5; chi-square is approximate.")
            lines.append(
                "  Result   : " + ("representation consistent with headcount (passed)"
                                    if dt["passed"] else "representation deviates from headcount (failed)")
            )
        else:
            lines.append("  Test     : not computed (fewer than 2 departments)")

        lines.append("")
        lines.append(f"Overall conclusion: {analysis['conclusion']}")
        if analysis["conclusion"] == "REASONABLE":
            lines.append("The lottery results look statistically reasonable.")
        elif analysis["conclusion"] == "NOT REASONABLE":
            lines.append("The lottery results deviate significantly from expectations; review carefully.")
        else:
            lines.append("Insufficient data to reach a conclusion.")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # -------------------------------------------------------------- export
    def generate_report_content(self, employees):
        """Text content for the TXT report (no color codes)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        filename = self.file_utils.timestamped_name("lottery_report", "txt")
        path = self.file_utils.join(self.output_dir, filename)
        saved = self.file_utils.write_text(path, content)
        return os.path.abspath(saved)
