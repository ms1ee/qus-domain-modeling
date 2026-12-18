"""Entry point of the Cheng Qingdao District 1 Lottery System (command-line interface)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402

MENU_LINES = [
    "1. Import employee list",
    "2. Show employee statistics",
    "3. Preview records (top 10 by length of employment)",
    "4. Query employee by ID",
    "5. Configure prizes and run lottery",
    "6. View draw results",
    "7. Show fairness report",
    "8. Save results and fairness report to TXT",
    "0. Exit",
]


class LotteryApp:
    """Command-line controller wiring all modules together."""

    def __init__(self, input_func=input):
        self._input = input_func
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator(input_func)
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ helpers
    def _ask(self, text):
        return self._input(text).strip()

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _print_menu(self):
        print()
        for line in MENU_LINES:
            print(line)

    def _handlers(self):
        return {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }

    # ----------------------------------------------------------------- actions
    def import_list(self):
        path = self._ask("Enter the file path of the employee list (CSV/TXT): ").strip('"').strip()
        self.manager.import_file(path)
        self.has_results = False
        print(f"Imported {len(self.manager.employees)} employee record(s) from {path}.")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        for line in self.manager.format_summary():
            print(line)

    def preview(self):
        if not self._require_employees():
            return
        choice = self._ask("Sort by length of employment: 1) descending  2) ascending [1]: ")
        order = "asc" if choice == "2" else "desc"
        records = self.manager.preview(order=order, limit=10)
        print(f"Top {len(records)} records sorted by length of employment ({order}):")
        for line in self.manager.format_records(records):
            print(line)

    def query(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.manager.query(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} months")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            print("No prizes configured.")
            return
        for line in self.configurator.build_summary():
            print(line)
        if self.configurator.has_repeat_winner_risk():
            print("WARNING: Repeated winners are possible, because some prizes allow repeated wins.")
        if self.configurator.ask_yes_no("Adjust the prize order?"):
            self.configurator.adjust_order()
        if not self.configurator.ask_yes_no("Confirm the configuration and start the draw?"):
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(self.manager.employees, self.configurator.prizes)
        self.display.set_results(results)
        self.has_results = True
        print(
            f"Draw finished in {self.engine.duration_ms} ms "
            f"(algorithm: {self.engine.algorithm})."
        )
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # -------------------------------------------------------------------- loop
    def run(self):
        print("=== Cheng Qingdao District 1 Lottery System ===")
        handlers = self._handlers()
        while True:
            self._print_menu()
            try:
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
            except EmployeeImportError as exc:
                print(f"Error: {exc}")
            except ValueError as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
