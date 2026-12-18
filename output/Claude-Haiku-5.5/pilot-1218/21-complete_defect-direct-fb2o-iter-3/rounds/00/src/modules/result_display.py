"""Result presentation, fairness verification and report export."""

import math
import os

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    COLOR_CODES = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
    RESET = "\033[0m"
    REPORT_DIR = "reports"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = None

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        if results is None:
            self._results = None
        else:
            self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color=True):
        """Print draw results grouped by prize with colored headings."""
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English. employees: the full list."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the text content of the TXT report file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {self._file_utils.now_text()}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        filename = f"lottery_report_{self._file_utils.timestamp()}.txt"
        path = os.path.join(self.REPORT_DIR, filename)
        return self._file_utils.write_text(path, content)

    def _result_lines(self, use_color):
        if not self._results:
            return ["No draw results available."]

        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and index < len(self.COLOR_CODES):
                color = self.COLOR_CODES[index]
            reset = self.RESET if color else ""

            lines.append(f"{color}--- {prize_name} ({len(winners)}) ---{reset}")
            if not winners:
                lines.append("  (no winners)")
                continue
            lines.append(
                f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}"
                f"{'Points':<8}{'Tenure(m)'}"
            )
            for number, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {number:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                    f"{self._department(emp['employee_id']):<6}{emp['score']:<8}"
                    f"{emp['tenure']}{reset}"
                )
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not self._results:
            lines.append("No draw results available. Fairness report cannot be generated.")
            return lines
        if not employees:
            lines.append("No employees available. Fairness report cannot be generated.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners were drawn. Fairness report cannot be generated.")
            return lines

        lines.append("1. Participation points: winners vs. overall (Z-test)")
        stats = self._z_test(employees, winners)
        if stats is None:
            lines.append("   Not enough data to compute the Z-test (need at least 2 employees).")
        else:
            lines.append(f"   Overall mean points : {stats['overall_mean']:.4f}")
            lines.append(f"   Winners mean points : {stats['winner_mean']:.4f} (n={stats['n']})")
            if stats["z"] is None:
                lines.append("   Standard deviation of points is zero; Z-test is not applicable.")
            else:
                lines.append(f"   Z statistic         : {stats['z']:.4f}")
                lines.append(f"   Two-sided p-value   : {stats['p']:.4f}")
                if stats["p"] < self.SIGNIFICANCE_LEVEL:
                    conclusion = (
                        "Winners' mean points differ significantly from the overall mean "
                        f"(alpha={self.SIGNIFICANCE_LEVEL})."
                    )
                else:
                    conclusion = (
                        "No significant difference between winners' mean points and the "
                        f"overall mean (alpha={self.SIGNIFICANCE_LEVEL})."
                    )
                lines.append(f"   Conclusion          : {conclusion}")

        lines.append("")
        lines.append("2. Department winner ratios vs. department proportions")
        lines.append(
            f"   {'Dept':<6}{'Headcount':<11}{'Headcount %':<13}"
            f"{'Winners':<9}{'Winner %':<11}{'Difference'}"
        )
        headcount = {}
        for emp in employees:
            dept = self._department(emp["employee_id"])
            headcount[dept] = headcount.get(dept, 0) + 1
        winner_count = {}
        for emp in winners:
            dept = self._department(emp["employee_id"])
            winner_count[dept] = winner_count.get(dept, 0) + 1

        total_people = len(employees)
        total_winners = len(winners)
        for dept in sorted(headcount):
            people_share = headcount[dept] / total_people * 100
            won = winner_count.get(dept, 0)
            winner_share = won / total_winners * 100
            lines.append(
                f"   {dept:<6}{headcount[dept]:<11}{people_share:<13.2f}"
                f"{won:<9}{winner_share:<11.2f}{winner_share - people_share:+.2f}"
            )
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    @staticmethod
    def _z_test(employees, winners):
        scores = [e["score"] for e in employees]
        n_all = len(scores)
        if n_all < 2:
            return None
        mean_all = sum(scores) / n_all
        variance = sum((s - mean_all) ** 2 for s in scores) / (n_all - 1)
        std_dev = math.sqrt(variance)

        n = len(winners)
        winner_mean = sum(e["score"] for e in winners) / n
        result = {
            "overall_mean": mean_all,
            "winner_mean": winner_mean,
            "n": n,
            "z": None,
            "p": None,
        }
        if std_dev == 0:
            return result
        z = (winner_mean - mean_all) / (std_dev / math.sqrt(n))
        # Two-sided p-value: P(|Z| > |z|) = erfc(|z| / sqrt(2))
        p = math.erfc(abs(z) / math.sqrt(2))
        result["z"] = z
        result["p"] = p
        return result

    @staticmethod
    def _department(employee_id):
        return str(employee_id)[:2]
