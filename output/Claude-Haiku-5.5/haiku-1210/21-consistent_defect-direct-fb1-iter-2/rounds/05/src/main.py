import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, ImportFailure  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU_ITEMS = [
    "Import employee list",
    "Show employee summary",
    "Preview employees (sorted by length of employment)",
    "Query employee by ID",
    "Configure rules and run lottery",
    "View lottery results",
    "View fairness report",
    "Save results and fairness report to TXT",
    "Exit",
]


class LotteryApp:
    """Interactive command-line controller for the lottery system."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.employees = []
        self.results = None

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _print_menu(self):
        print("\n==============================================")
        print(" Cheng Qingdao District 1 Lottery System")
        print("==============================================")
        for idx, item in enumerate(MENU_ITEMS, 1):
            print(f" {idx}. {item}")
        print("==============================================")

    # ------------------------------------------------------------------ #
    # Menu actions
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
        try:
            employees = self.employee_manager.import_file(path)
        except ImportFailure as exc:
            print(exc)
            return
        except (OSError, ValueError) as exc:
            print(f"错误：无法读取文件（{exc}）。导入已终止。")
            return
        self.employees = employees
        self.results = None
        self.display.set_results({})
        print(f"Import successful: {len(employees)} employees loaded.")

    def show_summary(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        for line in self.employee_manager.build_summary_lines():
            print(line)

    def preview(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        order = self._ask("Sort order - 'desc' (longest first) or 'asc' (shortest first) [desc]: ").lower()
        if order not in ("asc", "desc"):
            order = "desc"
        records = self.employee_manager.preview(order=order, limit=10)
        print(f"Top {len(records)} records sorted by length of employment ({order}):")
        for line in EmployeeManager.format_table(records):
            print(line)

    def query_employee(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        emp_id = self._ask("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(emp_id)
        if employee is None:
            print(f"Employee with ID '{emp_id}' not found.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['department']}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} months")

    def run_lottery(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        prizes = self.configurator.configure(self.employees)
        if not prizes:
            return
        results = self.engine.execute_lottery(self.employees, prizes)
        self.results = results
        self.display.set_results(results)
        print("\nDraw completed. Results:")
        self.display.display_results(use_color=True)

    def view_results(self):
        if not self.results:
            print("No lottery results available. Please run the lottery first.")
            return
        self.display.display_results(use_color=True)

    def view_fairness(self):
        if not self.results:
            print("No lottery results available. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self.results:
            print("No lottery results available. Please run the lottery first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results saved to: {path}")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            self._print_menu()
            choice = self._ask("Select an option: ")
            if choice == "9":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the program.")


if __name__ == "__main__":
    main()
