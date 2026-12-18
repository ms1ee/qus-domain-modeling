"""Result presentation and fairness verification."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import one_sample_t_test, chi_square_gof
from modules.employee_manager import EmployeeManager


class ResultDisplay:
    """Displays draw results, computes the fairness report and saves TXT files."""

    COLOR_CODES = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green
    RESET = "\033[0m"
    ALPHA = 0.05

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
        content = self.generate_report_content(employees)
        return FileUtils().save_text(content, "lottery_result")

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

    def compute_fairness(self, employees):
        """Run the statistical tests and return a dictionary of results."""
        total = len(employees)
        analysis = {"total": total, "winners": 0}
        if total == 0:
            return analysis

        overall_mean = sum(e["score"] for e in employees) / total
        winners = self._unique_winners()
        analysis.update({
            "winners": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": None,
            "t_test": None,
            "chi_square": None,
            "dept_rows": [],
        })
        if not winners:
            analysis["verdict_ok"] = True
            analysis["note"] = "No winners were drawn; fairness tests were not performed."
            return analysis

        winner_scores = [w["score"] for w in winners]
        analysis["winner_mean"] = sum(winner_scores) / len(winner_scores)
        if len(winner_scores) >= 2:
            t_value, df, p_value = one_sample_t_test(winner_scores, overall_mean)
            analysis["t_test"] = {"t": t_value, "df": df, "p": p_value}

        dept_total = Counter(EmployeeManager.department_of(e["employee_id"]) for e in employees)
        dept_win = Counter(EmployeeManager.department_of(w["employee_id"]) for w in winners)
        categories = sorted(dept_total)
        expected = [len(winners) * dept_total[d] / total for d in categories]
        observed = [dept_win.get(d, 0) for d in categories]
        stat, df, p_value = chi_square_gof(observed, expected)
        if df is not None:
            analysis["chi_square"] = {"stat": stat, "df": df, "p": p_value}
        analysis["dept_rows"] = [
            (d, dept_total[d], dept_total[d] / total, dept_win.get(d, 0),
             dept_win.get(d, 0) / len(winners))
            for d in categories
        ]
        analysis["small_expected"] = any(e < 5 for e in expected)

        p_values = []
        if analysis["t_test"]:
            p_values.append(analysis["t_test"]["p"])
        if analysis["chi_square"]:
            p_values.append(analysis["chi_square"]["p"])
        analysis["verdict_ok"] = all(p >= self.ALPHA for p in p_values)
        return analysis

    def _format_fairness(self, employees):
        a = self.compute_fairness(employees)
        lines = ["=== Fairness Report ===",
                 f"Total employees: {a['total']}",
                 f"Unique winners: {a['winners']}"]
        if a["winners"] == 0:
            lines.append(a.get("note", "No winners were drawn."))
            return "\n".join(lines)

        lines.append(f"Overall mean participation points: {a['overall_mean']:.2f}")
        lines.append(f"Winners' mean participation points: {a['winner_mean']:.2f}")

        lines.append("")
        lines.append("Test 1 - One-sample t-test (winners' points vs overall mean):")
        if a["t_test"]:
            t = a["t_test"]
            lines.append(f"  t = {t['t']:.4f}, df = {t['df']}, p-value = {t['p']:.4f}")
            lines.append("  Result: " + ("no significant deviation" if t["p"] >= self.ALPHA
                                         else "significant deviation from overall mean"))
        else:
            lines.append("  Not performed (at least 2 winners are required).")

        lines.append("")
        lines.append("Test 2 - Chi-square goodness-of-fit (winner ratio vs department proportion):")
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
        return "\n".join(lines)
