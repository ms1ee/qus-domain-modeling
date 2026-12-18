"""Result presentation and fairness verification."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import chi_square_gof
from modules.employee_manager import EmployeeManager


class ResultDisplay:
    """Displays draw results, computes the fairness report and saves TXT files."""

    COLOR_CODES = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green
    RESET = "\033[0m"
    ALPHA = 0.05
    RESULT_PREFIX = "lottery_result"
    PASS_MARK = "PASS"
    FAIL_MARK = "FAIL"

    def __init__(self):
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self):
        print(self._format_results(color=True))

    def display_fairness_report(self, employees):
        print(self._format_fairness(employees))

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery - Draw Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            self._format_results(color=False),
            "",
            self._format_fairness(employees),
        ]
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        timestamp = datetime.now()
        content = self.generate_report_content(employees)
        return FileUtils().save_text(content, self.RESULT_PREFIX, timestamp=timestamp)

    def mark_randomness(self, employees):
        """Automatic randomness marking: returns 'PASS' or 'FAIL'."""
        return self.compute_fairness(employees)["randomness_mark"]

    # ----- results -----

    def _format_results(self, color):
        if not self._results:
            return "No draw results available."
        header = (f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
                  f"{'Dept':<8}{'Points':<9}{'Tenure(m)':<10}")
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            code = self.COLOR_CODES.get(position, "") if color else ""
            reset = self.RESET if code else ""
            lines.append(f"{code}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{code}  (no winners){reset}")
            else:
                lines.append(f"{code}{header}{reset}")
                for index, emp in enumerate(winners, start=1):
                    dept = EmployeeManager.department_of(emp["employee_id"])
                    lines.append(
                        f"{code}{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                        f"{dept:<8}{emp['score']:<9}{emp['tenure']:<10}{reset}"
                    )
            lines.append("")
        return "\n".join(lines).rstrip()

    # ----- fairness -----

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    @staticmethod
    def z_test_mean(sample_mean, population_mean, population_std, n):
        """Two-sided one-sample Z-test. Returns (z, p_value)."""
        if n <= 0:
            return None, None
        if population_std == 0:
            if sample_mean == population_mean:
                return 0.0, 1.0
            return math.copysign(math.inf, sample_mean - population_mean), 0.0
        z = (sample_mean - population_mean) / (population_std / math.sqrt(n))
        p_value = math.erfc(abs(z) / math.sqrt(2.0))
        return z, p_value

    def compute_fairness(self, employees):
        """Run the Z-test (mean points) and Chi-squared test (department ratios)."""
        total = len(employees)
        analysis = {"total": total, "winners": 0, "z_test": None, "chi_square": None,
                    "dept_rows": [], "small_expected": False}
        if total == 0:
            analysis["randomness_mark"] = self.PASS_MARK
            analysis["verdict_ok"] = True
            analysis["note"] = "No employees loaded."
            return analysis

        scores = [e["score"] for e in employees]
        overall_mean = sum(scores) / total
        population_std = math.sqrt(sum((s - overall_mean) ** 2 for s in scores) / total)
        winners = self._unique_winners()
        analysis["winners"] = len(winners)
        analysis["overall_mean"] = overall_mean
        analysis["population_std"] = population_std
        analysis["winner_mean"] = None

        if not winners:
            analysis["randomness_mark"] = self.PASS_MARK
            analysis["verdict_ok"] = True
            analysis["note"] = "No winners were drawn; fairness tests were not performed."
            return analysis

        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        analysis["winner_mean"] = winner_mean
        z, p_z = self.z_test_mean(winner_mean, overall_mean, population_std, len(winner_scores))
        analysis["z_test"] = {"z": z, "p": p_z, "n": len(winner_scores)}

        dept_total = Counter(EmployeeManager.department_of(e["employee_id"]) for e in employees)
        dept_win = Counter(EmployeeManager.department_of(w["employee_id"]) for w in winners)
        categories = sorted(dept_total)
        expected = [len(winners) * dept_total[d] / total for d in categories]
        observed = [dept_win.get(d, 0) for d in categories]
        stat, df, p_chi = chi_square_gof(observed, expected)
        if df is not None:
            analysis["chi_square"] = {"stat": stat, "df": df, "p": p_chi}
        analysis["small_expected"] = any(e < 5 for e in expected)
        analysis["dept_rows"] = [
            (d, dept_total[d], dept_total[d] / total, dept_win.get(d, 0),
             dept_win.get(d, 0) / len(winners))
            for d in categories
        ]

        p_values = [p for p in (p_z, p_chi if df is not None else None) if p is not None]
        passed = all(p >= self.ALPHA for p in p_values)
        analysis["verdict_ok"] = passed
        analysis["randomness_mark"] = self.PASS_MARK if passed else self.FAIL_MARK
        return analysis

    def _format_fairness(self, employees):
        a = self.compute_fairness(employees)
        lines = ["=== Fairness Report ===",
                 f"Total employees: {a['total']}",
                 f"Unique winners: {a['winners']}"]
        if a["winners"] == 0:
            lines.append(a.get("note", "No winners were drawn."))
            lines.append(self._mark_line(a["randomness_mark"]))
            return "\n".join(lines)

        lines.append(f"Overall mean participation points: {a['overall_mean']:.2f}")
        lines.append(f"Winners' mean participation points: {a['winner_mean']:.2f}")

        lines.append("")
        lines.append("Test 1 - Z-test (winners' mean points vs overall mean):")
        z = a["z_test"]
        lines.append(f"  Population std = {a['population_std']:.4f}, n = {z['n']}")
        lines.append(f"  z = {z['z']:.4f}, two-sided p-value = {z['p']:.4f}")
        lines.append("  Result: " + ("no significant deviation" if z["p"] >= self.ALPHA
                                     else "significant deviation from overall mean"))

        lines.append("")
        lines.append("Test 2 - Chi-squared test (winner ratio vs department proportion):")
        if a["chi_square"]:
            c = a["chi_square"]
            lines.append(f"  chi2 = {c['stat']:.4f}, df = {c['df']}, p-value = {c['p']:.4f}")
            lines.append("  Result: " + ("no significant deviation" if c["p"] >= self.ALPHA
                                         else "significant deviation from department proportions"))
            if a.get("small_expected"):
                lines.append("  Note: some expected counts are below 5; the test is approximate.")
            lines.append(f"  {'Dept':<8}{'Headcount':<12}{'Share':<10}{'Winners':<10}{'Win ratio':<10}")
            for dept, count, share, wins, win_ratio in a["dept_rows"]:
                lines.append(f"  {dept:<8}{count:<12}{share:<10.2%}{wins:<10}{win_ratio:<10.2%}")
        else:
            lines.append("  Not performed (at least 2 departments are required).")

        lines.append("")
        lines.append("Note: prizes weighted by points or tenure intentionally favour higher-scoring")
        lines.append("or longer-serving employees, so deviations are expected for those prizes.")
        lines.append("")
        verdict = "REASONABLE - results appear statistically consistent." if a["verdict_ok"] \
            else "NEEDS REVIEW - a statistically significant deviation was detected."
        lines.append(f"Verdict: {verdict}")
        lines.append(self._mark_line(a["randomness_mark"]))
        return "\n".join(lines)

    @classmethod
    def _mark_line(cls, mark):
        if mark == cls.PASS_MARK:
            return "Randomness Automatic Marking: PASS (results are statistically random)"
        return "Randomness Automatic Marking: FAIL (results are not statistically random)"
