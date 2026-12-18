"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import (  # noqa: E402
    WEIGHT_RULE_LABELS,
    WEIGHT_RULE_MENU,
    RuleConfig,
    RuleConfigError,
)


class LotteryApp:
    """Interactive menu driving the lottery workflow."""

    def __init__(self) -> None:
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _ask(message: str) -> str:
        try:
            return input(message).strip()
        except EOFError:
            return "0"

    def _ask_yes_no(self, message: str) -> bool:
        while True:
            answer = self._ask(f"{message} (y/n): ").lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self) -> bool:
        if not self.has_results:
            print("No draw results yet. Please run a draw first (option 5).")
            return False
        return True

    # ------------------------------------------------------- menu actions
    def import_employees(self) -> None:
        path = self._ask("Enter the employee file path (CSV/TXT): ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败: {exc}")
            return
        print(f"Import successful: {count} employee(s) loaded.")
        for line in self.employee_manager.summary_lines():
            print(line)

    def show_summary(self) -> None:
        if not self._require_employees():
            return
        for line in self.employee_manager.summary_lines():
            print(line)

    def preview(self) -> None:
        if not self._require_employees():
            return
        order = self._ask("Sort by tenure: [a] ascending / [d] descending: ").lower()
        descending = order.startswith("d")
        for line in self.employee_manager.preview_lines(descending):
            print(line)

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(
            f"Name: {emp['name']} | ID: {emp['employee_id']} | Points: {emp['score']} | "
            f"Tenure: {emp['tenure']} months"
        )

    def configure_and_draw(self) -> None:
        if not self._require_employees():
            return
        self.rule_config = RuleConfig()
        employee_count = len(self.employee_manager.employees)

        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Change prize order")
            print("3. Remove prize")
            print("4. Finish configuration and review")
            print("0. Cancel")
            choice = self._ask("Select: ")

            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._reorder_prizes()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                if not self.rule_config.get_prizes():
                    print("Please add at least one prize.")
                    continue
                for line in self.rule_config.summary_lines(employee_count):
                    print(line)
                if self._ask_yes_no("Confirm and start the draw?"):
                    self._run_draw()
                    return
            elif choice == "0":
                print("Draw cancelled.")
                return
            else:
                print("Invalid option.")

    def _add_prize(self) -> None:
        if self.rule_config.is_full():
            print("Maximum number of prizes reached.")
            return
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Number of items (positive integer): ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weight rule:")
        for key, rule in WEIGHT_RULE_MENU.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
        rule_choice = self._ask("Select weight rule: ")
        if rule_choice not in WEIGHT_RULE_MENU:
            print("Invalid weight rule.")
            return
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.rule_config.add_prize(name, quantity, WEIGHT_RULE_MENU[rule_choice], allow_duplicate)
            print(f"Prize '{name.strip()}' added.")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def _show_prize_list(self) -> None:
        for index, prize in enumerate(self.rule_config.get_prizes(), start=1):
            print(f"  {index}. {prize['name']} (quantity: {prize['quantity']})")

    def _reorder_prizes(self) -> None:
        prizes = self.rule_config.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        self._show_prize_list()
        try:
            src = int(self._ask("Move prize number: ")) - 1
            dst = int(self._ask("To position: ")) - 1
            self.rule_config.move_prize(src, dst)
            print("Prize order updated.")
        except (ValueError, RuleConfigError):
            print("Invalid position.")

    def _remove_prize(self) -> None:
        prizes = self.rule_config.get_prizes()
        if not prizes:
            print("No prizes to remove.")
            return
        self._show_prize_list()
        try:
            index = int(self._ask("Prize number to remove: ")) - 1
            removed = self.rule_config.remove_prize(index)
            print(f"Removed prize '{removed['name']}'.")
        except (ValueError, RuleConfigError):
            print("Invalid position.")

    def _run_draw(self) -> None:
        prizes = self.rule_config.get_prizes()
        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("Draw process finished.")

    def view_results(self) -> None:
        if not self._require_results():
            return
        self.display.display_results()

    def fairness_report(self) -> None:
        if not self._require_results():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self._require_results():
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # ----------------------------------------------------------- main loop
    def run(self) -> None:
        print("=== Cheng Qingdao District 1 Lottery System ===")
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.fairness_report,
            "8": self.save_results,
        }
        while True:
            print("\n=== Main Menu ===")
            print("1. Import employee list")
            print("2. Show employee summary")
            print("3. Preview employees (top 10 by tenure)")
            print("4. Query employee by ID")
            print("5. Configure rules and run draw")
            print("6. View draw results")
            print("7. Fairness report")
            print("8. Save results and report to TXT")
            print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
