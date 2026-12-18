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
from utils.file_utils import FileUtils  # noqa: E402


MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. View fairness report
8. Save results to TXT file
0. Exit
"""


class LotterySystem:
    """Interactive controller tying all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.results = None

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    break
                action = handlers.get(choice)
                if action is None:
                    print("Invalid option. Please try again.")
                    continue
                action()
            except (KeyboardInterrupt, EOFError):
                print()
                print("Exiting the system.")
                break

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _ensure_employees(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"').strip("'")
        if not path:
            print("No file path provided.")
            return
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            print("Import terminated.")
            return
        except OSError:
            print("无法读取文件，请检查路径是否正确。")
            print("Import terminated.")
            return
        print(f"成功导入 {count} 条员工记录。")
        self._show_statistics()

    def _show_statistics(self):
        if not self._ensure_employees():
            return
        print(self.employee_manager.format_statistics())

    def _preview(self):
        if not self._ensure_employees():
            return
        order = input("Sort by length of employment: 1) ascending  2) descending [1]: ").strip() or "1"
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        rows = self.employee_manager.preview(descending=(order == "2"), limit=10)
        print(EmployeeManager.format_table(rows))

    def _query(self):
        if not self._ensure_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        if not employee_id:
            print("Employee ID cannot be empty.")
            return
        emp = self.employee_manager.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print(EmployeeManager.format_table([emp]))

    def _configure_and_draw(self):
        if not self._ensure_employees():
            return
        prizes = self.configurator.interactive_configure()
        if not prizes:
            print("Lottery configuration cancelled.")
            return
        self.results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(self.results)
        print("Draw completed.")
        self.display.show_results()

    def _view_results(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.show_results()

    def _view_fairness(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if self.results is None:
            print("No draw results to save. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences in Windows terminals
    LotterySystem().run()


if __name__ == "__main__":
    main()
