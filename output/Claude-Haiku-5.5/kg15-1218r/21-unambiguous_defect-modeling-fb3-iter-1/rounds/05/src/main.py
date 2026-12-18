"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, ImportFormatError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.models import Employee  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview employees (sorted by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Interactive console application wiring all modules together."""

    def __init__(self, input_func=input) -> None:
        self._input = input_func
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.engine_employees: list[dict] = []
        self.has_draw = False

    def run(self) -> None:
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU)
            try:
                choice = self._input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

    # --------------------------------------------------------------- handlers
    def _import_list(self) -> None:
        path = self._input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except ImportFormatError as exc:
            print(f"错误：{exc}")
            return
        self.has_draw = False
        self.engine_employees = []
        print(f"导入成功，共 {count} 人。")
        self.manager.print_summary()

    def _show_statistics(self) -> None:
        if not self._require_employees():
            return
        self.manager.print_summary()

    def _preview(self) -> None:
        if not self._require_employees():
            return
        order = self._input(
            "Sort by length of employment: 1) ascending 2) descending [1]: "
        ).strip()
        ascending = order != "2"
        label = "ascending" if ascending else "descending"
        print(f"\nTop {EmployeeManager.PREVIEW_SIZE} records sorted by length of employment ({label}):")
        self._print_employee_table(self.manager.preview(ascending))

    def _query(self) -> None:
        if not self._require_employees():
            return
        employee_id = self._input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
            return
        self._print_employee_table([employee])

    def _run_lottery(self) -> None:
        if not self._require_employees():
            return
        from modules.rule_config import RuleConfigurator as Configurator

        rule = Configurator(self._input).configure()
        if rule is None:
            print("Draw cancelled.")
            return
        employees = [employee.to_engine_dict() for employee in self.manager.employees]
        try:
            results = self.engine.execute_lottery(employees, rule.to_engine_prizes())
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        self.display.set_results(results)
        self.engine_employees = employees
        self.has_draw = True
        print("\nDraw completed.")
        self.display.display_results(use_color=True)

    def _view_results(self) -> None:
        if not self._require_draw():
            return
        self.display.display_results(use_color=True)

    def _show_fairness(self) -> None:
        if not self._require_draw():
            return
        self.display.display_fairness_report(self.engine_employees)

    def _save_results(self) -> None:
        if not self._require_draw():
            return
        path = self.display.save_report(self.engine_employees)
        print(f"Results and fairness report saved to: {path}")

    # ---------------------------------------------------------------- helpers
    def _require_employees(self) -> bool:
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_draw(self) -> bool:
        if not self.has_draw:
            print("No draw has been completed yet. Please run the lottery first (option 5).")
            return False
        return True

    @staticmethod
    def _print_employee_table(employees: list[Employee]) -> None:
        if not employees:
            print("No records to display.")
            return
        print(f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':>8}{'Tenure(mo)':>12}")
        for index, employee in enumerate(employees, start=1):
            print(
                f"{index:<5}{employee.name:<14}{employee.employee_id:<14}"
                f"{employee.department:<8}{employee.participation_points:>8}"
                f"{employee.length_of_employment_months:>12}"
            )


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
