"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils


class LotteryApp:
    """Interactive menu-driven application."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.has_results = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt)

    def _print_menu(self):
        print("\n==============================================")
        print("  Cheng Qingdao District 1 Lottery System")
        print("==============================================")
        print("1. Import employee list")
        print("2. Show summary statistics")
        print("3. Preview records (top 10 by length of employment)")
        print("4. Query employee by ID")
        print("5. Configure lottery rules and run draw")
        print("6. View draw results")
        print("7. View fairness report")
        print("8. Save results and report to TXT")
        print("0. Exit")

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def import_employees(self):
        path = self._ask("Enter the employee list file path (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path provided.")
            return
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        self.manager.print_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        self.manager.print_summary()

    def preview(self):
        if not self._require_employees():
            return
        order = self._ask("Sort order - 1: ascending, 2: descending [1]: ").strip()
        order_key = "desc" if order == "2" else "asc"
        rows = self.manager.preview(order=order_key, limit=10)
        label = "ascending" if order_key == "asc" else "descending"
        print(f"\nTop {len(rows)} records by length of employment ({label}):")
        self._print_rows(rows)

    def query(self):
        if not self._require_employees():
            return
        emp_id = self._ask("Enter employee ID: ").strip()
        emp = self.manager.query_by_id(emp_id)
        if emp is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        self._print_rows([emp])

    def run_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("Draw cancelled.")
            return
        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_report(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results available. Please run a draw first.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    @staticmethod
    def _print_rows(rows):
        header = f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for idx, emp in enumerate(rows, start=1):
            print(
                f"{idx:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{emp['employee_id'][:2]:<6}{emp['score']:<10}{emp['tenure']:<10}"
            )

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_report,
        }
        while True:
            self._print_menu()
            choice = self._ask("Select an option: ").strip()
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
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
