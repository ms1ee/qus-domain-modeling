"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line interface)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator, WEIGHT_RULES, MAX_PRIZES  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MAIN_MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules
6. Run lottery
7. View draw results
8. Show fairness report
9. Save draw results and fairness report (TXT)
0. Exit
"""


def _ask(prompt):
    return input(prompt).strip()


class LotteryApp:
    """Interactive command-line controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_rules,
            "6": self._run_lottery,
            "7": self._view_results,
            "8": self._show_fairness,
            "9": self._save_results,
        }
        while True:
            print(MAIN_MENU)
            choice = _ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- Employee list management -----

    def _import_list(self):
        path = _ask("Enter the path of the employee file (CSV/TXT): ")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {count} employee record(s) successfully.")
        print(self.manager.format_statistics())

    def _require_employees(self):
        if not self.manager.employees:
            print("Please import an employee list first.")
            return False
        return True

    def _show_statistics(self):
        if not self._require_employees():
            return
        print(self.manager.format_statistics())

    def _preview(self):
        if not self._require_employees():
            return
        order = _ask("Sort by length of employment (asc/desc) [desc]: ").lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        records = self.manager.preview(order)
        self._print_employee_table(records)

    def _query(self):
        if not self._require_employees():
            return
        employee_id = _ask("Enter employee ID: ")
        record = self.manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        self._print_employee_table([record])

    @staticmethod
    def _print_employee_table(records):
        if not records:
            print("No records to display.")
            return
        print(f"{'No.':<6}{'Name':<14}{'Employee ID':<16}{'Dept':<8}{'Points':<10}{'Tenure(m)':<10}")
        for idx, e in enumerate(records, 1):
            print(f"{idx:<6}{e['name']:<14}{e['employee_id']:<16}"
                  f"{e['employee_id'][:2]:<8}{e['score']:<10}{e['tenure']:<10}")

    # ----- Lottery rule configuration -----

    def _configure_rules(self):
        while True:
            print("\n-- Lottery Rule Configuration --")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Move prize up/down (change draw order)")
            print("4. Show rule summary")
            print("5. Confirm rules")
            print("0. Back")
            choice = _ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                print(self.rules.get_summary())
            elif choice == "5":
                if self._confirm_rules():
                    break
            elif choice == "0":
                break
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if len(self.rules.prizes) >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = _ask("Prize name: ")
        try:
            quantity = int(_ask("Number of items (positive integer): "))
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weight calculation rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        choice = _ask("Select weight rule (1/2/3): ")
        weight_map = {"1": "equal", "2": "score", "3": "tenure"}
        if choice not in weight_map:
            print("Invalid weight rule.")
            return
        repeat = _ask("Allow repeated wins for this prize? (y/n): ").lower() in ("y", "yes")
        try:
            prize = self.rules.add_prize(name, quantity, weight_map[choice], repeat)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {prize['name']}")

    def _remove_prize(self):
        if not self.rules.prizes:
            print("No prizes configured.")
            return
        for pos, p in enumerate(self.rules.prizes, 1):
            print(f"  {pos}. {p['name']}")
        try:
            index = int(_ask("Enter prize number to remove: "))
            self.rules.remove_prize(index - 1)
            print("Prize removed.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _move_prize(self):
        if not self.rules.prizes:
            print("No prizes configured.")
            return
        for pos, p in enumerate(self.rules.prizes, 1):
            print(f"  {pos}. {p['name']}")
        try:
            index = int(_ask("Enter prize number to move: "))
        except ValueError:
            print("Invalid prize number.")
            return
        direction = _ask("Move up or down? (up/down): ").lower()
        offset = -1 if direction == "up" else 1 if direction == "down" else None
        if offset is None:
            print("Invalid direction.")
            return
        try:
            self.rules.move_prize(index - 1, offset)
            print("Draw order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _confirm_rules(self):
        try:
            self.rules.confirm()
        except ValueError as exc:
            print(f"Error: {exc}")
            return False
        print(self.rules.get_summary())
        answer = _ask("Confirm these rules and proceed? (y/n): ").lower()
        if answer in ("y", "yes"):
            self.rules.confirmed = True
            print("Rules confirmed. You can now run the lottery.")
            return True
        self.rules.confirmed = False
        print("Rules not confirmed.")
        return False

    # ----- Lottery execution and results -----

    def _run_lottery(self):
        if not self._require_employees():
            return
        if not self.rules.confirmed:
            print("Please configure and confirm the lottery rules first.")
            return
        print(self.rules.get_summary())
        if self.rules.has_repeat_winner_risk():
            print("Reminder: repeated winners may occur under this configuration.")
        answer = _ask("Start the draw now? (y/n): ").lower()
        if answer not in ("y", "yes"):
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(self.manager.employees, self.rules.to_engine_prizes())
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.")
        self.display.display_results()

    def _view_results(self):
        if not self.has_draw:
            print("No draw has been completed yet.")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.has_draw:
            print("No draw has been completed yet.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_results(self):
        if not self.has_draw:
            print("No draw has been completed yet.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
