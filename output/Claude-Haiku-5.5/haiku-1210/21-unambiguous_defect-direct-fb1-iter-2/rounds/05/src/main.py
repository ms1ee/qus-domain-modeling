"""Entry point for the Chengqingdao District 1 Lottery System (command-line interface)."""

import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


class LotteryApp:
    """Interactive command-line application that wires all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ #
    # Menu handling
    # ------------------------------------------------------------------ #
    def _print_menu(self):
        print("\n==============================================")
        print("  Chengqingdao District 1 Lottery System")
        print("==============================================")
        print("  1. Import employee list (CSV/TXT)")
        print("  2. View employee list statistics")
        print("  3. Preview records (top 10 by length of employment)")
        print("  4. Query employee by employee ID")
        print("  5. Configure prizes and run lottery")
        print("  6. View draw results")
        print("  7. Show fairness report")
        print("  8. Save results and fairness report to TXT")
        print("  0. Exit")
        print("----------------------------------------------")

    def run(self):
        while True:
            self._print_menu()
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            self._dispatch(choice)

    def _dispatch(self, choice):
        actions = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview_records,
            "4": self._query_employee,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save_report,
        }
        action = actions.get(choice)
        if action is None:
            print("Invalid option, please try again.")
            return
        try:
            action()
        except (OSError, ValueError) as exc:
            print(f"Operation failed: {exc}")

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def _require_employees(self):
        if not self.manager.is_loaded():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _import_employees(self):
        path = input("Enter the path of the employee file: ").strip().strip('"').strip("'")
        if not path:
            print("No file path provided.")
            return
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated. The previously loaded list (if any) was kept.")
            return
        except FileNotFoundError:
            print(f"导入失败：找不到文件 {path}")
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        self.manager.print_statistics()

    def _show_statistics(self):
        if not self._require_employees():
            return
        self.manager.print_statistics()

    def _preview_records(self):
        if not self._require_employees():
            return
        choice = input("Sort by length of employment: 1) ascending  2) descending [1]: ").strip()
        descending = choice == "2"
        self.manager.print_preview(descending=descending)

    def _query_employee(self):
        if not self._require_employees():
            return
        emp_id = input("Enter employee ID: ").strip()
        if not emp_id:
            print("Employee ID cannot be empty.")
            return
        employee = self.manager.find_by_id(emp_id)
        if employee is None:
            print(f"No employee found with ID {emp_id}.")
            return
        print("\nEmployee details:")
        print(f"  Name: {employee['name']}")
        print(f"  Employee ID: {employee['employee_id']}")
        print(f"  Department: {self.manager.department_of(employee)}")
        print(f"  Participation points: {employee['score']}")
        print(f"  Length of employment: {employee['tenure']} months")

    def _run_lottery(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.run()
        if prizes is None:
            print("Lottery configuration cancelled.")
            return
        print("\nStarting the lottery draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()

    def _view_results(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first (option 5).")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_report(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first (option 5).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram interrupted. Exiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
