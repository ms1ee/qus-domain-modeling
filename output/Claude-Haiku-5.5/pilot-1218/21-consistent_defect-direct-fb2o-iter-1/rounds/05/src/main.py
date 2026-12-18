"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview records (top 10 by tenure)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results to TXT file
0. Exit
"""


class LotterySystem:
    """Coordinates the interactive workflow."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option.")
                continue
            try:
                handler()
            except EmployeeImportError as exc:
                print(f"错误：{exc}")
            except (OSError, ValueError) as exc:
                print(f"Error: {exc}")

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _import_list(self):
        path = input("Enter the path of the employee CSV/text file: ").strip()
        employees = self.employee_manager.import_file(path)
        print(f"Imported {len(employees)} employee record(s) successfully.")
        self._print_statistics()

    def _show_statistics(self):
        if not self._require_employees():
            return
        self._print_statistics()

    def _print_statistics(self):
        summary = self.employee_manager.summary()
        print("\n===== Employee Statistics =====")
        print(f"Total number of people: {summary['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept, info in summary["departments"].items():
            print(f"  Department {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        score = summary["score"]
        print("Participation points distribution:")
        print(f"  Maximum: {score['max']}")
        print(f"  Minimum: {score['min']}")
        print(f"  Average: {score['avg']:.2f}")
        print("")

    def _preview(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure (asc/desc) [desc]: ").strip().lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        rows = self.employee_manager.preview(order=order, limit=10)
        self._print_table(rows)

    def _query(self):
        if not self._require_employees():
            return
        emp_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(emp_id)
        if employee is None:
            print(f"No employee found with ID {emp_id}.")
            return
        self._print_table([employee])

    def _print_table(self, rows):
        headers = ["Name", "Employee ID", "Points", "Tenure (months)"]
        data = [[r["name"], r["employee_id"], str(r["score"]), str(r["tenure"])] for r in rows]
        widths = [len(h) for h in headers]
        for row in data:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        fmt = "  ".join(f"{{:<{w}}}" for w in widths)
        print(fmt.format(*headers))
        print("  ".join("-" * w for w in widths))
        for row in data:
            print(fmt.format(*row))

    def _run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            return
        prizes = self.configurator.adjust_order(prizes)
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("Lottery draw completed.")

    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def _view_fairness(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
