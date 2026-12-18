"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_config import LotteryConfig
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Employee list statistics
 3. Preview employees (top 10)
 4. Query employee by ID
 5. Configure prizes and run draw
 6. View draw results
 7. Fairness report
 8. Save results to TXT file
 0. Exit
----------------------------------------------"""


class LotteryApp:
    """Interactive controller that wires together all modules."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_list,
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
            try:
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option. Please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

    # ----- Employee list management -------------------------------------

    def import_list(self):
        path = input("Enter the employee file path (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path entered. Import cancelled.")
            return
        try:
            count = self.employee_manager.import_file(path)
        except ImportFormatError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止。")
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        print(self.employee_manager.format_summary())

    def show_statistics(self):
        if not self._require_employees():
            return
        print(self.employee_manager.format_summary())

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: (a)scending or (d)escending? [a]: ").strip().lower()
        descending = order in ("d", "desc", "descending")
        rows = self.employee_manager.preview(descending=descending)
        order_text = "descending" if descending else "ascending"
        print(f"\nTop {len(rows)} records sorted by length of employment ({order_text}):")
        self._print_employee_table(rows)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        if not employee_id:
            print("Employee ID cannot be empty.")
            return
        record = self.employee_manager.find_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        self._print_employee_table([record])

    # ----- Lottery -------------------------------------------------------

    def run_draw(self):
        if not self._require_employees():
            return
        confirmed = self.config.configure()
        if not confirmed:
            print("Draw cancelled. Rules were not confirmed.")
            return
        employees = self.employee_manager.employees
        results = self.engine.execute_lottery(employees, self.config.get_engine_prizes())
        self.display.set_results(results)
        self.has_results = True
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if not self.has_results:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results available. Nothing to save.")
            return
        self.display.save_report(self.employee_manager.employees)

    # ----- Helpers -------------------------------------------------------

    def _require_employees(self):
        if not self.employee_manager.has_employees():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    @staticmethod
    def _print_employee_table(rows):
        header = f"{'No.':<5}{'Name':<16}{'Employee ID':<16}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
        print(header)
        print("-" * len(header))
        for idx, record in enumerate(rows, start=1):
            print(
                f"{idx:<5}{record['name']:<16}{record['employee_id']:<16}"
                f"{record['employee_id'][:2]:<6}{record['score']:>8}{record['tenure']:>11}"
            )


def main():
    try:
        LotteryApp().run()
    except Exception as exc:  # last-resort guard for unexpected failures
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
