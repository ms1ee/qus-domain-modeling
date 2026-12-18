"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeImportError, EmployeeList  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


class LotterySystem:
    """Command-line controller wiring the modules together."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.draw_done = False

    def run(self):
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            self._print_menu()
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._import_employees()
            elif choice == "2":
                self._show_statistics()
            elif choice == "3":
                self._preview()
            elif choice == "4":
                self._query_employee()
            elif choice == "5":
                self._run_draw()
            elif choice == "6":
                self._view_results()
            elif choice == "7":
                self._view_fairness()
            elif choice == "8":
                self._save_results()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_menu():
        print("\n--- Main Menu ---")
        print("1. Import employee list")
        print("2. Show employee list statistics")
        print("3. Preview top 10 records by length of employment")
        print("4. Query employee by ID")
        print("5. Configure rules and run lottery")
        print("6. View draw results")
        print("7. View fairness report")
        print("8. Save results and fairness report to TXT")
        print("0. Exit")

    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            records = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Imported {len(records)} employees from {path}.")
        self._show_statistics()

    def _require_employees(self):
        if not self.employee_list.employees:
            print("Please import the employee list first.")
            return False
        return True

    def _show_statistics(self):
        if self._require_employees():
            self.employee_list.print_summary()

    def _preview(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: 1. Descending  2. Ascending [1]: ").strip()
        self.employee_list.print_preview(descending=(order != "2"))

    def _query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_list.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID: {employee_id}")
            return
        print("\n--- Employee Details ---")
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def _run_draw(self):
        if not self._require_employees():
            return
        configurator = LotteryConfigurator()
        if not configurator.interactive_configure():
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(
                self.employee_list.employees, configurator.to_engine_prizes())
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.draw_done = True
        print("\nDraw completed.")
        self.display.display_results(use_color=True)

    def _view_results(self):
        if not self.draw_done:
            print("No draw has been performed yet.")
            return
        self.display.display_results(use_color=True)

    def _view_fairness(self):
        if not self._require_employees():
            return
        if not self.draw_done:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def _save_results(self):
        if not self._require_employees():
            return
        if not self.draw_done:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
