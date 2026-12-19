"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, ListImportError  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import ask, ask_choice, print_title  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


class LotterySystem:
    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.result_display = ResultDisplay(self.file_utils)
        self.engine = LotteryEngine()
        self.has_draw = False

    def print_menu(self):
        print_title("Cheng Qingdao District 1 Lottery System")
        print("1. Import employee list")
        print("2. Show statistics")
        print("3. Preview list (top 10 by tenure)")
        print("4. Query employee by ID")
        print("5. Configure lottery and draw")
        print("6. View draw results")
        print("7. View fairness report")
        print("8. Save results and fairness report (TXT)")
        print("0. Exit")

    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_list,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_report,
        }
        while True:
            self.print_menu()
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()
            print()

    # ------------------------------------------------------------ helpers
    def _require_employees(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _require_draw(self):
        if not self.has_draw:
            print("No draw results yet. Please run a lottery first.")
            return False
        return True

    @staticmethod
    def _print_employee_table(records):
        print(f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':<8}{'Tenure(mo)':<12}")
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:<5}{employee['name']:<14}{employee['employee_id']:<14}"
                f"{employee['employee_id'][:2]:<8}{employee['score']:<8}{employee['tenure']:<12}"
            )

    # ------------------------------------------------------------ actions
    def import_list(self):
        path = ask("Enter the path of the employee list file (CSV/TXT): ").strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except ListImportError as exc:
            print(f"导入终止: {exc}")
            return
        print(f"Import successful: {count} employees loaded.")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        stats = self.employee_manager.get_statistics()
        print("=== Employee Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept in stats["departments"]:
            print(f"  {dept['code']}: {dept['headcount']} ({dept['ratio'] * 100:.2f}%)")
        points = stats["points"]
        print("Participation points distribution:")
        print(f"  Maximum: {points['max']}")
        print(f"  Minimum: {points['min']}")
        print(f"  Average: {points['average']:.2f}")

    def preview_list(self):
        if not self._require_employees():
            return
        order = ask_choice("Sort by tenure: 1) ascending  2) descending [1/2]: ", ["1", "2"])
        records = self.employee_manager.top_by_tenure(descending=(order == "2"), limit=10)
        self._print_employee_table(records)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        configurator = LotteryConfigurator()
        configurator.configure_interactively()
        configurator.reorder_interactively()
        print(configurator.summary_text())

        if not configurator.confirm():
            print("Draw cancelled.")
            return

        print("Starting draw...")
        results = self.engine.execute_lottery(
            self.employee_manager.employees, configurator.get_prizes()
        )
        self.result_display.set_results(results)
        self.has_draw = True
        print("Draw finished.")
        self.result_display.display_results()

    def view_results(self):
        if not self._require_draw():
            return
        self.result_display.display_results()

    def view_fairness(self):
        if not self._require_draw():
            return
        self.result_display.display_fairness_report(self.employee_manager.employees)

    def save_report(self):
        if not self._require_draw():
            return
        path = self.result_display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
