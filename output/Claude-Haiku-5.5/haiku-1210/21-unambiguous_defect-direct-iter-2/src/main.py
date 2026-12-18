"""Entry point: interactive command-line interface for the lottery system."""

import os
import sys

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from utils.console import Console  # noqa: E402


MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Show employee list summary
 3. Preview employees (top 10 by length of employment)
 4. Query employee by ID
 5. Configure prizes and run draw
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report to TXT
 0. Exit
=============================================================
"""


class LotteryApp:
    """Coordinates the modules and handles user interaction."""

    def __init__(self):
        self.console = Console()
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.console)

    def run(self):
        """Main menu loop."""
        actions = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = self.console.ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except (KeyboardInterrupt, EOFError):
                print("\nOperation cancelled.")
                break

    def _require_employees(self):
        if not self.manager.has_data():
            self.console.print("No employee list loaded. Please import an employee list first.", "red")
            return False
        return True

    def _require_results(self):
        if not self.display.has_results():
            self.console.print("No draw results available. Please run a draw first.", "red")
            return False
        return True

    def import_list(self):
        raw_path = self.console.ask("Enter the path of the employee CSV/text file: ")
        path = raw_path.strip().strip('"').strip("'")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            self.console.print(f"错误：{exc} 导入已终止。", "red")
            return
        self.console.print(f"Import successful: {count} employee(s) loaded.", "green")
        self.manager.print_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        self.manager.print_summary()

    def preview(self):
        if not self._require_employees():
            return
        order = self.console.ask("Sort by length of employment: [a] ascending / [d] descending: ").lower()
        ascending = order != "d"
        self.manager.print_preview(ascending=ascending, limit=10)

    def query(self):
        if not self._require_employees():
            return
        emp_id = self.console.ask("Enter employee ID: ")
        emp = self.manager.find_by_id(emp_id)
        if emp is None:
            self.console.print(f"Employee ID '{emp_id}' not found.", "red")
            return
        self.manager.print_employee(emp)

    def run_draw(self):
        if not self._require_employees():
            return
        employees = self.manager.employees
        rules = RuleConfig(self.console)
        prizes = rules.configure()
        if not prizes:
            self.console.print("No prizes configured. Draw cancelled.")
            return
        if self.console.ask_yes_no("Adjust the prize order? (y/n): "):
            rules.adjust_order()
        print()
        rules.print_summary()
        if not rules.confirm():
            self.console.print("Draw cancelled by user.")
            return
        print()
        results = self.engine.execute_lottery(employees, rules.prizes)
        self.display.set_results(results)
        self._employees_for_report = employees
        self.console.print("Draw finished. Use menu options 6-8 to view or save the results.", "green")

    def view_results(self):
        if not self._require_results():
            return
        self.display.display_results()

    def fairness_report(self):
        if not self._require_results():
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._require_results():
            return
        path = self.display.save_report(self.manager.employees)
        self.console.print(f"Report saved to: {path}", "green")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
