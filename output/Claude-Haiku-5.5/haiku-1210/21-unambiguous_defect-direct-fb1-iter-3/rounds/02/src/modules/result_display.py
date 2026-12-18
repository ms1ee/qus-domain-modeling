"""Result presentation, fairness verification and report generation."""

import datetime
from collections import Counter

from utils.console import Color, colorize, format_table
from utils.file_utils import FileUtils
from utils.stats import mean, t_test_one_sample, chi_square_goodness_of_fit


ALPHA = 0.05
RESULT_HEADERS = ["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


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
        lowered = name.lower()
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
            (i, w["name"], w["employee_id"], w["employee_id"][:2], w["score"], w["tenure"])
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
            "dept_test": None,
            "dept_rows": [],
            "population_mean": mean([e["score"] for e in employees]) if employees else 0.0,
        }

        if len(winners) >= 2:
            winner_scores = [w["score"] for w in winners]
            t_value, df, p_value = t_test_one_sample(winner_scores, analysis["population_mean"])
            analysis["score_test"] = {
                "winner_mean": mean(winner_scores),
                "t": t_value,
                "df": df,
                "p": p_value,
            }

        pop_depts = Counter(e["employee_id"][:2] for e in employees)
        win_depts = Counter(w["employee_id"][:2] for w in winners)
        observed, expected, rows = [], [], []
        for dept in sorted(pop_depts):
            share = pop_depts[dept] / total_people
            exp_count = len(winners) * share
            observed.append(win_depts.get(dept, 0))
            expected.append(exp_count)
            rows.append((
                dept,
                pop_depts[dept],
                f"{share * 100:.2f}%",
                win_depts.get(dept, 0),
                f"{(win_depts.get(dept, 0) / len(winners) * 100) if winners else 0:.2f}%",
                f"{exp_count:.2f}",
            ))
        analysis["dept_rows"] = rows

        if winners and len(pop_depts) >= 2:
            chi2, df, p_value, valid_cells = chi_square_goodness_of_fit(observed, expected)
            analysis["dept_test"] = {
                "chi2": chi2,
                "df": df,
                "p": p_value,
                "low_expected_cells": valid_cells < 5 and valid_cells >= 0 and any(
                    0 < e < 5 for e in expected
                ),
            }
        return analysis

    def _fairness_text(self, employees):
        analysis = self._analyze(employees)
        lines = [
            "=== Fairness Report ===",
            f"Participants: {analysis['participants']}",
            f"Winner entries: {analysis['winner_entries']}",
            "",
            "[Test 1] Participation points: winners' mean vs overall mean",
            f"  Overall mean points: {analysis['population_mean']:.2f}",
        ]
        verdicts = []

        score_test = analysis["score_test"]
        if score_test:
            lines.append(f"  Winners' mean points: {score_test['winner_mean']:.2f}")
            lines.append(
                f"  One-sample t-test: t = {score_test['t']:.4f}, "
                f"df = {score_test['df']}, p = {score_test['p']:.4f}"
            )
            verdict = "consistent" if score_test["p"] >= ALPHA else "significant deviation"
            lines.append(f"  Result: {verdict} (alpha = {ALPHA})")
            verdicts.append(score_test["p"])
        else:
            lines.append("  Not enough winners to run the test.")

        lines += [
            "",
            "[Test 2] Department winner ratios vs department proportions (chi-square goodness-of-fit)",
            format_table(
                ["Department", "Headcount", "Population share", "Winners", "Winner share", "Expected winners"],
                analysis["dept_rows"],
            ) if analysis["dept_rows"] else "  No department data.",
        ]

        dept_test = analysis["dept_test"]
        if dept_test:
            lines.append(
                f"  Chi-square = {dept_test['chi2']:.4f}, df = {dept_test['df']}, "
                f"p = {dept_test['p']:.4f}"
            )
            if dept_test["low_expected_cells"]:
                lines.append("  Note: some expected counts are below 5; the chi-square approximation is rough.")
            verdict = "consistent" if dept_test["p"] >= ALPHA else "significant deviation"
            lines.append(f"  Result: {verdict} (alpha = {ALPHA})")
            verdicts.append(dept_test["p"])
        else:
            lines.append("  Not enough data to run the test.")

        lines.append("")
        if not verdicts:
            lines.append("Overall verdict: INSUFFICIENT DATA")
        elif all(p >= ALPHA for p in verdicts):
            lines.append("Overall verdict: REASONABLE - no significant deviation detected.")
        else:
            lines.append("Overall verdict: NOT REASONABLE - significant deviation detected; review the rules and data.")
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
