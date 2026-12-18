"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_config import (
    LotteryConfiguration,
    WEIGHT_RULE_OPTIONS,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


class LotteryApp:
    MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery prizes
6. Run lottery
7. View draw results
8. View fairness report
9. Save results and fairness report to TXT
0. Exit
"""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.config = LotteryConfiguration()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    def run(self):
        if os.name == "nt":
            os.system("")  # enable ANSI escape handling on Windows terminals
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_prizes,
            "6": self.run_lottery,
            "7": self.view_results,
            "8": self.view_fairness,
            "9": self.save_outputs,
        }
        while True:
            print(self.MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
            else:
                handler()

    # ---------------------------------------------------------------- helpers
    def _require_employees(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return None
        return self.employee_manager.employees

    @staticmethod
    def _ask_positive_int(prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    # --------------------------------------------------------------- handlers
    def import_list(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip()
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(str(exc))
            return
        print(f"Imported {count} employee(s) successfully.")
        self.employee_manager.print_summary()
        self.has_results = False
        self.display.set_results({})

    def show_statistics(self):
        if self._require_employees() is None:
            return
        self.employee_manager.print_summary()

    def preview_employees(self):
        if self._require_employees() is None:
            return
        order = input("Sort by length of employment: [A]scending or [D]escending (default A): ")
        ascending = order.strip().lower() != "d"
        rows = self.employee_manager.preview(ascending)
        print(EmployeeManager.format_table(rows))

    def query_employee(self):
        if self._require_employees() is None:
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(EmployeeManager.format_table([employee]))

    def configure_prizes(self):
        while True:
            print("\n--- Prize Configuration ---")
            if not self.config.prizes:
                print("No prizes configured.")
            for prize in sorted(self.config.prizes, key=lambda p: p["order"]):
                print(
                    f"{prize['order']}. {prize['name']} | items: {prize['quantity']} | "
                    f"weight: {WEIGHT_RULE_OPTIONS_LABEL[prize['weight_rule']]} | "
                    f"repeat allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
                )
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Back")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._change_order()
            elif choice == "4":
                break
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if len(self.config.prizes) >= LotteryConfiguration.MAX_PRIZES:
            print(f"A maximum of {LotteryConfiguration.MAX_PRIZES} prizes is allowed.")
            return
        name = input("Prize name (must be unique): ").strip()
        quantity = self._ask_positive_int("Number of items: ")
        print("Weight rule:")
        for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        rule_key = input("Select weight rule: ").strip()
        while rule_key not in WEIGHT_RULE_OPTIONS:
            rule_key = input("Invalid choice. Select weight rule (1-3): ").strip()
        repeat_text = input("Allow repeated wins for this prize? (y/n): ").strip().lower()
        allow_repeat = repeat_text in ("y", "yes")
        try:
            self.config.add_prize(name, quantity, WEIGHT_RULE_OPTIONS[rule_key][0], allow_repeat)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self):
        if not self.config.prizes:
            print("No prizes to remove.")
            return
        position = self._ask_positive_int("Enter prize order number to remove: ")
        try:
            removed = self.config.remove_prize(position - 1)
            print(f"Prize '{removed['name']}' removed.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _change_order(self):
        if len(self.config.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        source = self._ask_positive_int("Enter current order number of the prize to move: ")
        target = self._ask_positive_int("Enter new order number: ")
        try:
            self.config.move_prize(source - 1, target - 1)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def run_lottery(self):
        employees = self._require_employees()
        if employees is None:
            return
        if not self.config.prizes:
            print("Please configure at least one prize first.")
            return
        too_large = [p["name"] for p in self.config.prizes if p["quantity"] > len(employees)]
        if too_large:
            print(
                "The following prizes request more items than there are employees: "
                + ", ".join(too_large)
            )
            return

        print(self.config.summary_text())
        if self.config.has_repeat_risk():
            print(
                "WARNING: Some prizes allow repeated wins. The same employee may win more than one prize."
            )
        answer = input("Confirm and start the draw? (y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            print("Draw cancelled.")
            return
        self.config.confirm()

        try:
            results = self.engine.execute_lottery(employees, self.config.to_engine_prizes())
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.")
        if self.engine.terminated_prizes:
            print(
                "The following prizes were not fully drawn due to insufficient candidates: "
                + ", ".join(self.engine.terminated_prizes)
            )

    def view_results(self):
        if not self.has_results:
            print("No draw results available. Run a lottery first.")
            return
        self.display.display_results()

    def view_fairness(self):
        employees = self._require_employees()
        if employees is None:
            return
        self.display.display_fairness_report(employees)

    def save_outputs(self):
        employees = self._require_employees()
        if employees is None:
            return
        path = self.display.save_report(employees)
        print(f"Results and fairness report saved to: {path}")


WEIGHT_RULE_OPTIONS_LABEL = {key: label for key, label in WEIGHT_RULE_OPTIONS.values()}


def main():
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
