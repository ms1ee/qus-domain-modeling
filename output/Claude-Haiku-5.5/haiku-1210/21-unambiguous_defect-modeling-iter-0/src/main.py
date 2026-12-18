"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

# Make the src/ directory importable when the script is run directly.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU_TEXT = """
========= Cheng Qingdao District 1 Lottery System =========
1. Import employee list
2. Show employee list summary
3. Preview / query employees
4. Configure prizes and run lottery
5. View draw results
6. Show fairness report
7. Save results and fairness report (TXT)
0. Exit
"""


class LotterySystemApp:
    """Interactive command-line application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_draw(self):
        if not self.has_draw:
            print("No draw has been executed yet. Please run the lottery first (option 4).")
            return False
        return True

    # ----------------------------------------------------------------- features
    def import_list(self):
        path = self._ask("Enter the path of the employee list file (CSV/TXT): ")
        if not path:
            print("No file path entered.")
            return
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated. The previously loaded list (if any) was kept.")
            return
        print(f"Import successful: {count} employee record(s) loaded from {path}.")
        self.manager.print_summary()

    def show_summary(self):
        if self._require_employees():
            self.manager.print_summary()

    def preview_and_query(self):
        if not self._require_employees():
            return
        print("Preview options:")
        print("  1. Top 10 by length of employment (ascending)")
        print("  2. Top 10 by length of employment (descending)")
        print("  3. Query employee by employee ID")
        choice = self._ask("Select an option: ")
        if choice == "1":
            self.manager.print_preview("asc")
        elif choice == "2":
            self.manager.print_preview("desc")
        elif choice == "3":
            employee_id = self._ask("Employee ID: ")
            record = self.manager.find_by_id(employee_id)
            if record is None:
                print(f"No employee found with ID {employee_id}.")
            else:
                print(
                    f"Name: {record['name']} | ID: {record['employee_id']} | "
                    f"Points: {record['score']} | Tenure: {record['tenure']} months"
                )
        else:
            print("Invalid option.")

    def run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("Lottery cancelled. Returning to main menu.")
            return
        try:
            results = self.engine.execute_lottery(self.manager.employees, prizes)
        except ValueError as exc:
            print(f"Lottery could not be executed: {exc}")
            return
        self.display.set_results(results)
        self.has_draw = True
        print("\nLottery completed.")
        self.display.show_results()

    def view_results(self):
        if self._require_draw():
            self.display.show_results()

    def show_fairness(self):
        if self._require_draw():
            self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._require_draw():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # --------------------------------------------------------------------- loop
    def run(self):
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        actions = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview_and_query,
            "4": self.run_lottery,
            "5": self.view_results,
            "6": self.show_fairness,
            "7": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()


def main():
    try:
        LotterySystemApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the program.")


if __name__ == "__main__":
    main()
