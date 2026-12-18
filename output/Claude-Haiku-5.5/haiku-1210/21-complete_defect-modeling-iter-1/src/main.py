"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. Show employee list summary
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure prizes and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report (TXT)
 0. Exit
========================================"""


class LotteryApp:
    """Interactive controller that wires all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.has_results = False

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\nOperation cancelled.")
            except Exception as exc:  # keep the application running on unexpected errors
                print(f"Error: {exc}")

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first (option 5).")
            return False
        return True

    def _import_list(self):
        path = input("Enter the employee file path (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        self.employees = employees
        self.has_results = False
        print(f"Import successful: {len(employees)} employees loaded.")
        self.manager.print_summary(self.employees)

    def _show_summary(self):
        if not self._require_employees():
            return
        self.manager.print_summary(self.employees)

    def _preview(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure: 1) ascending  2) descending [1]: ").strip()
        ascending = order != "2"
        self.manager.print_preview(self.employees, ascending)

    def _query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.query_by_id(self.employees, employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            self.manager.print_employee(employee)

    def _configure_and_draw(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure_interactively()
        if prizes is None:
            print("Lottery configuration cancelled.")
            return
        print("Starting the lottery...")
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("Lottery completed.")
        self.display.display_results()

    def _view_results(self):
        if not self._require_results():
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self._require_results():
            return
        self.display.display_fairness_report(self.employees)

    def _save_results(self):
        if not self._require_results():
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
