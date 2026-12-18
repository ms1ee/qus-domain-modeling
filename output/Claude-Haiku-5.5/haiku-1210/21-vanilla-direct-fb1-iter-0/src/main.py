"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import MAX_PRIZES, WEIGHT_RULE_LABELS, RuleConfig  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt: str = "") -> str:
    """Read a line of input, exiting cleanly on EOF."""
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_index(prompt: str, size: int) -> int | None:
    """Ask for a 1-based position and return a 0-based index, or None if invalid."""
    text = ask(prompt)
    if not text.isdecimal():
        print("Invalid position.")
        return None
    value = int(text) - 1
    if not 0 <= value < size:
        print("Invalid position.")
        return None
    return value


class LotterySystem:
    """Interactive command-line controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.has_drawn = False

    # ------------------------------------------------------------------ menus
    @staticmethod
    def _print_main_menu() -> None:
        print("\n==== Cheng Qingdao District 1 Lottery System ====")
        print("1. Import employee list")
        print("2. Show employee statistics")
        print("3. Preview / query employees")
        print("4. Configure lottery rules and draw")
        print("5. View draw results")
        print("6. Show fairness report")
        print("7. Save results to TXT")
        print("0. Exit")

    def run(self) -> None:
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_menu,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.show_fairness,
            "7": self.save_results,
        }
        while True:
            self._print_main_menu()
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("No employee data loaded. Please import an employee list first.")
            return False
        return True

    # ------------------------------------------------------------- employees
    def import_employees(self) -> None:
        path = ask("Enter the path of the employee file (CSV/TXT): ")
        path = path.strip().strip('"').strip("'")
        try:
            count = self.employee_manager.import_file(path)
        except (ValueError, OSError) as exc:
            print(f"Import failed: {exc}")
            return
        print(f"Imported {count} employee record(s) successfully.")
        self.employee_manager.print_statistics()

    def show_statistics(self) -> None:
        if not self._require_employees():
            return
        self.employee_manager.print_statistics()

    def preview_menu(self) -> None:
        if not self._require_employees():
            return
        print("1. Top 10 by length of employment (ascending)")
        print("2. Top 10 by length of employment (descending)")
        print("3. Query employee by ID")
        print("0. Back")
        choice = ask("Select: ")
        if choice in ("1", "2"):
            order = "asc" if choice == "1" else "desc"
            self._print_employee_table(self.employee_manager.preview(order))
        elif choice == "3":
            employee_id = ask("Employee ID: ")
            employee = self.employee_manager.query_by_id(employee_id)
            if employee is None:
                print(f"No employee found with ID '{employee_id}'.")
            else:
                self._print_employee_table([employee])

    @staticmethod
    def _print_employee_table(rows: list[dict]) -> None:
        print(f"{'Name':<16}{'Employee ID':<14}{'Points':>8}{'Tenure(m)':>12}")
        for row in rows:
            print(f"{row['name']:<16}{row['employee_id']:<14}{row['score']:>8}{row['tenure']:>12}")

    # ------------------------------------------------------- rules and draws
    def configure_and_draw(self) -> None:
        if not self._require_employees():
            return
        if self.configure_rules():
            self.run_draw()

    def configure_rules(self) -> bool:
        """Interactive rule configuration. Returns True when the user confirms."""
        while True:
            print()
            for line in self.rule_config.summary_lines():
                print(line)
            print("\n1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Confirm rules and start draw")
            print("0. Back to main menu")
            choice = ask("Select: ")

            if choice == "1":
                self._add_prize()
            elif choice == "2":
                prizes = self.rule_config.prizes
                if not prizes:
                    print("No prizes to remove.")
                    continue
                index = ask_index("Position of prize to remove: ", len(prizes))
                if index is not None:
                    self.rule_config.remove_prize(index)
                    print("Prize removed.")
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                if not self.rule_config.prizes:
                    print("Please add at least one prize before drawing.")
                    continue
                print()
                for line in self.rule_config.summary_lines():
                    print(line)
                if ask_yes_no("Confirm these rules and start the draw?"):
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid option, please try again.")

    def _add_prize(self) -> None:
        if len(self.rule_config.prizes) >= MAX_PRIZES:
            print(f"You can configure at most {MAX_PRIZES} prizes.")
            return

        name = ask("Prize name (must be unique): ")
        quantity_text = ask("Number of items (positive integer): ")
        if not quantity_text.isdecimal() or int(quantity_text) <= 0:
            print("Invalid quantity. It must be a positive integer.")
            return

        print("Weight rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        rule_choice = ask("Select weight rule (1-3): ")
        if rule_choice not in WEIGHT_CHOICES:
            print("Invalid weight rule.")
            return

        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.rule_config.add_prize(
                name, int(quantity_text), WEIGHT_CHOICES[rule_choice], allow_duplicate
            )
        except ValueError as exc:
            print(f"Invalid prize configuration: {exc}")
            return
        print("Prize added.")

    def _reorder_prizes(self) -> None:
        prizes = self.rule_config.prizes
        if len(prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        source = ask_index("Current position of prize to move: ", len(prizes))
        if source is None:
            return
        destination = ask_index("New position: ", len(prizes))
        if destination is None:
            return
        self.rule_config.move_prize(source, destination)
        print("Prize order updated.")

    def run_draw(self) -> None:
        employees = self.employee_manager.employees
        prizes = self.rule_config.prizes
        print("\nStarting draw...")
        try:
            results = self.engine.execute_lottery(employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return

        self.display.set_results(results)
        self.has_drawn = True
        total_winners = sum(len(winners) for winners in results.values())
        print(f"Draw completed. {total_winners} winner record(s) generated.\n")
        self.display.display_results()

    # ---------------------------------------------------------------- results
    def view_results(self) -> None:
        if not self.has_drawn:
            print("No draw has been completed yet.")
            return
        self.display.display_results()

    def show_fairness(self) -> None:
        if not self.has_drawn:
            print("No draw has been completed yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self.has_drawn:
            print("No draw has been completed yet.")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
        except OSError as exc:
            print(f"Save failed: {exc}")
            return
        print(f"Results saved to: {path}")


def main() -> None:
    LotterySystem().run()


if __name__ == "__main__":
    main()
