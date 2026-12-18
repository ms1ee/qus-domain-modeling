"""Result presentation, fairness report generation and TXT export."""

import os
from datetime import datetime

from modules.employee_list import department_code
from utils.file_utils import FileUtils
from utils.statistics_utils import mean, z_test_mean, chi_square_test


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them as TXT files."""

    RESULTS_DIR = "results"
    SIGNIFICANCE_LEVEL = 0.05
    CONSISTENT_TEXT = "Statistically consistent with randomness"
    NOT_CONSISTENT_TEXT = "Not statistically consistent with randomness"
    ANSI_CODES = {
        "red": "\033[31m",
        "blue": "\033[34m",
        "green": "\033[32m",
        "default": "",
        "reset": "\033[0m",
    }
    PRIZE_COLORS = {
        "first prize": "red",
        "second prize": "blue",
        "third prize": "green",
    }

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = {
            name: list(winners) for name, winners in (results or {}).items()
        }

    def has_results(self) -> bool:
        return bool(self._results)

    def get_display_color(self, prize_name: str) -> str:
        """Color name for a prize: First=red, Second=blue, Third=green, others=default."""
        return self.PRIZE_COLORS.get(str(prize_name).strip().lower(), "default")

    def display_results(self, use_color: bool = True) -> None:
        """Print the draw results grouped by prize."""
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees) -> str:
        """Return the full TXT content: draw results followed by the fairness report."""
        return self._build_content(employees, datetime.now())

    def save_report(self, employees) -> str:
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = datetime.now()
        content = self._build_content(employees, now)
        path = os.path.join(self.RESULTS_DIR, self._file_utils.build_result_file_name(now))
        return self._file_utils.write_text(path, content)

    def _build_content(self, employees, generated_at) -> str:
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {generated_at:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def _result_lines(self, use_color: bool) -> list:
        if not self._results:
            return ["No draw results available."]
        lines = []
        for prize_name, winners in self._results.items():
            color = self.get_display_color(prize_name)
            group = [f"=== {prize_name} ({len(winners)} winner(s)) ==="]
            if not winners:
                group.append("  No winners (draw terminated or not enough candidates).")
            else:
                group.append(
                    f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
                    f"{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
                )
                for index, winner in enumerate(winners, start=1):
                    group.append(
                        f"{index:<5}{winner['name']:<16}{winner['employee_id']:<14}"
                        f"{department_code(winner['employee_id']):<6}"
                        f"{winner['score']:<8}{winner['tenure']:<10}"
                    )
            if use_color and color != "default":
                prefix = self.ANSI_CODES[color]
                reset = self.ANSI_CODES["reset"]
                group = [f"{prefix}{line}{reset}" for line in group]
            lines.extend(group)
            lines.append("")
        return lines

    def _analyse(self, employees) -> dict:
        employees = list(employees or [])
        winners = [winner for group in self._results.values() for winner in group]
        total = len(employees)

        dept_headcount = {}
        for employee in employees:
            code = department_code(employee["employee_id"])
            dept_headcount[code] = dept_headcount.get(code, 0) + 1
        codes = sorted(dept_headcount)

        winner_dept_counts = {code: 0 for code in codes}
        for winner in winners:
            code = department_code(winner["employee_id"])
            winner_dept_counts[code] = winner_dept_counts.get(code, 0) + 1

        analysis = {
            "total": total,
            "winner_count": len(winners),
            "overall_mean": mean(e["score"] for e in employees),
            "codes": codes,
            "headcount": dept_headcount,
            "winner_counts": winner_dept_counts,
            "winner_mean": None,
            "z": None,
            "p_z": None,
            "chi2": None,
            "df": None,
            "p_chi": None,
        }

        if winners and total:
            winner_scores = [winner["score"] for winner in winners]
            z, p_z = z_test_mean(winner_scores, [e["score"] for e in employees])
            analysis.update({"winner_mean": mean(winner_scores), "z": z, "p_z": p_z})

            expected = [len(winners) * dept_headcount[c] / total for c in codes]
            observed = [winner_dept_counts[c] for c in codes]
            chi2, df, p_chi = chi_square_test(observed, expected)
            analysis.update({"chi2": chi2, "df": df, "p_chi": p_chi})
        return analysis

    def _conclusion(self, p_value: float) -> str:
        return self.CONSISTENT_TEXT if p_value > self.SIGNIFICANCE_LEVEL else self.NOT_CONSISTENT_TEXT

    def _fairness_lines(self, employees) -> list:
        analysis = self._analyse(employees)
        lines = [
            "",
            "==================== Fairness Report ====================",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {analysis['total']}",
            f"Winner entries analysed: {analysis['winner_count']}",
            f"Overall mean participation points: {analysis['overall_mean']:.4f}",
        ]
        if analysis["total"] == 0 or analysis["winner_count"] == 0:
            lines.append("No winners to analyse.")
            lines.append("=========================================================")
            return lines

        p_z = analysis["p_z"]
        lines.extend([
            "",
            "[Z-test: winners' participation points vs. overall mean]",
            f"  Winners' mean points: {analysis['winner_mean']:.4f}",
            f"  z-score: {analysis['z']:.4f}",
            f"  p-value: {p_z:.4f}",
            f"  Conclusion: {self._conclusion(p_z)}",
            "",
            "[Chi-square test: winners' department ratios vs. department proportions]",
            f"  Chi-square value (chi2): {analysis['chi2']:.4f}",
            f"  Degrees of freedom: {analysis['df']}",
            f"  p-value: {analysis['p_chi']:.4f}",
            f"  Conclusion: {self._conclusion(analysis['p_chi'])}",
            "",
            "[Department breakdown]",
            f"  {'Dept':<6}{'Headcount':<12}{'Headcount%':<13}{'Winners':<10}{'Winner%':<10}",
        ])
        total_winners = analysis["winner_count"]
        for code in analysis["codes"]:
            headcount = analysis["headcount"][code]
            winners = analysis["winner_counts"][code]
            lines.append(
                f"  {code:<6}{headcount:<12}{headcount / analysis['total'] * 100:<13.2f}"
                f"{winners:<10}{winners / total_winners * 100:<10.2f}"
            )

        overall_consistent = (
            analysis["p_z"] > self.SIGNIFICANCE_LEVEL
            and analysis["p_chi"] > self.SIGNIFICANCE_LEVEL
        )
        lines.extend([
            "",
            "Overall conclusion: "
            + (self.CONSISTENT_TEXT if overall_consistent else self.NOT_CONSISTENT_TEXT),
            "=========================================================",
        ])
        return lines
