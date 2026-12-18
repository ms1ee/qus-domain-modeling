"""Result presentation, fairness report and TXT export."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import mean, z_test_mean, chi_square_test


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them as TXT."""

    RESET_COLOR = "\033[0m"
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # First red, Second blue, Third green
    SIGNIFICANCE_LEVEL = 0.05
    CONSISTENT_TEXT = "Statistically consistent with randomness"
    INCONSISTENT_TEXT = "Not statistically consistent with randomness"

    def __init__(self):
        self._file_utils = FileUtils()
        self._results = {}
        self._drawn_at = None

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}
        self._drawn_at = datetime.now()

    def has_results(self):
        return bool(self._results)

    def display_results(self, use_color=True):
        print("\n".join(self._result_lines(use_color)))

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        generated = self._drawn_at if self._drawn_at is not None else datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {generated.strftime('%Y-%m-%d %H:%M:%S')}",
            "Algorithm: A-Res weighted random sampling",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        file_name = self._file_utils.generate_result_file_name(datetime.now())
        content = self.generate_report_content(employees)
        return self._file_utils.write_text_file(file_name, content)

    # ----- helpers -----

    @staticmethod
    def _department_of(employee):
        return str(employee["employee_id"])[:2]

    def _all_winners(self):
        return [winner for winners in self._results.values() for winner in winners]

    def _result_lines(self, use_color):
        if not self._results:
            return ["No draw results available. Please run a draw first."]

        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            has_color = use_color and position < len(self.PRIZE_COLORS)
            color = self.PRIZE_COLORS[position] if has_color else ""
            reset = self.RESET_COLOR if color else ""

            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index:>3}. Name: {employee['name']} | "
                    f"ID: {employee['employee_id']} | "
                    f"Dept: {self._department_of(employee)} | "
                    f"Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def _verdict(self, p_value):
        if p_value > self.SIGNIFICANCE_LEVEL:
            return self.CONSISTENT_TEXT
        return self.INCONSISTENT_TEXT

    @staticmethod
    def _format_p(p_value):
        if p_value < 0.0001:
            return "<0.0001"
        return f"{p_value:.4f}"

    def _fairness_lines(self, employees):
        employees = list(employees)
        lines = ["=== Fairness Report ==="]

        if not self._results:
            lines.append("No draw results available. Fairness report cannot be generated.")
            return lines

        winners = self._all_winners()
        lines.append(f"Total participants: {len(employees)}")
        lines.append(f"Total winning entries: {len(winners)}")

        if not employees or not winners:
            lines.append("No winners were drawn; fairness tests are not applicable.")
            return lines

        # 1. Z-test on participation points
        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z_value, z_p = z_test_mean(winner_scores, population_scores)

        lines.append("")
        lines.append("1. Z-test: participation points of winners vs. overall mean")
        lines.append(f"   Winners' mean points : {mean(winner_scores):.4f}")
        lines.append(f"   Overall mean points  : {mean(population_scores):.4f}")
        lines.append(f"   Z statistic          : {z_value:.4f}")
        lines.append(f"   p-value              : {self._format_p(z_p)}")
        lines.append(f"   Conclusion           : {self._verdict(z_p)}")

        # 2. Chi-square test on department ratios
        total_people = len(employees)
        headcount = Counter(self._department_of(e) for e in employees)
        won = Counter(self._department_of(w) for w in winners)
        codes = sorted(headcount)
        observed = [won.get(code, 0) for code in codes]
        expected = [len(winners) * headcount[code] / total_people for code in codes]
        chi2_value, chi_p, df = chi_square_test(observed, expected)

        lines.append("")
        lines.append("2. Chi-square test: department winner ratios vs. department proportions")
        lines.append("   Dept | Headcount | Headcount % | Winners | Expected winners")
        for code, obs, exp in zip(codes, observed, expected):
            ratio = headcount[code] / total_people * 100
            lines.append(
                f"   {code:<4} | {headcount[code]:>9} | {ratio:>10.2f}% | "
                f"{obs:>7} | {exp:>16.2f}"
            )
        lines.append(f"   Chi-square value     : {chi2_value:.4f}")
        lines.append(f"   Degrees of freedom   : {df}")
        lines.append(f"   p-value              : {self._format_p(chi_p)}")
        lines.append(f"   Conclusion           : {self._verdict(chi_p)}")

        lines.append("")
        lines.append(f"Overall conclusion: {self._verdict(min(z_p, chi_p))}")
        return lines
