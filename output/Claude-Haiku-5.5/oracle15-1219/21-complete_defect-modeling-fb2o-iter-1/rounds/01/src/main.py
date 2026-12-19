"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import (  # noqa: E402
    EmployeeList,
    EmployeeImportError,
    department_code,
    find_by_id,
    format_summary,
    preview_by_tenure,
)
from modules.lottery_config import (  # noqa: E402
    ConfigError,
    LotteryConfiguration,
    WEIGHT_RULE_LABELS,
    WEIGHT_RULE_MENU,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
========== Lottery System ==========
1. Import employee list
2. Show import summary
3. Preview top 10 by length of employment
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Show fairness report
8. Save results and fairness report (TXT)
0. Exit
"""

TABLE_FORMAT = "{:<6}{:<16}{:<14}{:<12}{:>10}{:>16}"


def print_employee_table(rows, start_index=1):
    print(TABLE_FORMAT.format("No.", "Name", "Employee ID", "Dept", "Points", "Tenure(mo)"))
    for offset, emp in enumerate(rows):
        print(TABLE_FORMAT.format(
            start_index + offset,
            emp["name"],
            emp["employee_id"],
            department_code(emp["employee_id"]),
            emp["score"],
            emp["tenure"],
        ))


class LotteryApp:
    """Interactive console application wiring all modules together."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.drawn = False
        self.handlers = {
            "1": self.handle_import,
            "2": self.handle_summary,
            "3": self.handle_preview,
            "4": self.handle_query,
            "5": self.handle_configure,
            "6": self.handle_view_results,
            "7": self.handle_fairness,
            "8": self.handle_save,
        }

    @property
    def employees(self):
        return self.employee_list.employees

    def run(self):
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = self.handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _require_draw(self):
        if not self.drawn:
            print("No draw results yet. Run the lottery first (option 5).")
            return False
        return True

    # ---- Employee list handlers ----

    def handle_import(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            self.employee_list.import_file(path)
        except EmployeeImportError as error:
            print(f"导入终止：{error}")
            return
        self.display.set_results({})
        self.drawn = False
        print("Import successful.")
        print(format_summary(self.employees))

    def handle_summary(self):
        if not self._require_employees():
            return
        print(format_summary(self.employees))

    def handle_preview(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure: (a)scending or (d)escending? [a]: ").strip().lower()
        ascending = order != "d"
        rows = preview_by_tenure(self.employees, ascending=ascending, limit=10)
        print(f"Top {len(rows)} records sorted by length of employment "
              f"({'ascending' if ascending else 'descending'}):")
        print_employee_table(rows)

    def handle_query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = find_by_id(self.employees, employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print_employee_table([emp])

    # ---- Lottery configuration and execution ----

    def handle_configure(self):
        if not self._require_employees():
            return
        config = LotteryConfiguration()
        while True:
            print(config.summary_text())
            print("a) Add prize   r) Remove prize   m) Move prize (change order)   "
                  "c) Confirm and draw   b) Back")
            choice = input("Choose: ").strip().lower()
            if choice == "a":
                self._add_prize(config)
            elif choice == "r":
                self._remove_prize(config)
            elif choice == "m":
                self._move_prize(config)
            elif choice == "c":
                if self._confirm_and_draw(config):
                    return
            elif choice == "b":
                return
            else:
                print("Invalid choice.")

    def _add_prize(self, config):
        name = input("Prize name: ").strip()
        quantity_text = input("Number of items (positive integer): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Error: quantity must be a positive integer.")
            return
        print("Weighting rule:")
        print("  1) Uniform weighting (equal chance)")
        print("  2) Points-based weighting (proportional to participation points)")
        print("  3) Tenure-based weighting (proportional to length of employment)")
        rule = WEIGHT_RULE_MENU.get(input("Choose 1/2/3: ").strip())
        if rule is None:
            print("Error: invalid weighting rule.")
            return
        allow_repeat = input("Allow previous winners to win this prize again? (y/n): ").strip().lower() == "y"
        try:
            config.add_prize(name, quantity, rule, allow_repeat)
            print(f"Prize '{name}' added.")
        except ConfigError as error:
            print(f"Error: {error}")

    def _remove_prize(self, config):
        index_text = input("Prize number to remove: ").strip()
        try:
            config.remove_prize(int(index_text) - 1)
            print("Prize removed.")
        except (ValueError, ConfigError) as error:
            print(f"Error: {error if isinstance(error, ConfigError) else 'invalid number'}")

    def _move_prize(self, config):
        try:
            from_index = int(input("Move prize number: ").strip()) - 1
            to_index = int(input("To position: ").strip()) - 1
        except ValueError:
            print("Error: please enter valid numbers.")
            return
        try:
            config.move_prize(from_index, to_index)
            print("Prize order updated.")
        except ConfigError as error:
            print(f"Error: {error}")

    def _confirm_and_draw(self, config):
        if not config.prizes:
            print("Add at least one prize before drawing.")
            return False
        print(config.summary_text())
        if config.has_repeat_winner_risk():
            print("WARNING: Repeated winners are possible under the current configuration. "
                  "Some employees may win more than one prize.")
        if input("Confirm and start the draw? (y/n): ").strip().lower() != "y":
            return False
        config.confirm()
        self.run_draw(config)
        return True

    def run_draw(self, config):
        prizes = config.prizes
        print("Starting draw...")
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.drawn = True
        print("Draw completed.")
        self.display.display_results()

    # ---- Results ----

    def handle_view_results(self):
        if not self._require_draw():
            return
        self.display.display_results()

    def handle_fairness(self):
        if not self._require_draw():
            return
        self.display.display_fairness_report(self.employees)

    def handle_save(self):
        if not self._require_draw():
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
