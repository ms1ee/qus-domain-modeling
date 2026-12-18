"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""
import os

from modules.employee_list import (
    EMPLOYEE_TABLE_HEADER,
    EmployeeImportError,
    EmployeeListManager,
    format_employee_row,
)
from modules.lottery_config import (
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
    LotteryConfigurator,
    PrizeConfigError,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Show employee list statistics
 3. Preview records (top 10 by length of employment)
 4. Query employee by ID
 5. Configure prizes
 6. Adjust prize order
 7. Review rule summary and run lottery
 8. View draw results
 9. View fairness report
10. Save results to TXT file
 0. Exit
"""


class LotteryApp:
    """Interactive controller wiring the modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeListManager(self.file_utils)
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_prizes,
            "6": self._adjust_order,
            "7": self._run_lottery,
            "8": self._view_results,
            "9": self._view_fairness,
            "10": self._save_results,
        }
        while True:
            print(MENU)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- helpers -----

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_int(self, prompt):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("Please enter an integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    def _ask_yes_no(self, prompt):
        while True:
            text = self._ask(prompt).lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _require_employees(self):
        if not self.employee_manager.is_loaded():
            print("Please import an employee list first (option 1).")
            return False
        return True

    @staticmethod
    def _print_employee_table(employees):
        print(EMPLOYEE_TABLE_HEADER)
        for index, employee in enumerate(employees, start=1):
            print(format_employee_row(index, employee))

    # ----- menu actions -----

    def _import_list(self):
        path = self._ask("Enter employee list file path (CSV/TXT): ")
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {len(employees)} 条记录。")
        print(self.employee_manager.format_summary())

    def _show_statistics(self):
        if not self._require_employees():
            return
        print(self.employee_manager.format_summary())

    def _preview(self):
        if not self._require_employees():
            return
        order = self._ask("Sort by length of employment: 1) ascending 2) descending [1/2]: ")
        descending = order == "2"
        print(f"Top 10 records sorted by length of employment ({'descending' if descending else 'ascending'}):")
        self._print_employee_table(self.employee_manager.preview(descending=descending))

    def _query(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        self._print_employee_table([employee])

    def _configure_prizes(self):
        if not self._require_employees():
            return
        while True:
            prizes = self.configurator.prizes
            print(f"Current prizes ({len(prizes)}/{MAX_PRIZES}):")
            for prize in prizes:
                repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
                print(
                    f"  {prize['order']}. {prize['name']} | items: {prize['quantity']} | "
                    f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
                )
            if len(prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                return
            name = self._ask("Enter a new prize name (leave blank to finish): ")
            if not name:
                return
            quantity = self._ask_int("Number of items (positive integer): ")
            print("Weight rule:")
            print("  1) Uniform weighting (equal chance)")
            print("  2) Points-based weighting (proportional to participation points)")
            print("  3) Tenure-based weighting (proportional to length of employment)")
            weight_rule = None
            while weight_rule is None:
                choice = self._ask("Select weight rule [1/2/3]: ")
                weight_rule = WEIGHT_RULE_CHOICES.get(choice)
                if weight_rule is None:
                    print("Please select 1, 2 or 3.")
            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
            try:
                self.configurator.add_prize(name, quantity, weight_rule, allow_duplicate)
                print(f"Prize '{name}' added.")
            except PrizeConfigError as exc:
                print(f"Error: {exc}")

    def _adjust_order(self):
        prizes = self.configurator.prizes
        if not prizes:
            print("No prizes configured.")
            return
        for prize in prizes:
            print(f"  {prize['order']}. {prize['name']}")
        index_text = self._ask("Enter the prize number to move: ")
        if not index_text.isdigit():
            print("Invalid prize number.")
            return
        direction_text = self._ask("Move up or down? [u/d]: ").lower()
        direction = {"u": "up", "d": "down"}.get(direction_text)
        if direction is None:
            print("Invalid direction.")
            return
        try:
            self.configurator.move_prize(int(index_text) - 1, direction)
            print("Prize order updated.")
        except PrizeConfigError as exc:
            print(f"Error: {exc}")

    def _run_lottery(self):
        if not self._require_employees():
            return
        if not self.configurator.prizes:
            print("No prizes configured. Please configure prizes first (option 5).")
            return
        print(self.configurator.build_summary())
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        self.configurator.confirm()
        try:
            results = self.engine.execute_lottery(
                self.employee_manager.employees,
                self.configurator.to_engine_prizes(),
            )
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        self.display.set_results(results)
        self.display.display_results(use_color=True)

    def _view_results(self):
        if not self.display.has_results():
            print("No draw results available. Run the lottery first (option 7).")
            return
        self.display.display_results(use_color=True)

    def _view_fairness(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if not self.display.has_results():
            print("No draw results available. Run the lottery first (option 7).")
            return
        if not self._require_employees():
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {os.path.abspath(path)}")


def enable_terminal_colors():
    """Enable ANSI escape handling on Windows consoles."""
    if os.name == "nt":
        os.system("")


def main():
    enable_terminal_colors()
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")


if __name__ == "__main__":
    main()
