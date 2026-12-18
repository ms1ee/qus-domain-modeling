"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeImportError, EmployeeManager, format_employee_table
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show summary statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run draw
6. View draw results
7. View fairness report
8. Save results and report to TXT
0. Exit
"""


class LotteryApp:
    """Holds application state and dispatches menu actions."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.prizes = []
        self.has_draw = False

    @property
    def employees(self) -> list:
        return self.employee_manager.employees

    def run(self) -> None:
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            actions = {
                "1": self.import_employees,
                "2": self.show_summary,
                "3": self.preview,
                "4": self.query_employee,
                "5": self.run_draw,
                "6": self.view_results,
                "7": self.view_fairness,
                "8": self.save_report,
            }
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    def _require_employees(self) -> bool:
        if not self.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def import_employees(self) -> None:
        path = input("Enter the path of the employee file (CSV/text): ")
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Import successful: {len(employees)} record(s) loaded.")
        print(self.employee_manager.format_summary())

    def show_summary(self) -> None:
        if not self._require_employees():
            return
        print(self.employee_manager.format_summary())

    def preview(self) -> None:
        if not self._require_employees():
            return
        order = input("Sort by tenure - (a)scending or (d)escending? [a/d]: ").strip().lower()
        ascending = order != "d"
        records = self.employee_manager.preview_by_tenure(ascending=ascending, limit=10)
        label = "ascending" if ascending else "descending"
        print(f"Top {len(records)} records sorted by tenure ({label}):")
        for line in format_employee_table(records):
            print(line)

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self.employee_manager.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("Employee found:")
        for line in format_employee_table([emp]):
            print(line)

    def run_draw(self) -> None:
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure(len(self.employees))
        if prizes is None:
            return
        self.prizes = prizes
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("Draw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.employees)

    def view_results(self) -> None:
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_results()

    def view_fairness(self) -> None:
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employees)

    def save_report(self) -> None:
        if not self._require_employees():
            return
        if not self.has_draw:
            print("Warning: no draw has been executed; the report will contain no results.")
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
