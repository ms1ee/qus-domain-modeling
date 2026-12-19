"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_manager import EmployeeManager, format_employee_table
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Summary statistics
 3. Preview records (top 10 by tenure)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. View fairness report
 8. Save results to TXT
 0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            handler()

    def _require_data(self):
        if not self.manager.has_data():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def import_list(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            records = self.manager.load(path)
        except ValueError as exc:
            print(exc)
            return
        print(f"Import successful: {len(records)} record(s) loaded.")
        self.manager.print_summary()

    def show_statistics(self):
        if self._require_data():
            self.manager.print_summary()

    def preview(self):
        if not self._require_data():
            return
        order = input("Sort by tenure: 1) ascending  2) descending [1]: ").strip()
        ascending = order != "2"
        records = self.manager.preview(ascending=ascending)
        print(f"\nTop {len(records)} record(s), tenure {'ascending' if ascending else 'descending'}:")
        print("\n".join(format_employee_table(records)))

    def query(self):
        if not self._require_data():
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self.manager.query(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("\n".join(format_employee_table([emp])))

    def run_lottery(self):
        if not self._require_data():
            return
        prizes = self.configurator.configure(len(self.manager.employees))
        if prizes is None:
            print("Lottery cancelled.")
            return
        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()
        print()
        self.display.display_fairness_report(self.manager.employees)

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results to save. Run the lottery first.")
            return
        try:
            path = self.display.save_report(self.manager.employees)
        except OSError as exc:
            print(f"Failed to save results: {exc}")
            return
        print(f"Results saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
