"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager
from modules.lottery_config import LotteryConfigurator, WEIGHT_RULES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils

SEPARATOR = "-" * 70

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryApp:
    """Interactive command-line application wiring all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False
        self._handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure,
            "6": self._run_draw,
            "7": self._view_results,
            "8": self._fairness,
            "9": self._save,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        print(SEPARATOR)
        print("Cheng Qingdao District 1 Lottery System")
        print(SEPARATOR)
        while True:
            self._print_menu()
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                print("Goodbye.")
                break
            if choice == "0":
                print("Goodbye.")
                break
            handler = self._handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            try:
                handler()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                print("Goodbye.")
                break
            print()

    def _print_menu(self):
        print(SEPARATOR)
        print("1. Import employee list (CSV/TXT)")
        print("2. Show summary statistics")
        print("3. Preview records (top 10 by tenure)")
        print("4. Query employee by ID")
        print("5. Configure lottery rules")
        print("6. Run lottery draw")
        print("7. View draw results")
        print("8. Show fairness report")
        print("9. Save results and fairness report (TXT)")
        print("0. Exit")
        print(SEPARATOR)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask_int(prompt):
        raw = input(prompt).strip()
        try:
            return int(raw)
        except ValueError:
            raise ValueError("Please enter a valid integer.")

    @staticmethod
    def _ask_yes_no(prompt):
        return input(prompt).strip().lower() in ("y", "yes")

    # ------------------------------------------------------------------ #
    # 1 - Import
    # ------------------------------------------------------------------ #
    def _import_employees(self):
        path = input("Enter the employee list file path: ").strip().strip('"')
        if not path:
            raise ValueError("File path cannot be empty.")
        count = self.employee_manager.import_file(path)
        print(f"Imported {count} employees from: {path}")
        print()
        print(self.employee_manager.format_summary())

    # ------------------------------------------------------------------ #
    # 2 - Summary
    # ------------------------------------------------------------------ #
    def _show_summary(self):
        if not self.employee_manager.employees:
            raise ValueError("No employee list loaded. Import a list first.")
        print(self.employee_manager.format_summary())

    # ------------------------------------------------------------------ #
    # 3 - Preview
    # ------------------------------------------------------------------ #
    def _preview(self):
        self._require_employees()
        order = input("Sort by length of employment (asc/desc) [desc]: ").strip().lower() or "desc"
        rows = self.employee_manager.preview(order)
        print(f"Top {len(rows)} records sorted by length of employment ({order}):")
        print(EmployeeManager.format_employee_rows(rows))

    # ------------------------------------------------------------------ #
    # 4 - Query
    # ------------------------------------------------------------------ #
    def _query(self):
        self._require_employees()
        employee_id = input("Enter employee ID: ").strip()
        if not employee_id:
            raise ValueError("Employee ID cannot be empty.")
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
        else:
            print(EmployeeManager.format_employee_rows([employee]))

    # ------------------------------------------------------------------ #
    # 5 - Configure
    # ------------------------------------------------------------------ #
    def _configure(self):
        while True:
            print(SEPARATOR)
            print("Lottery rule configuration")
            print("1. Add prize")
            print("2. Move prize up/down (change draw order)")
            print("3. Remove prize")
            print("4. Show rule summary")
            print("0. Back")
            choice = input("Select an option: ").strip()
            if choice == "0":
                break
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._move_prize()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                self._show_rule_summary()
            else:
                print("Invalid option.")

    def _add_prize(self):
        name = input("Prize name (must be unique): ").strip()
        quantity = self._ask_int("Number of items (positive integer): ")
        print("Weight calculation rule:")
        for key, rule in WEIGHT_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULES[rule]}")
        choice = input("Select weight rule: ").strip()
        if choice not in WEIGHT_CHOICES:
            raise ValueError("Invalid weight rule selection.")
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        prize = self.configurator.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_duplicate)
        print(f"Prize added: {prize['name']} (draw order {prize['draw_order']}).")

    def _move_prize(self):
        index = self._ask_int("Prize number to move (draw order): ")
        direction = input("Direction (up/down): ").strip().lower()
        if direction == "up":
            step = -1
        elif direction == "down":
            step = 1
        else:
            raise ValueError("Direction must be 'up' or 'down'.")
        self.configurator.move_prize(index - 1, step)
        print("Draw order updated.")

    def _remove_prize(self):
        index = self._ask_int("Prize number to remove (draw order): ")
        removed = self.configurator.remove_prize(index - 1)
        print(f"Removed prize: {removed['name']}.")

    def _show_rule_summary(self):
        print(self.configurator.rule_summary())

    # ------------------------------------------------------------------ #
    # 6 - Draw
    # ------------------------------------------------------------------ #
    def _run_draw(self):
        self._require_employees()
        prizes = self.configurator.get_prizes()
        if not prizes:
            raise ValueError("No prizes configured. Configure at least one prize first.")
        print(self.configurator.rule_summary())
        if not self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        self.configurator.confirm()
        print(SEPARATOR)
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print(SEPARATOR)
        print("Draw completed.")
        self.display.display_results()

    # ------------------------------------------------------------------ #
    # 7 - View results
    # ------------------------------------------------------------------ #
    def _view_results(self):
        self._require_results()
        self.display.display_results()

    # ------------------------------------------------------------------ #
    # 8 - Fairness
    # ------------------------------------------------------------------ #
    def _fairness(self):
        self._require_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    # ------------------------------------------------------------------ #
    # 9 - Save
    # ------------------------------------------------------------------ #
    def _save(self):
        self._require_results()
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # ------------------------------------------------------------------ #
    # Guards
    # ------------------------------------------------------------------ #
    def _require_employees(self):
        if not self.employee_manager.employees:
            raise ValueError("No employee list loaded. Import a list first.")

    def _require_results(self):
        if not self.has_results:
            raise ValueError("No draw results yet. Run the lottery draw first.")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
