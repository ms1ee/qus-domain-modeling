"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeFormatError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Show employee list statistics
 3. Preview top 10 by length of employment
 4. Query employee by ID
 5. Configure prizes and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report (TXT)
 0. Exit
==============================================================="""


class LotteryApp:
    """Interactive controller that ties the modules together."""

    def __init__(self, input_func=input, output=print):
        self._input = input_func
        self._print = output
        self._manager = EmployeeManager()
        self._engine = LotteryEngine(output=self._print)
        self._display = ResultDisplay()
        self._configurator = RuleConfigurator(input_func=input_func, output=output)
        self._drawn = False

    def run(self):
        self._print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        while True:
            self._print(MENU)
            choice = self._input("Select an option: ").strip()
            if choice == "0":
                self._print("Goodbye.")
                break
            try:
                self._dispatch(choice)
            except EmployeeFormatError as exc:
                self._print(f"错误：{exc}")
            except ValueError as exc:
                self._print(f"Error: {exc}")

    def _dispatch(self, choice):
        if choice == "1":
            self._import_list()
        elif choice == "2":
            if self._require_employees():
                self._manager.print_statistics()
        elif choice == "3":
            if self._require_employees():
                order = self._input("Sort order - enter 'asc' or 'desc' (default desc): ").strip().lower()
                self._manager.preview("asc" if order == "asc" else "desc")
        elif choice == "4":
            if self._require_employees():
                self._query_employee()
        elif choice == "5":
            self._run_lottery()
        elif choice == "6":
            if self._require_results():
                self._display.display_results()
        elif choice == "7":
            if self._require_results():
                self._display.display_fairness_report(self._manager.employees)
        elif choice == "8":
            if self._require_results():
                path = self._display.save_report(self._manager.employees)
                self._print(f"Results saved to: {path}")
        else:
            self._print("Invalid option. Please try again.")

    def _import_list(self):
        path = self._input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        employees = self._manager.import_file(path)
        self._drawn = False
        self._print(f"Import successful. Total employees: {len(employees)}")
        self._manager.print_statistics()

    def _query_employee(self):
        employee_id = self._input("Enter employee ID: ").strip()
        employee = self._manager.query(employee_id)
        if employee is None:
            self._print(f"No employee found with ID: {employee_id}")
            return
        self._print("=== Employee Record ===")
        self._print(f"Name: {employee['name']}")
        self._print(f"Employee ID: {employee['employee_id']}")
        self._print(f"Department: {employee['employee_id'][:2]}")
        self._print(f"Participation points: {employee['score']}")
        self._print(f"Length of employment (months): {employee['tenure']}")

    def _run_lottery(self):
        if not self._require_employees():
            return
        prizes = self._configurator.configure()
        if prizes is None:
            self._print("Lottery cancelled.")
            return
        self._print("Starting the draw...")
        results = self._engine.execute_lottery(self._manager.employees, prizes)
        self._display.set_results(results)
        self._drawn = True
        self._print("Draw completed.")
        self._display.display_results()
        self._display.display_fairness_report(self._manager.employees)

    def _require_employees(self):
        if self._manager.total_count == 0:
            self._print("Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self):
        if not self._drawn or not self._display.has_results():
            self._print("No draw results yet. Please run the lottery first (option 5).")
            return False
        return True


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")


if __name__ == "__main__":
    main()
