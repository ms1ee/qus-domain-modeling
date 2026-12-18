"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Show employee summary statistics
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure lottery rules
 6. Run lottery
 7. View draw results
 8. Show fairness report
 9. Save results and report to TXT
 0. Exit
"""


class LotteryApp:
    """Coordinates the modules through an interactive menu."""

    def __init__(self, input_func=input, output=print):
        self.input = input_func
        self.output = output
        self.file_utils = FileUtils()
        self.employees = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    # ----------------------------------------------------------- helpers
    def _ask(self, prompt):
        return self.input(prompt).strip()

    def _confirm(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes")

    def _employee_list(self):
        return self.employees.employees

    # ------------------------------------------------------------ actions
    def import_employees(self):
        path = self._ask("Enter path of employee file (CSV/TXT): ")
        if not path:
            self.output("No file path entered.")
            return
        try:
            self.employees.import_file(path, self.file_utils)
        except EmployeeImportError as exc:
            self.output(f"导入失败：{exc}")
            return
        self.output(f"Imported {len(self._employee_list())} employee(s) successfully.")
        self.output("")
        self.employees.print_summary()

    def show_summary(self):
        if not self._employee_list():
            self.output("Please import an employee list first.")
            return
        self.employees.print_summary()

    def preview(self):
        if not self._employee_list():
            self.output("Please import an employee list first.")
            return
        order = self._ask("Sort by tenure: 1) ascending  2) descending [1]: ")
        ascending = order != "2"
        records = self.employees.preview(ascending=ascending)
        self.output(f"Top {len(records)} records sorted by tenure "
                    f"({'ascending' if ascending else 'descending'}):")
        for idx, emp in enumerate(records, start=1):
            self.output(
                f"  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
            )

    def query(self):
        if not self._employee_list():
            self.output("Please import an employee list first.")
            return
        emp_id = self._ask("Enter employee ID: ")
        emp = self.employees.find_by_id(emp_id)
        if emp is None:
            self.output(f"No employee found with ID '{emp_id}'.")
            return
        self.output(
            f"Name: {emp['name']} | ID: {emp['employee_id']} | "
            f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
            f"Tenure: {emp['tenure']} months"
        )

    def configure_rules(self):
        if self.rules.prizes and self._confirm(
            "Existing prize rules found. Reset them? (y/n): "
        ):
            self.rules.clear()
        self.rules.interactive_setup(self.input, self.output)

    def run_lottery(self):
        if not self._employee_list():
            self.output("Please import an employee list first.")
            return
        if not self.rules.prizes:
            self.output("Please configure lottery rules first.")
            return

        self.output("")
        self.rules.print_summary()
        if not self._confirm("Confirm and start the draw? (y/n): "):
            self.output("Draw cancelled.")
            return

        try:
            results = self.engine.execute_lottery(
                self._employee_list(), self.rules.get_prizes()
            )
        except ValueError as exc:
            self.output(f"Cannot run lottery: {exc}")
            return

        self.display.set_results(results)
        self.has_results = True
        self.output("")
        self.output("Lottery completed.")

    def view_results(self):
        if not self.has_results:
            self.output("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def fairness_report(self):
        if not self.has_results:
            self.output("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self._employee_list())

    def save_results(self):
        if not self.has_results:
            self.output("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self._employee_list())
        self.output(f"Report saved to: {path}")

    # --------------------------------------------------------- main loop
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_rules,
            "6": self.run_lottery,
            "7": self.view_results,
            "8": self.fairness_report,
            "9": self.save_results,
        }
        while True:
            self.output(MENU)
            choice = self._ask("Select an option: ")
            if choice == "0":
                self.output("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                self.output("Invalid option, please try again.")
                continue
            try:
                action()
            except (KeyboardInterrupt, EOFError):
                self.output("\nOperation interrupted.")
                return


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
