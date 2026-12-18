from datetime import datetime
from collections import Counter

from utils.file_utils import FileUtils
from utils.formatting import format_table, enable_ansi_colors
from utils.stats_utils import mean, z_test_mean, chi_square_statistic, chi_square_sf


ALPHA = 0.05
RESULT_HEADERS = ["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


class ResultDisplay:
    # Prize index 0 -> First Prize (red), 1 -> Second Prize (blue), 2 -> Third Prize (green)
    COLORS = {
        0: "\033[31m",
        1: "\033[34m",
        2: "\033[32m",
    }
    RESET = "\033[0m"

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------ display
    def display_results(self):
        enable_ansi_colors()
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for index, (name, winners) in enumerate(self._results.items()):
            color = self.COLORS.get(index, "")
            reset = self.RESET if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  No winners: draw terminated or insufficient candidates.{reset}")
            else:
                for line in format_table(RESULT_HEADERS, self._winner_rows(winners)).splitlines():
                    print(f"{color}{line}{reset}")
            print()

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = FileUtils.build_timestamp_filename("LotteryResults")
        return self._file_utils.write_text(filename, content)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _department_of(employee):
        return employee["employee_id"][:2]

    def _winner_rows(self, winners):
        return [
            [i, w["name"], w["employee_id"], self._department_of(w), w["score"], w["tenure"]]
            for i, w in enumerate(winners, start=1)
        ]

    def _results_lines(self):
        lines = ["=== DRAW RESULTS ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for name, winners in self._results.items():
            lines.append("")
            lines.append(f"--- {name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("No winners: draw terminated or insufficient candidates.")
            else:
                lines.extend(format_table(RESULT_HEADERS, self._winner_rows(winners)).splitlines())
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    @staticmethod
    def _verdict(p_value):
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        lines = ["=" * 64, "FAIRNESS REPORT", "=" * 64]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        # 1. Z-test on participation points
        all_scores = [e["score"] for e in employees]
        win_scores = [w["score"] for w in winners]
        lines.append("")
        lines.append("1. Participation points: prize winners vs overall (Z-test)")
        lines.append(f"   Overall mean points: {mean(all_scores):.4f} (headcount {len(all_scores)})")
        lines.append(f"   Winners mean points: {mean(win_scores):.4f} (winners {len(win_scores)})")
        z_result = z_test_mean(win_scores, all_scores)
        if z_result is None:
            lines.append("   Z-test not applicable (no variance in overall participation points).")
        else:
            z, p_z = z_result
            lines.append(f"   Z = {z:.4f}, p-value = {p_z:.4f}")
            lines.append(f"   Conclusion: {self._verdict(p_z)}")
        lines.append("")

        # 2. Chi-square test on department winner ratios
        total_headcount = len(employees)
        dept_total = Counter(self._department_of(e) for e in employees)
        dept_win = Counter(self._department_of(w) for w in winners)
        n_winners = len(winners)
        departments = sorted(dept_total)

        lines.append("2. Department winner ratios vs headcount proportions (Chi-square test)")
        rows = []
        for d in departments:
            total_d = dept_total[d]
            win_d = dept_win.get(d, 0)
            rows.append([
                d,
                total_d,
                f"{total_d / total_headcount * 100:.2f}%",
                win_d,
                f"{win_d / n_winners * 100:.2f}%",
            ])
        for line in format_table(
            ["Department", "Headcount", "Headcount %", "Winners", "Winner %"], rows
        ).splitlines():
            lines.append(f"   {line}")

        observed = [dept_win.get(d, 0) for d in departments]
        expected = [n_winners * dept_total[d] / total_headcount for d in departments]
        chi2 = chi_square_statistic(observed, expected)
        df = len(departments) - 1
        if df < 1:
            lines.append("   Chi-square test not applicable (only one department).")
        else:
            p_chi = chi_square_sf(chi2, df)
            lines.append(f"   χ² = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
            lines.append(f"   Conclusion: {self._verdict(p_chi)}")
        lines.append("")
        lines.append("=" * 64)
        return lines
