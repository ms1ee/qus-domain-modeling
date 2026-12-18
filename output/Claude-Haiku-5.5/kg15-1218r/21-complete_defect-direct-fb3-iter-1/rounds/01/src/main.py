"""Entry point: interactive command-line interface for the lottery system."""

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import RuleConfigurator
from modules.result_display import ResultDisplay, format_employee_rows
from utils.console import enable_ansi, prompt
from utils.file_utils import FileUtils

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview / query employees
4. Configure prizes and run lottery
5. View draw results
6. View fairness report
7. Save results and report (TXT)
0. Exit
"""


class LotteryApp:
    """Coordinates the menu flow between the modules."""

    def __init__(self):
        enable_ansi()
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.results = None

    def run(self):
        while True:
            print(MENU)
            choice = prompt("Select an option: ")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.employee_manager.show_statistics()
            elif choice == "3":
                self.preview_or_query()
            elif choice == "4":
                self.configure_and_draw()
            elif choice == "5":
                self.view_results()
            elif choice == "6":
                self.view_fairness()
            elif choice == "7":
                self.save_report()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def import_employees(self):
        path = prompt("Enter the path of the employee file (CSV/TXT): ").strip('"').strip("'")
        try:
            records = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Import successful: {len(records)} record(s) loaded.")
        self.employee_manager.show_statistics()

    def preview_or_query(self):
        if not self._require_employees():
            return
        print("\n1. Preview top 10 by length of employment")
        print("2. Query employee by ID")
        choice = prompt("Select an option: ")
        if choice == "1":
            order = prompt("Sort order: 1) descending  2) ascending [1]: ") or "1"
            descending = order != "2"
            rows = self.employee_manager.preview(descending=descending)
            print("\n" + "\n".join(format_employee_rows(rows)))
        elif choice == "2":
            employee_id = prompt("Enter employee ID: ")
            emp = self.employee_manager.find_by_id(employee_id)
            if emp is None:
                print("Employee not found.")
            else:
                print(f"Name: {emp['name']}")
                print(f"Employee ID: {emp['employee_id']}")
                print(f"Points: {emp['score']}")
                print(f"Length of employment (months): {emp['tenure']}")
        else:
            print("Invalid option.")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.run_interactive(len(self.employee_manager.employees))
        if prizes is None:
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.results = results
        self.display.set_results(results)
        print("\nDraw finished.")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def view_fairness(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_report(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")


if __name__ == "__main__":
    main()
