"""Command-line interface wiring all modules together."""

from modules.employee_manager import EmployeeManager
from modules.rule_config import RuleConfigurator, ask_yes_no
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import DataFormatError, FileUtils

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save results and report to TXT
0. Exit
"""


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.has_results = False

    def run(self):
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        while True:
            print(MENU)
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

            if choice == "1":
                self._import_employees()
            elif choice == "2":
                self._show_statistics()
            elif choice == "3":
                self._preview()
            elif choice == "4":
                self._query()
            elif choice == "5":
                self._run_draw()
            elif choice == "6":
                self._view_results()
            elif choice == "7":
                self._show_fairness()
            elif choice == "8":
                self._save_outputs()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import one first (option 1).")
            return False
        return True

    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.load_from_file(path)
        except DataFormatError as error:
            print(f"导入失败：{error} 导入已终止。")
            return
        except OSError as error:
            print(f"导入失败：无法读取文件（{error}）。导入已终止。")
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        print(self.manager.format_summary())

    def _show_statistics(self):
        if self._require_employees():
            print(self.manager.format_summary())

    def _preview(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment - ascending or descending? (a/d): ").strip().lower()
        descending = order != "a"
        records = self.manager.preview(descending=descending, limit=10)
        label = "descending" if descending else "ascending"
        print(f"=== Top {len(records)} by length of employment ({label}) ===")
        print(f"  {'Name':<16}{'Employee ID':<14}{'Points':<8}{'Tenure(m)'}")
        for employee in records:
            print(f"  {employee['name']:<16}{employee['employee_id']:<14}"
                  f"{employee['score']:<8}{employee['tenure']}")

    def _query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("=== Employee Record ===")
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {self.manager.department_of(employee['employee_id'])}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} month(s)")

    def _run_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            print("No prizes configured. Returning to menu.")
            return
        if ask_yes_no("Adjust the drawing order of prizes?"):
            prizes = self.configurator.reorder(prizes)
        print(self.configurator.summary(prizes))
        if not ask_yes_no("Confirm the rules and start the draw?"):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("Draw finished. Use options 6-8 to view or save the results.")
        self.display.display_results()

    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_outputs(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        try:
            path = self.display.save_report(self.manager.employees)
        except OSError as error:
            print(f"Failed to save report: {error}")
            return
        print(f"Report saved to: {path}")
