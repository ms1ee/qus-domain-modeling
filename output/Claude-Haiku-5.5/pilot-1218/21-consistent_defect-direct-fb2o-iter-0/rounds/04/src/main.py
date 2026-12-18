"""Entry point of the Cheng Qingdao District 1 Lottery System (command line)."""

import os

from modules.employee_manager import EmployeeManager, ImportTerminatedError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results to TXT
0. Exit
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self) -> None:
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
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
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------ employee ops
    def import_employees(self) -> None:
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip()
        try:
            count = self.employee_manager.load_from_file(path)
        except ImportTerminatedError as exc:
            print(str(exc))
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        self.show_statistics()

    def show_statistics(self) -> None:
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        stats = self.employee_manager.compute_statistics()
        print("\n==== Employee Statistics ====")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in stats["departments"]:
            print(f"  Dept {dept['department']}: {dept['count']} ({dept['ratio']:.2%})")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']}")

    def preview_records(self) -> None:
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        order = input("Sort by length of employment: 1. Ascending  2. Descending: ").strip()
        if order not in ("1", "2"):
            print("Invalid option.")
            return
        rows = self.employee_manager.preview("asc" if order == "1" else "desc", limit=10)
        print(f"\n{'Name':<16}{'Employee ID':<14}{'Points':>8}{'Tenure(months)':>16}")
        for row in rows:
            print(f"{row['name']:<16}{row['employee_id']:<14}{row['score']:>8}{row['tenure']:>16}")

    def query_employee(self) -> None:
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee with ID '{employee_id}' was found.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {EmployeeManager.get_department(employee['employee_id'])}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} months")

    # ---------------------------------------------------------------- lottery
    def run_lottery(self) -> None:
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        prizes = self.rule_configurator.configure_interactive()
        if prizes is None:
            print("Lottery cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Lottery failed: {exc}")
            return
        self.display.set_results(results)
        self.has_draw = True
        print("Results are ready. Use options 6-8 to view or save them.")

    def view_results(self) -> None:
        if not self.has_draw:
            print("No draw has been run yet.")
            return
        self.display.display_results()

    def view_fairness_report(self) -> None:
        if not self.has_draw:
            print("No draw has been run yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self.has_draw:
            print("No draw has been run yet.")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
        except OSError as exc:
            print(f"Failed to save results: {exc}")
            return
        print(f"Results saved to: {path}")


def main() -> None:
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences in Windows terminals
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
