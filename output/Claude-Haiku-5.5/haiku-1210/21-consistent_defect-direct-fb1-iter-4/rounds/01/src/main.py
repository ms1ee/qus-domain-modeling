"""Entry point: Cheng Qingdao District 1 Lottery System (command line)."""

import sys

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import LotteryRules
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Employee statistics
3. Preview / query employees
4. Configure lottery rules
5. Run lottery
6. View results
7. Fairness report & save results
0. Exit
"""

RULE_MENU = """
---------- Lottery Rule Configuration ----------
1. Add prize
2. Show prize list
3. Change prize order
4. Clear all prizes
0. Back
"""

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = LotteryRules()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results: dict | None = None

    # ----- main loop ------------------------------------------------------

    def run(self) -> None:
        while True:
            print(MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._import_list()
            elif choice == "2":
                self._show_statistics()
            elif choice == "3":
                self._preview_or_query()
            elif choice == "4":
                self._configure_rules()
            elif choice == "5":
                self._run_draw()
            elif choice == "6":
                self._view_results()
            elif choice == "7":
                self._fairness_and_save()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _ask(prompt: str) -> str:
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return "0"

    # ----- 1. import ------------------------------------------------------

    def _import_list(self) -> None:
        path = self._ask("Enter the path of the employee list (CSV/TXT): ").strip('"')
        try:
            count = self.employee_manager.load_from_file(path)
        except ImportFormatError as error:
            print(f"导入失败：{error}")
            return
        except FileNotFoundError as error:
            print(f"导入失败：{error}")
            return
        except (OSError, ValueError) as error:
            print(f"导入失败：{error}")
            return
        print(f"Successfully imported {count} employee(s).")
        self._show_statistics()

    # ----- 2. statistics --------------------------------------------------

    def _show_statistics(self) -> None:
        if not self._require_employees():
            return
        stats = self.employee_manager.get_statistics()
        print(f"\nTotal employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept, info in stats["departments"].items():
            print(f"  Dept {dept}: {info['count']} ({info['ratio']:.2%})")
        score = stats["score"]
        print("Participation points:")
        print(f"  Maximum: {score['max']}")
        print(f"  Minimum: {score['min']}")
        print(f"  Average: {score['mean']:.2f}")

    # ----- 3. preview / query ---------------------------------------------

    def _preview_or_query(self) -> None:
        if not self._require_employees():
            return
        print("a. Preview top 10 by length of employment (ascending)")
        print("b. Preview top 10 by length of employment (descending)")
        print("c. Query employee by ID")
        choice = self._ask("Select: ").lower()
        if choice in ("a", "b"):
            records = self.employee_manager.preview(descending=(choice == "b"))
            self._print_table(records)
        elif choice == "c":
            employee_id = self._ask("Enter employee ID: ")
            record = self.employee_manager.query_by_id(employee_id)
            if record is None:
                print("No employee found with this ID.")
            else:
                self._print_table([record])
        else:
            print("Invalid option.")

    @staticmethod
    def _print_table(records: list[dict]) -> None:
        print(f"{'Name':<15}{'Employee ID':<15}{'Points':>10}{'Tenure(months)':>18}")
        for record in records:
            print(f"{record['name']:<15}{record['employee_id']:<15}"
                  f"{record['score']:>10}{record['tenure']:>18}")

    # ----- 4. rules -------------------------------------------------------

    def _configure_rules(self) -> None:
        while True:
            print(RULE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                for line in self.rules.summary_lines():
                    print(line)
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self.rules.clear()
                print("All prizes cleared.")
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_prize(self) -> None:
        if len(self.rules.prizes) >= LotteryRules.MAX_PRIZES:
            print(f"Maximum of {LotteryRules.MAX_PRIZES} prizes reached.")
            return
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Number of items (positive integer): ")
        print("Weight rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (inversely proportional to points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        weight_rule = WEIGHT_CHOICES.get(self._ask("Select 1-3: "))
        if weight_rule is None:
            print("Invalid weight rule selection.")
            return
        duplicate_text = self._ask("Allow repeated wins for this prize? (y/n): ").lower()
        if duplicate_text not in ("y", "n"):
            print("Please answer y or n.")
            return
        try:
            quantity = int(quantity_text)
            prize = self.rules.add_prize(name, quantity, weight_rule, duplicate_text == "y")
        except ValueError as error:
            print(f"Invalid configuration: {error}")
            return
        print(f"Prize added: {prize['name']}")

    def _reorder_prizes(self) -> None:
        prizes = self.rules.prizes
        if len(prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        for line in self.rules.summary_lines():
            print(line)
        try:
            source = int(self._ask("Prize number to move: "))
            target = int(self._ask("New position: "))
            self.rules.move_prize(source - 1, target - 1)
        except ValueError as error:
            print(f"Invalid order change: {error}")
            return
        print("Prize order updated.")

    # ----- 5. draw --------------------------------------------------------

    def _run_draw(self) -> None:
        if not self._require_employees():
            return
        prizes = self.rules.prizes
        if not prizes:
            print("Please configure at least one prize first.")
            return
        print("\n".join(self.rules.summary_lines()))
        if self.rules.has_repeat_risk():
            print("WARNING: Repeated winners are possible under the current rules.")
        if self._ask("Confirm and start the draw? (y/n): ").lower() != "y":
            print("Draw cancelled.")
            return
        self.results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(self.results)
        print("Draw completed.")
        self.display.display_results()

    # ----- 6. results -----------------------------------------------------

    def _view_results(self) -> None:
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    # ----- 7. fairness & save ---------------------------------------------

    def _fairness_and_save(self) -> None:
        if self.results is None:
            print("No draw has been performed yet.")
            return
        employees = self.employee_manager.employees
        self.display.display_fairness_report(employees)
        if self._ask("Save results and fairness report to a TXT file? (y/n): ").lower() == "y":
            path = self.display.save_report(employees)
            print(f"Report saved to: {path}")

    # ----- helpers --------------------------------------------------------

    def _require_employees(self) -> bool:
        if not self.employee_manager.has_employees():
            print("Please import the employee list first (option 1).")
            return False
        return True


def main() -> int:
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
