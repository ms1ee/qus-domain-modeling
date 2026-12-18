"""Result presentation, fairness verification and report generation."""

import datetime
from collections import Counter

from utils.console import Color, colorize, format_table
from utils.file_utils import FileUtils
from utils.stats import mean, t_test_one_sample, chi_square_goodness_of_fit


ALPHA = 0.05
RESULT_HEADERS = ["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


def _eid(employee):
    return str(employee["employee_id"])


def _dept(employee):
    return _eid(employee)[:2]


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    @staticmethod
    def _color_for_prize(name):
        lowered = str(name).lower()
        if "first" in lowered or "一等" in name:
            return Color.RED
        if "second" in lowered or "二等" in name:
            return Color.BLUE
        if "third" in lowered or "三等" in name:
            return Color.GREEN
        return None

    @staticmethod
    def _winner_rows(winners):
        return [
            (i, w["name"], _eid(w), _dept(w), w["score"], w["tenure"])
            for i, w in enumerate(winners, start=1)
        ]

    def display_results(self):
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for name, winners in self._results.items():
            color = self._color_for_prize(name)
            print(colorize(f"--- {name} ({len(winners)} winner(s)) ---", color))
            if winners:
                print(colorize(format_table(RESULT_HEADERS, self._winner_rows(winners)), color))
            else:
                print("  No winners.")
            print()

    def _results_text(self):
        lines = ["[Draw Results]"]
        if not self._results:
            lines.append("No draw results.")
            return lines
        for name, winners in self._results.items():
            lines.append(f"--- {name} ({len(winners)} winner(s)) ---")
            if winners:
                lines.append(format_table(RESULT_HEADERS, self._winner_rows(winners)))
            else:
                lines.append("No winners.")
            lines.append("")
        return lines

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _analyze(self, employees):
        winners = [w for group in self._results.values() for w in group]
        total_people = len(employees)
        analysis = {
            "winner_entries": len(winners),
            "participants": total_people,
            "score_test": None,
            "score_error": None,
            "dept_test": None,
            "dept_error": None,
            "dept_rows": [],
            "population_mean": mean([e["score"] for e in employees]) if employees else 0.0,
        }

        if len(winners) >= 2:
            try:
                winner_scores = [w["score"] for w in winners]
                t_value, df, p_value = t_test_one_sample(winner_scores, analysis["population_mean"])
                analysis["score_test"] = {
                    "winner_mean": mean(winner_scores),
                    "t": t_value,
                    "df": df,
                    "p": p_value,
                }
            except (ValueError, ZeroDivisionError, OverflowError) as exc:
                analysis["score_error"] = str(exc)
        else:
            analysis["score_error"] = "not enough winners"

        pop_depts = Counter(_dept(e) for e in employees)
        win_depts = Counter(_dept(w) for w in winners)
        observed, expected, rows = [], [], []
        for dept in sorted(pop_depts):
            share = pop_depts[dept] / total_people
            exp_count = len(winners) * share
            observed.append(win_depts.get(dept, 0))
            expected.append(exp_count)
            win_share = (win_depts.get(dept, 0) / len(winners)) if winners else 0.0
            rows.append((
                dept,
                pop_depts[dept],
                f"{share * 100:.2f}%",
                win_depts.get(dept, 0),
                f"{win_share * 100:.2f}%",
                f"{exp_count:.2f}",
            ))
        analysis["dept_rows"] = rows

        if winners and len(pop_depts) >= 2:
            try:
                chi2, df, p_value, _valid = chi_square_goodness_of_fit(observed, expected)
                analysis["dept_test"] = {
                    "chi2": chi2,
                    "df": df,
                    "p": p_value,
                    "low_expected_cells": any(0 < e < 5 for e in expected),
                }
            except (ValueError, ZeroDivisionError, OverflowError) as exc:
                analysis["dept_error"] = str(exc)
        else:
            analysis["dept_error"] = "not enough data"
        return analysis

    def _fairness_text(self, employees):
        analysis = self._analyze(employees)
        lines = [
            "=== Fairness Report ===",
            f"Participants: {analysis['participants']}",
            f"Winner entries: {analysis['winner_entries']}",
            "",
            "[Test 1] Participation points: winners' mean vs overall mean (one-sample t-test)",
            f"  Overall mean points: {analysis['population_mean']:.2f}",
        ]
        p_values = []

        score_test = analysis["score_test"]
        if score_test:
            lines.append(f"  Winners' mean points: {score_test['winner_mean']:.2f}")
            lines.append(
                f"  t-statistic = {score_test['t']:.4f}, df = {score_test['df']}, "
                f"p-value = {score_test['p']:.4f}"
            )
            verdict = "Consistent" if score_test["p"] >= ALPHA else "Significant deviation"
            lines.append(f"  Result: {verdict} (alpha = {ALPHA})")
            p_values.append(score_test["p"])
        else:
            lines.append(f"  Test not available ({analysis['score_error']}).")

        lines += [
            "",
            "[Test 2] Department winner ratios vs department proportions (chi-square goodness-of-fit test)",
        ]
        if analysis["dept_rows"]:
            lines.append(format_table(
                ["Department", "Headcount", "Population share", "Winners", "Winner share", "Expected winners"],
                analysis["dept_rows"],
            ))
        else:
            lines.append("  No department data.")

        dept_test = analysis["dept_test"]
        if dept_test:
            lines.append(
                f"  Chi-square statistic = {dept_test['chi2']:.4f}, df = {dept_test['df']}, "
                f"p-value = {dept_test['p']:.4f}"
            )
            if dept_test["low_expected_cells"]:
                lines.append("  Note: some expected counts are below 5; the chi-square approximation is rough.")
            verdict = "Consistent" if dept_test["p"] >= ALPHA else "Significant deviation"
            lines.append(f"  Result: {verdict} (alpha = {ALPHA})")
            p_values.append(dept_test["p"])
        else:
            lines.append(f"  Test not available ({analysis['dept_error']}).")

        lines.append("")
        if not p_values:
            lines.append("Overall verdict: Insufficient data")
        elif all(p >= ALPHA for p in p_values):
            lines.append("Overall verdict: Reasonable - no significant deviation detected (results look reasonable).")
        else:
            lines.append("Overall verdict: Not reasonable - significant deviation detected; review the rules and data.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print()
        print(self._fairness_text(employees))
        print()

    def generate_report_content(self, employees):
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery - Draw Report",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            f"Participants: {len(employees)}",
            "",
        ]
        lines += self._results_text()
        lines.append("")
        lines.append(self._fairness_text(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report")
        return self._file_utils.write_text(path, content)
