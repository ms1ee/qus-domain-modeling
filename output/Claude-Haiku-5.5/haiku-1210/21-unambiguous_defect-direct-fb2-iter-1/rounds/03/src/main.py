"""Command-line entry point of the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import (  # noqa: E402
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    RuleConfigurator,
)
from utils.console_utils import enable_ansi  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Employee statistics summary
3. Preview employees (top 10 by tenure)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results and report to TXT
0. Exit
"""

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryApp:
    """Interactive controller tying all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.drawn = False

    # ------------------------------------------------------------ input utils
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        enable_ansi()
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if choice == "0":
                print("Goodbye.")
                break
            handlers = {
                "1": self._import,
                "2": self._summary,
                "3": self._preview,
                "4": self._query,
                "5": self._configure_and_draw,
                "6": self._view_results,
                "7": self._fairness,
                "8": self._save,
            }
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except (EOFError, KeyboardInterrupt):
                print()
                break

    # ------------------------------------------------------------ actions
    def _import(self) -> None:
        path = self._ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
        self.employee_manager.import_file(path)

    def _summary(self) -> None:
        self.employee_manager.display_summary()

    def _preview(self) -> None:
        if not self._require_employees():
            return
        answer = self._ask("Sort by tenure: 1) ascending  2) descending [default 2]: ")
        order = "asc" if answer == "1" else "desc"
        self.employee_manager.preview(order=order, limit=10)

    def _query(self) -> None:
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        record = self.employee_manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("=== Employee Record ===")
        print(f"Name: {record['name']}")
        print(f"Employee ID: {record['employee_id']}")
        print(f"Participation points: {record['score']}")
        print(f"Length of employment: {record['tenure']} months")

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("Please import the employee list first (option 1).")
            return False
        return True

    def _read_prize(self, rules: RuleConfigurator) -> None:
        """Ask for one prize and add it; re-asks on invalid input."""
        while True:
            name = self._ask("Prize name: ")
            quantity_text = self._ask("Number of items (positive integer): ")
            print("Weight rule:")
            for key, label in WEIGHT_CHOICES.items():
                print(f"  {key}) {WEIGHT_RULE_LABELS[label]}")
            print("  Explanation: uniform = equal chance; points = proportional to participation points;")
            print("  tenure = proportional to length of employment (weight = value / total value).")
            rule_choice = self._ask("Select weight rule (1-3): ")
            allow = self._ask_yes_no("Allow repeated wins (winners may win later prizes)? (y/n): ")
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("Error: Number of items must be a positive integer.")
                if self._ask_yes_no("Re-enter this prize? (y/n): "):
                    continue
                return
            if rule_choice not in WEIGHT_CHOICES:
                print("Error: Weight rule must be 1, 2 or 3.")
                if self._ask_yes_no("Re-enter this prize? (y/n): "):
                    continue
                return
            try:
                rules.add_prize(name, quantity, WEIGHT_CHOICES[rule_choice], allow)
                print("Prize added.")
                return
            except ValueError as exc:
                print(f"Error: {exc}")
                if not self._ask_yes_no("Re-enter this prize? (y/n): "):
                    return

    def _reorder(self, rules: RuleConfigurator) -> None:
        while True:
            print("Current prize order:")
            for index, prize in enumerate(rules.prizes, 1):
                print(f"  {index}. {prize['name']}")
            answer = self._ask("Enter 'from to' positions (e.g. 2 1), or press Enter to finish: ")
            if not answer:
                return
            parts = answer.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Error: please enter two positive numbers.")
                continue
            try:
                rules.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                print(f"Error: {exc}")

    def _configure_and_draw(self) -> None:
        if not self._require_employees():
            return
        employees = self.employee_manager.employees
        rules = RuleConfigurator()
        print(f"Configure up to {MAX_PRIZES} prizes.")
        while not rules.is_full():
            self._read_prize(rules)
            if rules.is_full():
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break
        if rules.is_empty():
            print("No prizes configured. Returning to menu.")
            return
        if self._ask_yes_no("Adjust prize order? (y/n): "):
            self._reorder(rules)

        print(rules.summary_text(len(employees)))
        if rules.has_repeat_risk():
            print("RISK: repeated winners are possible. The same employee may win more than one prize.")
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(employees, rules.to_engine_prizes())
        self.display.set_results(results)
        self.drawn = True
        print("Draw completed. Use option 6 to view results.")

    def _view_results(self) -> None:
        if not self.drawn:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def _fairness(self) -> None:
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save(self) -> None:
        if not self.drawn:
            print("Warning: no draw has been performed; the report will contain no results.")
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
