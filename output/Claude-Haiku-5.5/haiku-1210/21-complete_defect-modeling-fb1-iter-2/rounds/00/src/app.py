"""Command-line application wiring all modules together."""

from modules.employee_list import EmployeeImportError, EmployeeList
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee list statistics
3. Preview / query employees
4. Configure rules and run lottery
5. View draw results
6. View and save fairness report
7. Save draw results to TXT
0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_list = EmployeeList(self.file_utils)
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_draw = False

    def run(self):
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            try:
                if choice == "1":
                    self.import_list()
                elif choice == "2":
                    self.show_statistics()
                elif choice == "3":
                    self.preview_employees()
                elif choice == "4":
                    self.run_lottery()
                elif choice == "5":
                    self.view_results()
                elif choice == "6":
                    self.view_fairness_report()
                elif choice == "7":
                    self.save_results()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Invalid option, please try again.")
            except EmployeeImportError as exc:
                print(exc)
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")

    # ----- helpers -------------------------------------------------------

    def _require_employees(self):
        if not self.employee_list.is_loaded():
            print("No employee list loaded. Please import one first (option 1).")
            return False
        return True

    def _employee_dicts(self):
        return [e.to_dict() for e in self.employee_list.employees]

    # ----- actions -------------------------------------------------------

    def import_list(self):
        path = input("Path to employee file (CSV/TXT): ").strip().strip('"')
        self.employee_list.import_file(path)
        print("Import successful.")
        print(self.employee_list.format_summary())

    def show_statistics(self):
        if not self._require_employees():
            return
        print(self.employee_list.format_summary())

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: [a]scending or [d]escending (default a): ").strip().lower()
        sort_order = "desc" if order in ("d", "desc", "descending") else "asc"
        print(self.employee_list.format_preview(sort_order))
        emp_id = input("Enter employee ID to query (leave empty to skip): ").strip()
        if emp_id:
            employee = self.employee_list.query(emp_id)
            if employee is None:
                print(f"No employee found with ID: {emp_id}")
            else:
                print(f"Name: {employee.name}")
                print(f"Employee ID: {employee.employee_id}")
                print(f"Department: {employee.department}")
                print(f"Participation points: {employee.participation_points}")
                print(f"Length of employment (months): {employee.length_of_employment}")

    def run_lottery(self):
        if not self._require_employees():
            return
        if not self.rules.configure_interactively():
            return
        results = self.engine.execute_lottery(self._employee_dicts(), self.rules.to_engine_prizes())
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        employees = self._employee_dicts()
        self.display.display_fairness_report(employees)
        answer = input("Save fairness report to TXT? (y/N): ").strip().lower()
        if answer in ("y", "yes"):
            path = self.display.save_report(employees)
            print(f"Fairness report saved to: {path}")

    def save_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        path = self.display.save_results()
        print(f"Draw results saved to: {path}")
