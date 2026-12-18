"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MAIN_MENU = """
==============================================
  Cheng Qingdao District 1 Lottery System
==============================================
  1. Import employee list
  2. Employee list tools (statistics / preview / query)
  3. Configure prizes and run draw
  4. View draw results
  5. View fairness report
  6. Save draw results and fairness report (TXT)
  0. Exit
"""

EMPLOYEE_MENU = """
--- Employee list tools ---
  1. Show summary statistics
  2. Preview top 10 by tenure (ascending)
  3. Preview top 10 by tenure (descending)
  4. Query employee by ID
  0. Back
"""


class LotteryApp:
    """Coordinates the menu-driven workflow of the lottery system."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None
        self.draw_employees = []

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        if os.name == "nt":
            os.system("")  # enable ANSI escape sequences on Windows terminals

        while True:
            print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._import_employees()
            elif choice == "2":
                self._employee_tools()
            elif choice == "3":
                self._configure_and_draw()
            elif choice == "4":
                self._view_results()
            elif choice == "5":
                self._view_fairness()
            elif choice == "6":
                self._save_report()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    # ------------------------------------------------------------------
    # Employee list
    # ------------------------------------------------------------------
    def _import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
        try:
            count = self.employee_manager.load_file(path)
        except EmployeeImportError as error:
            print(f"错误：{error}")
            return
        print(f"导入成功，共 {count} 条记录。")
        self.employee_manager.display_statistics()

    def _employee_tools(self):
        if not self._require_employees():
            return
        while True:
            print(EMPLOYEE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.employee_manager.display_statistics()
            elif choice == "2":
                self.employee_manager.display_preview("asc")
            elif choice == "3":
                self.employee_manager.display_preview("desc")
            elif choice == "4":
                emp_id = self._ask("Enter employee ID: ")
                self.employee_manager.display_query(emp_id)
            elif choice == "0":
                break
            else:
                print("Invalid option, please try again.")

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    # ------------------------------------------------------------------
    # Draw
    # ------------------------------------------------------------------
    def _configure_and_draw(self):
        if not self._require_employees():
            return
        headcount = len(self.employee_manager.employees)
        confirmed = self.rule_config.configure_interactively(headcount)
        if not confirmed:
            print("Draw cancelled.")
            return
        self._run_draw()

    def _run_draw(self):
        employees = self.employee_manager.employees
        prizes = self.rule_config.prizes
        print("\nStarting draw...")
        try:
            results = self.engine.execute_lottery(employees, prizes)
        except ValueError as error:
            print(f"抽奖失败：{error}")
            return
        self.results = results
        self.draw_employees = employees
        self.display.set_results(results)
        print("\nDraw completed.")
        self.display.display_results()

    def _view_results(self):
        if self.results is None:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_results()

    def _view_fairness(self):
        if self.results is None:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.draw_employees)

    def _save_report(self):
        if self.results is None:
            print("No draw results available. Please run a draw first.")
            return
        path = self.display.save_report(self.draw_employees)
        print(f"Report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
