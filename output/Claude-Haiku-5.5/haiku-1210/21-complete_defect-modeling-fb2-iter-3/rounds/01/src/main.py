"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeImportError, EmployeeListManager  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import ask, enable_ansi_on_windows, format_table  # noqa: E402

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show summary statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Coordinates user interaction with the lottery modules."""

    def __init__(self):
        self.employee_manager = EmployeeListManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.last_config = None
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.employee_manager.is_loaded():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def import_employees(self):
        path = ask("Enter the path of the employee list file (CSV/TXT): ")
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as error:
            print(f"错误：{error}")
            return
        except FileNotFoundError as error:
            print(f"错误：{error}")
            return
        print(f"Import successful. Total records: {len(employees)}")
        self.show_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        summary = self.employee_manager.compute_summary()
        print("\n== Summary Statistics ==")
        print(f"Total people: {summary['total_people']}")
        print("Department headcount ratios:")
        rows = [
            [dept["code"], dept["headcount"], f"{dept['ratio'] * 100:.2f}%"]
            for dept in summary["departments"]
        ]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        print("Participation points:")
        print(f"  Maximum: {summary['max_points']}")
        print(f"  Minimum: {summary['min_points']}")
        print(f"  Average: {summary['average_points']:.2f}")

    def preview(self):
        if not self._require_employees():
            return
        order = ask("Sort by length of employment: 1) ascending  2) descending: ")
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        records = self.employee_manager.preview(descending=(order == "2"))
        rows = [
            [index, e["name"], e["employee_id"], e["score"], e["tenure"]]
            for index, e in enumerate(records, start=1)
        ]
        print(format_table(["Index", "Name", "Employee ID", "Points", "Tenure (months)"], rows))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(format_table(
            ["Name", "Employee ID", "Points", "Tenure (months)"],
            [[employee["name"], employee["employee_id"], employee["score"], employee["tenure"]]],
        ))

    def run_lottery(self):
        if not self._require_employees():
            return
        config = self.configurator.configure(len(self.employee_manager.employees))
        if config is None:
            return
        if config["repeat_risk"]:
            print("Note: repeated winners are possible under the configured rules.")
        results = self.engine.execute_lottery(self.employee_manager.employees, config["prizes"])
        self.display.set_results(results)
        self.last_config = config
        self.has_draw = True
        print("Lottery completed. Use options 6 and 7 to view results and the fairness report.")

    def view_results(self):
        if not self.has_draw:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.has_draw:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.has_draw:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    enable_ansi_on_windows()
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")


if __name__ == "__main__":
    main()
