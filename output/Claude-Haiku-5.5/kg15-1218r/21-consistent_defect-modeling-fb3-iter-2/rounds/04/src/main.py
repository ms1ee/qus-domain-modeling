"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_list import EmployeeList, EmployeeImportError, format_employee_table
from modules.lottery_config import LotteryConfiguration
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Employee list statistics
 3. Preview / query employees
 4. Configure prizes and run draw
 5. View draw results
 6. View fairness report
 7. Save results and fairness report (TXT)
 0. Exit
==============================================
"""

PREVIEW_MENU_TEXT = """
 Preview / Query
 1. Top 10 by length of employment (ascending)
 2. Top 10 by length of employment (descending)
 3. Query employee by employee ID
 0. Back
"""


class LotteryApp:
    """Interactive command-line application controller."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview_menu()
            elif choice == "4":
                self.configure_and_draw()
            elif choice == "5":
                self.view_results()
            elif choice == "6":
                self.view_fairness_report()
            elif choice == "7":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # Employee list
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"').strip("'")
        if not path:
            print("No file path given. Import cancelled.")
            return
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            print("导入已终止。")
            return
        print(f"导入成功，共导入 {count} 条员工记录。")
        self.employee_list.show_summary()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.employee_list.show_summary()

    def preview_menu(self):
        if not self._require_employees():
            return
        while True:
            print(PREVIEW_MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "1":
                records = self.employee_list.preview(descending=False)
                print(format_employee_table(records))
            elif choice == "2":
                records = self.employee_list.preview(descending=True)
                print(format_employee_table(records))
            elif choice == "3":
                employee_id = input("Enter employee ID: ").strip()
                record = self.employee_list.find_by_id(employee_id)
                if record is None:
                    print(f"No employee found with ID '{employee_id}'.")
                else:
                    print(format_employee_table([record]))
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # Lottery
    # ------------------------------------------------------------------ #
    def configure_and_draw(self):
        if not self._require_employees():
            return
        configuration = LotteryConfiguration()
        prizes = configuration.configure()
        if not prizes or not configuration.confirmed:
            print("Draw cancelled.")
            return
        print("\nStarting draw...")
        self.results = self.engine.execute_lottery(self.employee_list.employees, prizes)
        self.display.set_results(self.results)
        print(f"\nDraw {self.engine.draw_id} completed at {self.engine.started_at:%Y-%m-%d %H:%M:%S}.")
        if self.engine.warnings:
            print("Notes:")
            for warning in self.engine.warnings:
                print(f" - {warning}")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results and fairness report saved to: {path}")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _require_employees(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
