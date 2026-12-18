"""Result presentation, fairness analysis and TXT report generation."""
import math
from datetime import datetime

from modules.employee_manager import get_department_code
from utils.file_utils import FileUtils


PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # red, blue, green (standard ANSI)
RESET_COLOR = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ----- Draw results -----

    def display_results(self, use_color=True):
        """Print winners grouped by prize with colors by prize position (1st red, 2nd blue, 3rd green)."""
        if not self.results:
            print("No draw results available.")
            return
        for position, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print("  No winners: the draw for this prize was terminated.")
            else:
                print(f"  {'No.':<5}{'Name':<14}{'Employee ID':<16}{'Department':<12}"
                      f"{'Points':<9}{'Tenure(m)':<10}")
                for idx, w in enumerate(winners, 1):
                    print(f"  {idx:<5}{w['name']:<14}{w['employee_id']:<16}"
                          f"{get_department_code(w['employee_id']):<12}"
                          f"{w['score']:<9}{w['tenure']:<10}")
            print()

    def _results_text(self):
        if not self.results:
            return "No draw results available.\n"
        lines = []
        for name, winners in self.results.items():
            lines.append(f"=== {name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  No winners: the draw for this prize was terminated.")
            else:
                lines.append(f"  {'No.':<5}{'Name':<14}{'Employee ID':<16}{'Department':<12}"
                             f"{'Points':<9}{'Tenure(m)':<10}")
                for idx, w in enumerate(winners, 1):
                    lines.append(f"  {idx:<5}{w['name']:<14}{w['employee_id']:<16}"
                                 f"{get_department_code(w['employee_id']):<12}"
                                 f"{w['score']:<9}{w['tenure']:<10}")
            lines.append("")
        return "\n".join(lines)

    # ----- Fairness analysis -----

    def _unique_winners(self):
        """Each winning person counted once, in order of first win."""
        seen = set()
        unique = []
        for winners in self.results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        population = [e["score"] for e in employees]
        n_pop = len(population)
        pop_mean = sum(population) / n_pop
        pop_std = math.sqrt(sum((x - pop_mean) ** 2 for x in population) / n_pop)

        analysis = {
            "population_size": n_pop,
            "population_mean": pop_mean,
            "population_std": pop_std,
            "winner_count": len(winners),
            "winner_mean": None,
            "z": None,
            "p": None,
            "departments": [],
        }

        if winners:
            scores = [w["score"] for w in winners]
            winner_mean = sum(scores) / len(scores)
            analysis["winner_mean"] = winner_mean
            standard_error = pop_std / math.sqrt(len(scores))
            if standard_error > 0:
                z = (winner_mean - pop_mean) / standard_error
                p = math.erfc(abs(z) / math.sqrt(2))  # two-sided p-value
            else:
                # Constant population: winner mean necessarily equals population mean.
                z, p = 0.0, 1.0
            analysis["z"] = z
            analysis["p"] = p

        headcount = {}
        for e in employees:
            code = get_department_code(e["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1
        wins = {}
        for w in winners:
            code = get_department_code(w["employee_id"])
            wins[code] = wins.get(code, 0) + 1
        total_winners = len(winners)
        for code in sorted(headcount):
            hc = headcount[code]
            hc_ratio = hc / n_pop
            wc = wins.get(code, 0)
            wr = wc / total_winners if total_winners else 0.0
            analysis["departments"].append({
                "code": code,
                "headcount": hc,
                "headcount_ratio": hc_ratio,
                "winners": wc,
                "winner_ratio": wr,
            })
        return analysis

    def _fairness_section(self, employees):
        if not employees:
            return "=== Fairness Report ===\nNo employee data available.\n"
        a = self._compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Population size: {a['population_size']}",
            f"Overall mean participation points: {a['population_mean']:.4f} "
            f"(std: {a['population_std']:.4f})",
            f"Unique winners analyzed: {a['winner_count']}",
        ]
        if a["winner_count"] == 0:
            lines.append("No winners to analyze.")
        else:
            lines.append(f"Winners' mean participation points: {a['winner_mean']:.4f}")
            lines.append("Z-test (winners' mean vs overall mean):")
            lines.append(f"  Z-score: {a['z']:.4f}")
            lines.append(f"  p-value (two-sided): {a['p']:.4f}")
            if a["p"] < SIGNIFICANCE_LEVEL:
                lines.append(f"  Conclusion: winners' mean differs significantly from the overall mean "
                             f"(p < {SIGNIFICANCE_LEVEL}).")
            else:
                lines.append(f"  Conclusion: no significant difference detected "
                             f"(p >= {SIGNIFICANCE_LEVEL}).")
        lines.append("Department comparison (winner share vs headcount share):")
        lines.append(f"  {'Dept':<8}{'Headcount':<12}{'HC share':<12}{'Winners':<10}"
                     f"{'Win share':<12}{'Difference':<12}")
        for d in a["departments"]:
            diff = d["winner_ratio"] - d["headcount_ratio"]
            lines.append(f"  {d['code']:<8}{d['headcount']:<12}{d['headcount_ratio'] * 100:<11.2f}%"
                         f"{d['winners']:<10}{d['winner_ratio'] * 100:<11.2f}%"
                         f"{diff * 100:+.2f}%")
        return "\n".join(lines) + "\n"

    def display_fairness_report(self, employees):
        print(self._fairness_section(employees))

    # ----- Report generation and saving -----

    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        return "\n".join(header) + "\n" + self._results_text() + "\n" + self._fairness_section(employees)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.generate_output_path("lottery_report")
        return self._file_utils.write_text_file(path, content)
