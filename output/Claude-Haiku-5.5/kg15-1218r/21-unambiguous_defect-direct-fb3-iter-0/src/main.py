"""Entry point of the Cheng Qingdao District 1 Lottery System (command line)."""

import os

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
==============================================================="""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self._has_results = False

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.employee_manager.has_employees():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _require_results(self):
        if not self._has_results:
            print("No draw results yet. Please run the lottery first.")
            return False
        return True

    def import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ")
        try:
            count = self.employee_manager.import_file(path)
            print("Imported {} employees successfully from {}.".format(
                count, self.employee_manager.source_path))
        except ImportFormatError as exc:
            print("导入失败：{}".format(exc))

    def show_statistics(self):
        if self._require_employees():
            self.employee_manager.print_statistics()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: [d]escending or [a]scending (default d): ")
        ascending = order.strip().lower().startswith("a")
        preview = self.employee_manager.preview(ascending=ascending)
        print("\n=== Preview (top {} by length of employment, {}) ===".format(
            len(preview), "ascending" if ascending else "descending"))
        for line in EmployeeManager.format_employees(preview):
            print(line)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        record = self.employee_manager.query(employee_id)
        if record is None:
            print("No employee found with ID {}.".format(employee_id))
            return
        print("Name: {}".format(record["name"]))
        print("Employee ID: {}".format(record["employee_id"]))
        print("Department: {}".format(record["employee_id"][:2]))
        print("Participation points: {}".format(record["score"]))
        print("Length of employment (months): {}".format(record["tenure"]))

    def run_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            print("Draw cancelled.")
            return
        print("\nStarting the draw...")
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self._has_results = True
        print("Draw completed.\n")
        self.display.display_results()

    def view_results(self):
        if self._require_results():
            self.display.display_results()

    def show_fairness_report(self):
        if self._require_employees() and self._require_results():
            self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not (self._require_employees() and self._require_results()):
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
            print("Draw results and fairness report saved to: {}".format(path))
        except OSError as exc:
            print("Failed to save the report: {}".format(exc))


def main():
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences in Windows terminals
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the program.")


if __name__ == "__main__":
    main()
