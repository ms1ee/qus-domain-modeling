"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_configurator import RuleConfigurator
from utils.console import prompt, prompt_yes_no

MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. Show employee list statistics
 3. Preview employee list (top 10 by tenure)
 4. Query employee by ID
 5. Configure prizes and run lottery
 6. View draw results
 7. View fairness report
 8. Save results to TXT file
 0. Exit
"""


class LotterySystem:
    """Interactive command-line controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self._actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_list,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }

    def run(self) -> None:
        while True:
            print(MENU)
            choice = prompt("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = self._actions.get(choice)
            if action is None:
                print("Invalid option. Please try again.")
                continue
            try:
                action()
            except (EmployeeImportError, RuntimeError, ValueError) as exc:
                print(f"Error: {exc}")

    def _require_employees(self) -> None:
        if not self.employee_manager.is_loaded():
            raise RuntimeError("No employee list loaded. Please import one first (option 1).")

    def import_list(self) -> None:
        path = prompt("Path to employee list (CSV/TXT): ").strip('"')
        count = self.employee_manager.import_file(path)
        print(f"Imported {count} employee record(s) from {self.employee_manager.source_file}")
        print(self.employee_manager.format_summary())

    def show_statistics(self) -> None:
        self._require_employees()
        print(self.employee_manager.format_summary())

    def preview_list(self) -> None:
        self._require_employees()
        choice = prompt("Sort by length of employment: 1) ascending  2) descending: ")
        ascending = choice != "2"
        records = self.employee_manager.preview(ascending=ascending)
        order = "ascending" if ascending else "descending"
        print(f"\nTop {len(records)} records by length of employment ({order}):")
        print(EmployeeManager.format_table(records))

    def query_employee(self) -> None:
        self._require_employees()
        employee_id = prompt("Employee ID: ")
        if not employee_id:
            print("Employee ID must not be empty.")
            return
        record = self.employee_manager.find_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print(EmployeeManager.format_table([record]))

    def run_lottery(self) -> None:
        self._require_employees()
        if not self.configurator.configure():
            print("Lottery not started.")
            return
        employees = self.employee_manager.employees
        results = self.engine.execute_lottery(employees, self.configurator.prizes)
        self.display.set_results(results)
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(employees)
        if prompt_yes_no("Save results to a TXT file now? (y/n): "):
            self.save_results()

    def view_results(self) -> None:
        if not self.display.has_results():
            print("No draw results available. Run a lottery first.")
            return
        self.display.display_results()

    def view_fairness_report(self) -> None:
        if not self.display.has_results():
            print("No draw results available. Run a lottery first.")
            return
        self._require_employees()
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self.display.has_results():
            raise ValueError("No draw results to save. Run a lottery first.")
        self._require_employees()
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main() -> None:
    LotterySystem().run()


if __name__ == "__main__":
    main()
