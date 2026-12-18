"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeImportError, EmployeeListManager
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.console import ask, format_table

MENU = """
========== Main Menu ==========
1. Import employee list (CSV/TXT)
2. Show employee summary statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Show fairness report
8. Save results and fairness report to TXT
0. Exit
"""


class LotterySystem:
    """Coordinates the menu-driven workflow."""

    def __init__(self):
        self.employee_manager = EmployeeListManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self) -> None:
        print("=== Cheng Qingdao District 1 Lottery System ===")
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def import_list(self) -> None:
        path = ask("Path to employee list file: ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Imported {count} employee record(s) from {path}.")
        print(self.employee_manager.format_summary())

    def show_summary(self) -> None:
        if not self._require_employees():
            return
        print(self.employee_manager.format_summary())

    def preview(self) -> None:
        if not self._require_employees():
            return
        order = ask("Sort by length of employment: 1) ascending  2) descending: ")
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        descending = order == "2"
        records = self.employee_manager.preview(descending=descending)
        label = "descending" if descending else "ascending"
        print(f"Top {len(records)} records by length of employment ({label}):")
        rows = [
            [e["name"], e["employee_id"], e["score"], e["tenure"]]
            for e in records
        ]
        print(format_table(["Name", "Employee ID", "Points", "Tenure (months)"], rows))

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = ask("Employee ID: ")
        emp = self.employee_manager.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(format_table(
            ["Name", "Employee ID", "Points", "Tenure (months)"],
            [[emp["name"], emp["employee_id"], emp["score"], emp["tenure"]]],
        ))

    def run_lottery(self) -> None:
        if not self._require_employees():
            return
        configurator = LotteryConfigurator()
        prizes = configurator.configure()
        if prizes is None:
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    def view_results(self) -> None:
        if not self.has_results:
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_results()

    def show_fairness_report(self) -> None:
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results available. Please run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main() -> None:
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
