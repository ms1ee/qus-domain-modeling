"""Result presentation, fairness reporting and TXT export."""
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, mean, z_test_p_value


class ResultDisplay:
    """Shows draw results grouped by prize, computes fairness report and saves it."""

    ALPHA = 0.05
    RESET_COLOR = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default
    PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color=True):
        for line in self._result_lines(use_color):
            print(line)

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            "=" * 60,
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULTS",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        file_name = self.file_utils.generate_result_file_name()
        path = self.file_utils.build_path(file_name)
        self.file_utils.write_text(path, content)
        return path

    # ----------------------------------------------------------- formatting
    def _result_lines(self, use_color):
        if not self.results:
            return ["No draw results available."]
        lines = []
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = self._color_for(index) if use_color else ""
            reset = self.RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  No winners: insufficient candidates for this prize.")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner)} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} month(s){reset}"
                )
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        stats = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Total employees: {stats['total']}",
            f"Total winning entries: {stats['winner_count']}",
        ]
        if stats["winner_count"] == 0 or stats["total"] == 0:
            lines.append("No winners to evaluate.")
            return lines

        lines.append(
            f"Z-test (participation points): winner mean = {stats['winner_mean']:.4f}, "
            f"overall mean = {stats['overall_mean']:.4f}, z = {stats['z']:.4f}, "
            f"p-value = {stats['z_p']:.4f}"
        )
        lines.append(
            f"Chi-square test (department ratio): chi-square = {stats['chi2']:.4f}, "
            f"df = {stats['df']}, p-value = {stats['chi_p']:.4f}"
        )
        lines.append("Department comparison (observed winners vs expected):")
        for code, info in stats["departments"].items():
            lines.append(
                f"  Dept {code}: observed = {info['observed']}, expected = {info['expected']:.2f}, "
                f"headcount ratio = {info['ratio'] * 100:.2f}%"
            )
        if stats["consistent"]:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05)")
        return lines

    # ------------------------------------------------------------- analysis
    def compute_fairness(self, employees):
        employees = list(employees)
        winners = [w for winners in self.results.values() for w in winners]
        total = len(employees)
        winner_count = len(winners)

        overall_mean = mean(e["score"] for e in employees) if employees else 0.0
        result = {
            "total": total,
            "winner_count": winner_count,
            "overall_mean": overall_mean,
            "winner_mean": 0.0,
            "z": 0.0,
            "z_p": 1.0,
            "chi2": 0.0,
            "df": 0,
            "chi_p": 1.0,
            "departments": {},
            "consistent": False,
        }
        if total == 0 or winner_count == 0:
            return result

        winner_scores = [w["score"] for w in winners]
        z, z_p = z_test_p_value(winner_scores, [e["score"] for e in employees])
        result["winner_mean"] = mean(winner_scores)
        result["z"] = z
        result["z_p"] = z_p

        headcount = {}
        for emp in employees:
            code = self._department(emp)
            headcount[code] = headcount.get(code, 0) + 1
        observed = {}
        for winner in winners:
            code = self._department(winner)
            observed[code] = observed.get(code, 0) + 1
        expected = {code: winner_count * count / total for code, count in headcount.items()}

        chi2, df, chi_p = chi_square_test(observed, expected)
        result["chi2"] = chi2
        result["df"] = df
        result["chi_p"] = chi_p
        result["departments"] = {
            code: {
                "observed": observed.get(code, 0),
                "expected": expected[code],
                "ratio": headcount[code] / total,
            }
            for code in sorted(headcount)
        }
        result["consistent"] = z_p > self.ALPHA and chi_p > self.ALPHA
        return result

    # --------------------------------------------------------------- helpers
    def _color_for(self, index):
        if index < len(self.PRIZE_COLORS):
            return self.PRIZE_COLORS[index]
        return ""

    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]
