"""Result presentation, fairness analysis and TXT report export."""

import datetime
from collections import Counter

from utils import stats_utils
from utils.file_utils import FileUtils


SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports; saves them as TXT files."""

    RESET = "\033[0m"
    COLOR_CODES = {
        "red": "\033[91m",
        "blue": "\033[94m",
        "green": "\033[92m",
        "default": "",
    }
    PRIZE_COLORS = ("red", "blue", "green")

    def __init__(self):
        self._results = None
        self._file_utils = FileUtils()

    # ----- results -------------------------------------------------------
    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    def show_results(self):
        """Print the draw results grouped by prize, with colours per prize."""
        print("\n".join(self._result_lines(colored=True)))

    def _display_color(self, index):
        return self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else "default"

    def _colorize(self, text, color):
        code = self.COLOR_CODES.get(color, "")
        return f"{code}{text}{self.RESET}" if code else text

    @staticmethod
    def _dept(employee):
        return employee["employee_id"][:2]

    def _winner_table(self, winners):
        lines = [f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"]
        for index, emp in enumerate(winners, start=1):
            lines.append(
                f"{index:<5}{emp['name']:<12}{emp['employee_id']:<14}{self._dept(emp):<6}"
                f"{emp['score']:>8}{emp['tenure']:>11}"
            )
        return lines

    def _result_lines(self, colored):
        if self._results is None:
            return ["No draw results available."]
        lines = ["==== Draw Results ===="]
        for index, (prize, winners) in enumerate(self._results.items()):
            color = self._display_color(index)
            header = f"--- {prize} ({len(winners)} winner(s)) ---"
            lines.append(self._colorize(header, color) if colored else header)
            if not winners:
                lines.append("  (no winners)")
            else:
                for row in self._winner_table(winners):
                    lines.append(self._colorize(row, color) if colored else row)
            lines.append("")
        return lines

    # ----- fairness ------------------------------------------------------
    @staticmethod
    def _unique_winners(results):
        seen = {}
        for winners in results.values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())

    def _analyze(self, employees):
        winners = self._unique_winners(self._results or {})
        analysis = {
            "winner_count": len(winners),
            "tests": [],
            "notes": [],
            "reasonable": None,
        }
        if not winners or not employees:
            analysis["notes"].append("No winners available for fairness analysis.")
            return analysis

        # Test 1: winners' participation points vs overall mean (one-sample t-test).
        population_mean = stats_utils.mean([e["score"] for e in employees])
        winner_points = [w["score"] for w in winners]
        if len(winner_points) >= 2:
            t_value, df, p_value = stats_utils.t_test_one_sample(winner_points, population_mean)
            analysis["tests"].append({
                "kind": "t-test",
                "name": "One-sample t-test: winners' participation points vs overall mean",
                "statistic": t_value,
                "df": df,
                "p_value": p_value,
                "winner_mean": stats_utils.mean(winner_points),
                "population_mean": population_mean,
                "passed": p_value > SIGNIFICANCE_LEVEL,
            })
        else:
            analysis["notes"].append("Too few winners for the points t-test (need at least 2).")

        # Test 2: department winner ratios vs department proportions (chi-square GOF).
        total = len(employees)
        headcount = Counter(self._dept(e) for e in employees)
        wins = Counter(self._dept(w) for w in winners)
        codes = sorted(headcount)
        if len(codes) >= 2:
            observed = [wins.get(code, 0) for code in codes]
            expected = [len(winners) * headcount[code] / total for code in codes]
            chi_square, df, p_value = stats_utils.chi_square_gof(observed, expected)
            rows = [
                {
                    "code": code,
                    "observed": obs,
                    "expected": exp,
                    "proportion": headcount[code] / total,
                }
                for code, obs, exp in zip(codes, observed, expected)
            ]
            analysis["tests"].append({
                "kind": "chi-square",
                "name": "Chi-square goodness-of-fit: department winner ratio vs department proportion",
                "statistic": chi_square,
                "df": df,
                "p_value": p_value,
                "rows": rows,
                "passed": p_value > SIGNIFICANCE_LEVEL,
            })
            if min(expected) < 5:
                analysis["notes"].append(
                    "Some expected department counts are below 5; the chi-square approximation is approximate."
                )
        else:
            analysis["notes"].append("Only one department present; department test skipped.")

        if analysis["tests"]:
            analysis["reasonable"] = all(test["passed"] for test in analysis["tests"])
        return analysis

    def _fairness_lines(self, employees):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        analysis = self._analyze(employees)
        lines = [
            "==== Fairness Report ====",
            f"Generated at: {now}",
            f"Population size: {len(employees)}",
            f"Unique winners: {analysis['winner_count']}",
            "",
        ]
        if self._results is None:
            lines.append("No draw results available for fairness analysis.")
            return lines

        for test in analysis["tests"]:
            lines.append(test["name"])
            if test["kind"] == "t-test":
                lines.append(
                    f"  Winners' mean points: {test['winner_mean']:.4f} | "
                    f"Overall mean points: {test['population_mean']:.4f}"
                )
            else:
                lines.append(f"  {'Dept':<8}{'Winners':>9}{'Expected':>11}{'Proportion':>12}")
                for row in test["rows"]:
                    lines.append(
                        f"  {row['code']:<8}{row['observed']:>9}{row['expected']:>11.2f}"
                        f"{row['proportion'] * 100:>11.2f}%"
                    )
            lines.append(
                f"  statistic = {test['statistic']:.4f}, df = {test['df']}, p-value = {test['p_value']:.4f}"
            )
            verdict = "no significant deviation" if test["passed"] else "significant deviation"
            lines.append(f"  Verdict (alpha = {SIGNIFICANCE_LEVEL}): {verdict}")
            lines.append("")

        for note in analysis["notes"]:
            lines.append(f"Note: {note}")

        if analysis["reasonable"] is None:
            lines.append("Conclusion: INSUFFICIENT DATA - fairness could not be verified.")
        elif analysis["reasonable"]:
            lines.append("Conclusion: REASONABLE - the results are consistent with the expected distribution.")
        else:
            lines.append(
                "Conclusion: NOT REASONABLE - a significant deviation was found. Note that non-uniform "
                "weighting rules intentionally favour some employees, so deviations may be expected."
            )
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    # ----- export --------------------------------------------------------
    def generate_report_content(self, employees):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            f"Source population: {len(employees)} employees",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as a timestamped TXT file. Returns its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report", "txt")
        self._file_utils.write_text(path, content)
        return path
