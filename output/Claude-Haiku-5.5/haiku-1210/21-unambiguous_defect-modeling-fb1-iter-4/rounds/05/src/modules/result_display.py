"""Result presentation, fairness analysis and report export."""

from datetime import datetime

from utils import stats_utils
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT."""

    PRIZE_COLORS = {1: "\033[91m", 2: "\033[94m", 3: "\033[92m"}  # red, blue, green
    RESET_COLOR = "\033[0m"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery (draw order preserved)."""
        self._results = {} if results is None else dict(results)

    # ------------------------------------------------------------------ #
    # Draw results
    # ------------------------------------------------------------------ #
    def display_results(self):
        for line in self._render_results(use_color=True):
            print(line)

    def _render_results(self, use_color):
        if not self._results:
            return ["No draw results available. Please run a draw first."]

        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            color = self.PRIZE_COLORS.get(position) if use_color else None
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            lines.append(self._paint(header, color))
            if not winners:
                lines.append("  No winners (draw terminated or no candidates).")
            for index, winner in enumerate(winners, start=1):
                department = str(winner["employee_id"])[:2]
                row = (
                    f"  {index:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months"
                )
                lines.append(self._paint(row, color))
            lines.append("")
        return lines

    def _paint(self, text, color):
        if color is None:
            return text
        return f"{color}{text}{self.RESET_COLOR}"

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _analyze_fairness(self, employees):
        employees = list(employees) if employees else []
        winners = self._unique_winners()
        alpha = self.SIGNIFICANCE_LEVEL

        if not employees:
            return {
                "generated_at": datetime.now(),
                "unique_winners": len(winners),
                "overall_mean": None,
                "winner_mean": None,
                "points_test": None,
                "department_rows": [],
                "department_test": None,
                "small_expected": False,
                "is_reasonable": False,
                "verdict": "INCONCLUSIVE - no employee data available.",
            }

        overall_scores = [float(e["score"]) for e in employees]
        overall_mean = stats_utils.mean(overall_scores)

        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = stats_utils.mean(winner_scores) if winner_scores else None
        points_test = stats_utils.one_sample_t_test(winner_scores, overall_mean)

        population_counts = {}
        for employee in employees:
            code = str(employee["employee_id"])[:2]
            population_counts[code] = population_counts.get(code, 0) + 1
        total_people = len(employees)

        winner_counts = {code: 0 for code in population_counts}
        for winner in winners:
            code = str(winner["employee_id"])[:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        codes = sorted(population_counts)
        department_rows = []
        for code in codes:
            headcount = population_counts[code]
            winner_count = winner_counts.get(code, 0)
            department_rows.append({
                "code": code,
                "headcount": headcount,
                "headcount_ratio": headcount / total_people,
                "winners": winner_count,
                "winner_ratio": (winner_count / len(winners)) if winners else 0.0,
            })

        department_test = None
        small_expected = False
        if winners and len(codes) >= 2:
            observed = [winner_counts.get(code, 0) for code in codes]
            expected = [len(winners) * population_counts[code] / total_people for code in codes]
            small_expected = any(e < 5 for e in expected)
            department_test = stats_utils.chi_square_test(observed, expected)

        p_values = [t[1] for t in (points_test, department_test) if t is not None]
        is_reasonable = bool(p_values) and all(p >= alpha for p in p_values)
        if not p_values:
            verdict = "INCONCLUSIVE - insufficient winners to run the statistical tests."
        elif is_reasonable:
            verdict = f"REASONABLE - no statistically significant deviation detected (alpha = {alpha})."
        else:
            verdict = f"NOT REASONABLE - statistically significant deviation detected (alpha = {alpha}); review the draw."

        return {
            "generated_at": datetime.now(),
            "unique_winners": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "points_test": points_test,
            "department_rows": department_rows,
            "department_test": department_test,
            "small_expected": small_expected,
            "is_reasonable": is_reasonable,
            "verdict": verdict,
        }

    def _render_fairness(self, analysis):
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {analysis['generated_at']:%Y-%m-%d %H:%M:%S}",
            f"Unique winners: {analysis['unique_winners']}",
            "",
            "Test 1: One-sample t-test on participation points (winners vs overall mean)",
        ]
        if analysis["overall_mean"] is None:
            lines.append("  No employee data available.")
        else:
            lines.append(f"  Overall mean points: {analysis['overall_mean']:.4f}")
        if analysis["winner_mean"] is not None:
            lines.append(f"  Winner mean points:  {analysis['winner_mean']:.4f}")
        if analysis["points_test"] is None:
            lines.append("  Not enough winners to run the test (at least 2 required).")
        else:
            t_stat, p_value, df = analysis["points_test"]
            lines.append(f"  t statistic: {t_stat:.4f} | df: {df} | p-value: {p_value:.4f}")
            outcome = "significant" if p_value < self.SIGNIFICANCE_LEVEL else "not significant"
            lines.append(f"  Result: {outcome} at alpha = {self.SIGNIFICANCE_LEVEL}")

        lines.append("")
        lines.append("Test 2: Chi-square goodness-of-fit on department winner ratios")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Headcount %':>14}{'Winners':>10}{'Winner %':>12}"
        )
        for row in analysis["department_rows"]:
            lines.append(
                f"  {row['code']:<6}{row['headcount']:>10}{row['headcount_ratio'] * 100:>13.2f}%"
                f"{row['winners']:>10}{row['winner_ratio'] * 100:>11.2f}%"
            )
        if analysis["department_test"] is None:
            lines.append("  Not enough winners or departments to run the test.")
        else:
            stat, p_value, df = analysis["department_test"]
            lines.append(f"  chi-square: {stat:.4f} | df: {df} | p-value: {p_value:.4f}")
            outcome = "significant" if p_value < self.SIGNIFICANCE_LEVEL else "not significant"
            lines.append(f"  Result: {outcome} at alpha = {self.SIGNIFICANCE_LEVEL}")
            if analysis["small_expected"]:
                lines.append("  Note: some expected counts are below 5; the chi-square approximation is less reliable.")

        lines.append("")
        lines.append(f"Verdict: {analysis['verdict']}")
        return lines

    def display_fairness_report(self, employees):
        analysis = self._analyze_fairness(employees)
        for line in self._render_fairness(analysis):
            print(line)

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        analysis = self._analyze_fairness(employees)
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._render_results(use_color=False))
        lines.append("")
        lines.extend(self._render_fairness(analysis))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.write_timestamped_file("lottery_report", content)
