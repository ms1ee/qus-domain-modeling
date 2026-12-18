"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys
from typing import Callable

from modules.employee_list import PREVIEW_SIZE, EmployeeImportError, EmployeeList
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import (
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULES,
    LotteryRule,
)
from modules.result_display import ResultDisplay

MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and draw
6. View draw results
7. Show fairness report
8. Save results to TXT file
0. Exit
"""


class LotteryApp:
    """Interactive console application."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        self._input = input_func
        self.employees = EmployeeList()
        self.display = ResultDisplay()
        self.engine = LotteryEngine()

    # ----------------------------------------------------------- utilities
    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    def run(self) -> None:
        """Main menu loop."""
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_statistics()
                elif choice == "3":
                    self.preview_employees()
                elif choice == "4":
                    self.query_employee()
                elif choice == "5":
                    self.configure_and_draw()
                elif choice == "6":
                    self.display.display_results()
                elif choice == "7":
                    self.show_fairness_report()
                elif choice == "8":
                    self.save_results()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return

    # -------------------------------------------------------- employee list
    def import_employees(self) -> None:
        path = self._ask("Enter the employee list file path (CSV/TXT): ").strip().strip('"').strip("'")
        if not path:
            print("No file path provided.")
            return
        try:
            self.employees.import_from_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"Imported {self.employees.total_count} employees from {path}.")
        self.show_statistics()

    def _require_list(self) -> bool:
        if not self.employees.is_loaded():
            print("Please import an employee list first.")
            return False
        return True

    def show_statistics(self) -> None:
        if not self._require_list():
            return
        summary = self.employees.get_summary()
        print("\n=== Employee Statistics ===")
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for code, count, ratio in summary["department_ratios"]:
            print(f"  Department {code}: {count} ({ratio * 100:.2f}%)")
        print("Participation points:")
        print(f"  Maximum: {summary['max']}")
        print(f"  Minimum: {summary['min']}")
        print(f"  Average: {summary['avg']:.2f}")

    def preview_employees(self) -> None:
        if not self._require_list():
            return
        order = self._ask("Sort by length of employment: 1) descending  2) ascending: ").strip()
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        rows = self.employees.preview(descending=(order == "1"))
        print(f"\n=== Preview (top {PREVIEW_SIZE} by length of employment) ===")
        for index, e in enumerate(rows, start=1):
            print(
                f"  {index}. {e.name} | ID: {e.employee_id} | Dept: {e.department_code} | "
                f"Points: {e.participation_points} | Months: {e.length_of_employment_months}"
            )

    def query_employee(self) -> None:
        if not self._require_list():
            return
        employee_id = self._ask("Enter employee ID: ").strip()
        employee = self.employees.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("=== Employee Details ===")
        print(f"  Name: {employee.name}")
        print(f"  Employee ID: {employee.employee_id}")
        print(f"  Department: {employee.department_code}")
        print(f"  Participation points: {employee.participation_points}")
        print(f"  Length of employment: {employee.length_of_employment_months} months")

    # ------------------------------------------------------- rule configuration
    def configure_and_draw(self) -> None:
        if not self._require_list():
            return
        rule = LotteryRule()
        while True:
            self._print_prizes(rule)
            print("  1. Add prize   2. Remove prize   3. Move prize   4. Finish configuration   0. Cancel")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                self._add_prize(rule)
            elif choice == "2":
                self._remove_prize(rule)
            elif choice == "3":
                self._move_prize(rule)
            elif choice == "4":
                if rule.total_prizes == 0:
                    print("Please add at least one prize.")
                    continue
                break
            elif choice == "0":
                print("Draw cancelled.")
                return
            else:
                print("Invalid option.")

        print()
        for line in rule.summary_lines():
            print(line)
        answer = self._ask("Confirm the rules and start the draw? (y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            print("Draw cancelled.")
            return
        rule.confirm()
        self._run_draw(rule)

    def _print_prizes(self, rule: LotteryRule) -> None:
        print(f"\n--- Prizes ({rule.total_prizes}/{MAX_PRIZES}) in draw order ---")
        if rule.total_prizes == 0:
            print("  (no prizes configured)")
        for position, prize in enumerate(rule.prizes, start=1):
            print(
                f"  {position}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULES[prize['weight_rule']]} | "
                f"Repeated wins: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )

    def _add_prize(self, rule: LotteryRule) -> None:
        if rule.total_prizes >= MAX_PRIZES:
            print(f"At most {MAX_PRIZES} prizes can be configured.")
            return

        name = ""
        while True:
            name = self._ask("Prize name (must be unique): ").strip()
            try:
                rule.validate_prize_name(name)
                break
            except ValueError as exc:
                print(f"Error: {exc}")

        quantity = 0
        while True:
            text = self._ask("Number of items (positive integer): ").strip()
            if text.isdigit() and int(text) > 0:
                quantity = int(text)
                break
            print("Error: please enter a positive integer.")

        print("Weighting rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        weight_rule = ""
        while True:
            choice = self._ask("Select weighting rule (1/2/3): ").strip()
            if choice in WEIGHT_RULE_CHOICES:
                weight_rule = WEIGHT_RULE_CHOICES[choice]
                break
            print("Error: please select 1, 2 or 3.")

        allow = None
        while allow is None:
            answer = self._ask("Allow repeated wins? (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                allow = True
            elif answer in ("n", "no"):
                allow = False
            else:
                print("Error: please answer y or n.")

        try:
            rule.add_prize(name, quantity, weight_rule, allow)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self, rule: LotteryRule) -> None:
        index = self._ask_prize_number(rule, "Prize number to remove: ")
        if index is None:
            return
        try:
            rule.remove_prize(index)
            print("Prize removed.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _move_prize(self, rule: LotteryRule) -> None:
        index = self._ask_prize_number(rule, "Prize number to move: ")
        if index is None:
            return
        direction = self._ask("Move up (u) or down (d): ").strip().lower()
        if direction not in ("u", "d"):
            print("Error: please enter u or d.")
            return
        try:
            rule.move_prize(index, up=(direction == "u"))
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _ask_prize_number(self, rule: LotteryRule, prompt: str):
        if rule.total_prizes == 0:
            print("No prizes to modify.")
            return None
        text = self._ask(prompt).strip()
        if not text.isdigit() or not (1 <= int(text) <= rule.total_prizes):
            print("Error: invalid prize number.")
            return None
        return int(text) - 1

    # ------------------------------------------------------------ drawing
    def _run_draw(self, rule: LotteryRule) -> None:
        employees = self.employees.to_engine_dicts()
        print("\nStarting draw...\n")
        results = self.engine.execute_lottery(employees, rule.prizes)
        self.display.set_results(results)
        print()
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def show_fairness_report(self) -> None:
        if not self.display.has_results():
            print("No draw results available. Run a draw first.")
            return
        self.display.display_fairness_report(self.employees.to_engine_dicts())

    def save_results(self) -> None:
        if not self.display.has_results():
            print("No draw results available. Run a draw first.")
            return
        path = self.display.save_report(self.employees.to_engine_dicts())
        print(f"Results and fairness report saved to: {path}")


def main() -> int:
    LotteryApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
