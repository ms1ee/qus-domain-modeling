"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys
from typing import Optional

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfig


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and run draw
6. View draw results
7. View fairness report
8. Save results and fairness report to TXT
0. Exit
"""


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ input
    @staticmethod
    def _input(prompt: str) -> str:
        return input(prompt).strip()

    def _confirm(self, prompt: str) -> bool:
        return self._input(f"{prompt} (y/n): ").lower() in ("y", "yes")

    # -------------------------------------------------------------- main loop
    def run(self) -> None:
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_outputs,
        }
        while True:
            print(MENU)
            choice = self._input("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except EOFError:
                print("\nInput closed. Exiting.")
                return
            except KeyboardInterrupt:
                print("\nOperation cancelled.")

    # ----------------------------------------------------------- employee ops
    def import_employees(self) -> None:
        path = self._input("Enter the path of the CSV/text file: ")
        try:
            count = self.employee_manager.import_file(path)
            print(f"Import successful: {count} employee(s) loaded.")
        except EmployeeImportError as exc:
            print(exc)
        except FileNotFoundError:
            print("错误：文件不存在，导入已终止。")
        except ValueError as exc:
            print(f"错误：{exc}。导入已终止。")

    def show_statistics(self) -> None:
        if not self._require_employees():
            return
        print(self.employee_manager.format_statistics())

    def preview_employees(self) -> None:
        if not self._require_employees():
            return
        order = self._input("Sort by length of employment: [a]scending / [d]escending (default d): ").lower()
        order = "asc" if order in ("a", "asc", "ascending") else "desc"
        records = self.employee_manager.preview(order=order, limit=10)
        print(f"=== Preview (top {len(records)}, {'ascending' if order == 'asc' else 'descending'}) ===")
        for index, employee in enumerate(records, start=1):
            self._print_employee(index, employee)

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = self._input("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
        else:
            self._print_employee(1, employee)

    def _print_employee(self, index: int, employee: dict) -> None:
        print(
            f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
            f"Dept: {EmployeeManager.department_of(employee['employee_id'])} | "
            f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
        )

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    # ------------------------------------------------------------- rules/draw
    def configure_and_draw(self) -> None:
        if not self._require_employees():
            return
        while True:
            print("\n-- Rule configuration --")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show rule summary and start draw")
            print("0. Back to main menu")
            choice = self._input("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                if self._review_and_draw():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_prize(self) -> None:
        if len(self.rule_config.prizes) >= RuleConfig.MAX_PRIZES:
            print(f"A maximum of {RuleConfig.MAX_PRIZES} prizes is allowed.")
            return
        name = self._input("Prize name: ")
        try:
            quantity = int(self._input("Number of items (positive integer): "))
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weighting rule: 1) Uniform  2) Points-based  3) Tenure-based")
        rule_choice = self._input("Select weighting rule (1/2/3): ")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        if rule_choice not in rule_map:
            print("Invalid weighting rule.")
            return
        allow_duplicate = self._confirm("Allow repeated wins for this prize?")
        try:
            self.rule_config.add_prize(name, quantity, rule_map[rule_choice], allow_duplicate)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self) -> None:
        self._show_prize_list()
        if not self.rule_config.prizes:
            return
        try:
            index = int(self._input("Enter prize number to remove: ")) - 1
            self.rule_config.remove_prize(index)
            print("Prize removed.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _reorder_prizes(self) -> None:
        self._show_prize_list()
        if len(self.rule_config.prizes) < 2:
            return
        try:
            source = int(self._input("Enter prize number to move: ")) - 1
            target = int(self._input("Enter new position: ")) - 1
            self.rule_config.move_prize(source, target)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _show_prize_list(self) -> None:
        if not self.rule_config.prizes:
            print("No prizes configured.")
            return
        print(self.rule_config.summary())

    def _review_and_draw(self) -> bool:
        if not self.rule_config.is_ready():
            print("No prizes configured.")
            return False
        print(self.rule_config.summary())
        if not self._confirm("Confirm the rules and start the draw?"):
            return False
        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rule_config.to_engine_prizes(),
        )
        self.display.set_results(results)
        self.has_results = True
        print("Draw finished. Use options 6-8 to view or save the results.")
        return True

    # ---------------------------------------------------------------- results
    def view_results(self) -> None:
        if not self.has_results:
            print("No draw results yet. Please run a draw first (option 5).")
            return
        self.display.display_results()

    def view_fairness(self) -> None:
        if not self.has_results:
            print("No draw results yet. Please run a draw first (option 5).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self) -> None:
        if not self.has_results:
            print("No draw results yet. Please run a draw first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main(argv: Optional[list] = None) -> int:
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
