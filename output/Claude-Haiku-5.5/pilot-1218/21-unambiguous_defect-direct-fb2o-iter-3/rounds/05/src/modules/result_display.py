"""Display, fairness reporting and saving of lottery results."""
from datetime import datetime

from modules.employee_manager import get_department
from modules.fairness import analyze_fairness
from utils.file_utils import FileUtils


class ResultDisplay:
    """Presents draw results and fairness reports."""

    RESET = "\033[0m"
    PRIZE_COLORS = {
        "First Prize": "\033[31m",
        "一等奖": "\033[31m",
        "Second Prize": "\033[34m",
        "二等奖": "\033[34m",
        "Third Prize": "\033[32m",
        "三等奖": "\033[32m",
    }
    REPORT_PREFIX = "lottery_result_report"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ #
    # Console display of results
    # ------------------------------------------------------------------ #
    def display_results(self):
        if not self._results:
            print("No draw results available.")
            return
        for prize, winners in self._results.items():
            color = self.PRIZE_COLORS.get(prize, self.RESET)
            print(f"{color}=== {prize} ({len(winners)} winner(s)) ==={self.RESET}")
            if not winners:
                print(f"{color}  (no winners){self.RESET}")
            for idx, w in enumerate(winners, 1):
                print(f"{color}  {idx}. {w['name']} | ID: {w['employee_id']} | "
                      f"Dept: {get_department(w['employee_id'])} | "
                      f"Points: {w['score']} | Tenure: {w['tenure']} months{self.RESET}")

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_section(employees)))

    def generate_report_content(self, employees):
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULT REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_section())
        lines.append("")
        lines.extend(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.generate_filename(self.REPORT_PREFIX)
        self._file_utils.write_text(path, content)
        return path

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    def _results_section(self):
        lines = ["=== DRAW RESULTS ==="]
        if not self._results:
            lines.append("(no draw results)")
            return lines
        for prize, winners in self._results.items():
            lines.append(f"[{prize}] {len(winners)} winner(s)")
            if not winners:
                lines.append("  (no winners)")
            for idx, w in enumerate(winners, 1):
                lines.append(
                    f"  {idx}. Name: {w['name']} | ID: {w['employee_id']} | "
                    f"Dept: {get_department(w['employee_id'])} | "
                    f"Points: {w['score']} | Tenure: {w['tenure']} months"
                )
        return lines

    def _fairness_section(self, employees):
        winners = self._unique_winners()
        analysis = analyze_fairness(employees, winners)
        st = analysis["score_test"]
        dt = analysis["dept_test"]
        alpha = analysis["alpha"]

        lines = [
            "=== FAIRNESS REPORT ===",
            f"Total employees: {analysis['population_n']}",
            f"Unique winners: {analysis['winners_n']}",
            f"Significance level (alpha): {alpha}",
            "",
            "[1] Participation points: mean of prize winners vs overall mean",
            "    Test used: Z-test (two-sided, normal approximation)",
            f"    Overall mean points (population): {st['overall_mean']:.4f}",
        ]
        if st["winner_mean"] is not None:
            lines.append(f"    Mean points of winners: {st['winner_mean']:.4f}")
        if st["winner_sd"] is not None:
            lines.append(f"    Sample standard deviation of winners: {st['winner_sd']:.4f}")
        if st["z"] is not None:
            lines.append(f"    Z-test statistic z = {st['z']:.4f}")
            lines.append(f"    p-value = {st['p']:.4f}")
            lines.append("    Conclusion: " + ("no significant deviation from the overall mean"
                                                 if st["p"] >= alpha
                                                 else "significant deviation from the overall mean"))
        else:
            lines.append("    Conclusion: Z-test not computable (insufficient data)")

        lines.append("")
        lines.append("[2] Department winner ratios vs department proportions")
        lines.append("    Test used: Chi-squared test (goodness of fit, df = departments - 1)")
        if dt["rows"]:
            lines.append(f"    {'Dept':<6} {'Pop':>6} {'Pop %':>8} {'Obs':>6} {'Exp':>8} {'Obs %':>8}")
            for row in dt["rows"]:
                obs_pct = (row["observed"] / analysis["winners_n"] * 100
                           if analysis["winners_n"] else 0.0)
                lines.append(
                    f"    {row['department']:<6} {row['population']:>6} "
                    f"{row['share'] * 100:>7.2f}% {row['observed']:>6} "
                    f"{row['expected']:>8.2f} {obs_pct:>7.2f}%"
                )
        if dt["chi2"] is not None:
            lines.append(f"    Chi-squared statistic = {dt['chi2']:.4f}, df = {dt['df']}")
            lines.append(f"    p-value = {dt['p']:.4f}")
            lines.append("    Conclusion: " + ("no significant deviation from department proportions"
                                                 if dt["p"] >= alpha
                                                 else "significant deviation from department proportions"))
        else:
            lines.append("    Conclusion: Chi-squared test not computable (insufficient data)")

        for note in analysis["notes"]:
            lines.append(f"Note: {note}")

        lines.append("")
        verdict = analysis["verdict"]
        if verdict == "PASS":
            lines.append("Randomness check: PASS - the results look reasonable (marked as reasonable).")
        elif verdict == "FAIL":
            lines.append("Randomness check: FAIL - the results look not reasonable (marked as unreasonable).")
        else:
            lines.append("Randomness check: INCONCLUSIVE - insufficient data to judge reasonableness.")
        return lines
