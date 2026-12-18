"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def confirm(prompt: str) -> bool:
    return ask(prompt).lower() in ("y", "yes")


class LotterySystem:
    """Interactive menu controller tying all modules together."""

    MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Show employee statistics
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure prizes
 6. Run lottery
 7. View draw results
 8. View fairness report
 9. Save results and fairness report (TXT)
 0. Exit
=============================================================="""

    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results = None

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_prizes,
            "6": self._run_lottery,
            "7": self._show_results,
            "8": self._show_fairness,
            "9": self._save,
        }
        while True:
            print(self.MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except Exception as exc:  # keep the program alive on unexpected errors
                print(f"Unexpected error: {exc}")

    # ------------------------------------------------------------------ #
    # Employee list
    # ------------------------------------------------------------------ #
    def _import_employees(self) -> None:
        path = ask("Enter the path of the employee file (CSV/TXT): ")
        if not path:
            print("No file path given.")
            return
        try:
            count = self.manager.import_file(path, self.file_utils)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Import successful: {count} employee(s) loaded.")
        self.manager.print_statistics()

    def _require_employees(self) -> bool:
        if not self.manager.employees:
            print("No employee list loaded. Please import one first (option 1).")
            return False
        return True

    def _show_statistics(self) -> None:
        if not self._require_employees():
            return
        self.manager.print_statistics()

    def _preview(self) -> None:
        if not self._require_employees():
            return
        order = ask("Sort by tenure - ascending or descending? (asc/desc) [desc]: ").lower()
        if order not in ("asc", "desc"):
            order = "desc"
        self.manager.print_preview(order=order, limit=10)

    def _query(self) -> None:
        if not self._require_employees():
            return
        emp_id = ask("Enter employee ID: ")
        record = self.manager.query_by_id(emp_id)
        if record is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        print(
            f"Name: {record['name']} | ID: {record['employee_id']} | "
            f"Points: {record['score']} | Tenure: {record['tenure']} months"
        )

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def _configure_prizes(self) -> None:
        while True:
            print("\n--- Prize configuration ---")
            if self.rules.get_prizes():
                print(self.rules.summary())
            else:
                print("No prizes configured yet.")
            print("1. Add prize   2. Remove prize   3. Change prize order   0. Back")
            choice = ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            else:
                print("Invalid option.")

    def _add_prize(self) -> None:
        if len(self.rules.get_prizes()) >= RuleConfig.MAX_PRIZES:
            print(f"Maximum of {RuleConfig.MAX_PRIZES} prizes reached.")
            return
        name = ask("Prize name: ")
        quantity = ask("Number of items (positive integer): ")
        print("Weight rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        rule_choice = ask("Select weight rule (1/2/3): ")
        if rule_choice not in rule_map:
            print("Invalid weight rule.")
            return
        allow_dup = confirm("Allow repeated wins for this prize? (y/n): ")
        try:
            prize = self.rules.add_prize(name, quantity, rule_map[rule_choice], allow_dup)
            print(f"Prize added: {prize['name']}")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self) -> None:
        prizes = self.rules.get_prizes()
        if not prizes:
            print("No prizes to remove.")
            return
        idx_text = ask(f"Index of prize to remove (1-{len(prizes)}): ")
        try:
            removed = self.rules.remove_prize(int(idx_text) - 1)
            print(f"Removed prize: {removed['name']}")
        except (ValueError, RuleConfigError) as exc:
            print(f"Error: {exc}")

    def _move_prize(self) -> None:
        prizes = self.rules.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to change order.")
            return
        src_text = ask(f"Index of prize to move (1-{len(prizes)}): ")
        dst_text = ask(f"New position (1-{len(prizes)}): ")
        try:
            self.rules.move_prize(int(src_text) - 1, int(dst_text) - 1)
            print("Prize order updated.")
        except (ValueError, RuleConfigError) as exc:
            print(f"Error: {exc}")

    # ------------------------------------------------------------------ #
    # Draw
    # ------------------------------------------------------------------ #
    def _run_lottery(self) -> None:
        if not self._require_employees():
            return
        prizes = self.rules.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first (option 5).")
            return
        print(self.rules.summary())
        if not confirm("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.results = results
        self.display.set_results(results)
        print("\nDraw completed.")
        self.display.display_results(color=True)

    def _show_results(self) -> None:
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 6).")
            return
        self.display.display_results(color=True)

    def _show_fairness(self) -> None:
        if not self._require_employees():
            return
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 6).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save(self) -> None:
        if not self._require_employees():
            return
        if self.results is None:
            print("No draw results yet. The report will state that no draw was performed.")
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main() -> None:
    LotterySystem().run()


if __name__ == "__main__":
    main()
