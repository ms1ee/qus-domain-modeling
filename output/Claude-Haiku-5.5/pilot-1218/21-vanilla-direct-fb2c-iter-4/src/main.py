"""Entry point: Cheng Qingdao District 1 Lottery System (command-line interface)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportValidationError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU_TEXT = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
 1. Import employee list
 2. View employee list statistics
 3. Preview records (top 10 by length of employment)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. View fairness report
 8. Save results and fairness report (TXT)
 0. Exit
==========================================
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }
        while True:
            try:
                print(MENU_TEXT)
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option. Please try again.")
                    continue
                handler()
            except ImportValidationError as exc:
                print(f"Error: {exc}")
            except (FileNotFoundError, ValueError, OSError) as exc:
                print(f"Error: {exc}")
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break

    def _require_employees(self):
        if not self.employee_manager.has_data():
            print("Please import the employee list first (option 1).")
            return False
        return True

    def import_employees(self):
        path = input("Enter the employee file path (CSV/text): ").strip().strip('"').strip("'")
        count = self.employee_manager.import_file(path)
        print(f"Import successful. {count} employee(s) loaded.")
        self.employee_manager.print_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.employee_manager.print_statistics()

    def preview_records(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: 1) Ascending  2) Descending: ").strip()
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        records = self.employee_manager.preview(descending=(order == "2"))
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Points':<9}{'Tenure(months)':<14}")
        for index, employee in enumerate(records, start=1):
            print(f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                  f"{employee['score']:<9}{employee['tenure']:<14}")

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID: {employee_id}")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def run_lottery(self):
        if not self._require_employees():
            return
        employees = self.employee_manager.employees
        confirmed = self.rule_config.configure_interactively(employee_count=len(employees))
        if not confirmed:
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(employees, self.rule_config.get_prizes())
        self.display.set_results(results)
        self.has_draw = True
        print()
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
