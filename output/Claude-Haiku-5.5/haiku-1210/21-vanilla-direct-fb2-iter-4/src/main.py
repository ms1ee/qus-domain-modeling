"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import (
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    RuleConfig,
    RuleConfigError,
)
from utils.file_utils import FileUtils


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results = None

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _confirm(self, prompt: str) -> bool:
        return self._ask(prompt).lower() in ("y", "yes")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    @staticmethod
    def _print_employee_table(records):
        print(f"{'No.':>4}  {'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}")
        for index, employee in enumerate(records, start=1):
            dept = employee["employee_id"][:2]
            print(
                f"{index:>4}  {employee['name']:<16}{employee['employee_id']:<14}"
                f"{dept:<6}{employee['score']:>8}{employee['tenure']:>11}"
            )

    # ------------------------------------------------------------ main loop
    def run(self):
        print("=" * 60)
        print("Cheng Qingdao District 1 Lottery System")
        print("=" * 60)
        while True:
            print()
            print("1. Import employee list")
            print("2. Employee statistics summary")
            print("3. Preview / query employees")
            print("4. Configure lottery rules and draw")
            print("5. View draw results")
            print("6. Fairness report")
            print("7. Save results to TXT")
            print("0. Exit")
            try:
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self._handle_import()
                elif choice == "2":
                    self._handle_summary()
                elif choice == "3":
                    self._handle_preview()
                elif choice == "4":
                    self._handle_configure_and_draw()
                elif choice == "5":
                    self._handle_view_results()
                elif choice == "6":
                    self._handle_fairness()
                elif choice == "7":
                    self._handle_save()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                break

    # ------------------------------------------------------------ handlers
    def _handle_import(self):
        path = self._ask("Enter the path of the employee list file (CSV/TXT): ")
        path = path.strip('"').strip("'")
        try:
            count = self.employee_manager.import_file(path)
        except FileNotFoundError as exc:
            print(f"Error: {exc}")
            print("Import terminated.")
            return
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            print("Import terminated.")
            return
        except ValueError as exc:
            print(f"Error: {exc}")
            print("Import terminated.")
            return
        print(f"Successfully imported {count} employee(s).")
        for line in self.employee_manager.summary_lines():
            print(line)

    def _handle_summary(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        for line in self.employee_manager.summary_lines():
            print(line)

    def _handle_preview(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        print("1. Top 10 by length of employment (ascending)")
        print("2. Top 10 by length of employment (descending)")
        print("3. Query by employee ID")
        choice = self._ask("Select: ")
        if choice in ("1", "2"):
            order = "asc" if choice == "1" else "desc"
            records = self.employee_manager.preview(order)
            self._print_employee_table(records)
        elif choice == "3":
            employee_id = self._ask("Enter employee ID: ")
            employee = self.employee_manager.query(employee_id)
            if employee is None:
                print("No employee found with that ID.")
            else:
                self._print_employee_table([employee])
        else:
            print("Invalid option.")

    def _handle_configure_and_draw(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return

        while True:
            prizes = self.rule_config.prizes
            print()
            print("Current prize configuration:")
            if not prizes:
                print("  (no prizes configured)")
            for index, prize in enumerate(prizes, start=1):
                print(
                    f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                    f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                    f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
                )
            print("1. Add prize")
            print("2. Adjust prize order")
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
                if not prizes:
                    print("Please add at least one prize.")
                    continue
                break
            elif choice == "0":
                print("Configuration cancelled.")
                return
            else:
                print("Invalid option.")

        print()
        for line in self.rule_config.summary_lines(len(self.employee_manager.employees)):
            print(line)
        if self.rule_config.has_repeat_risk():
            print("Note: repeated winners may occur under the current configuration.")

        if self._confirm("Confirm and start the draw? (y/n): "):
            self._run_draw()
        else:
            print("Draw not started.")

    def _add_prize(self):
        if len(self.rule_config.prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Number of items (positive integer): ")
        print("Weight calculation rules:")
        print("  1. Uniform weighting - every employee has an equal chance")
        print("  2. Points-based weighting - probability proportional to participation points")
        print("  3. Tenure-based weighting - probability proportional to length of employment")
        print("  (individual weight = individual metric value / total metric value)")
        weight_choice = self._ask("Select weight rule (1/2/3): ")
        if weight_choice not in WEIGHT_CHOICES:
            print("Invalid weight rule.")
            return
        allow_duplicate = self._confirm("Allow repeated wins for this prize? (y/n): ")
        try:
            self.rule_config.add_prize(
                name, quantity, WEIGHT_CHOICES[weight_choice], allow_duplicate
            )
            print("Prize added.")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def _reorder_prizes(self):
        prizes = self.rule_config.prizes
        if len(prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        text = self._ask(f"Enter new order as comma-separated numbers (1-{len(prizes)}), e.g. 2,1: ")
        try:
            order = [int(part.strip()) - 1 for part in text.split(",")]
            self.rule_config.reorder(order)
            print("Prize order updated.")
        except (ValueError, RuleConfigError):
            print("Invalid order. Each prize number must appear exactly once.")

    def _remove_prize(self):
        prizes = self.rule_config.prizes
        if not prizes:
            print("No prizes to remove.")
            return
        text = self._ask(f"Enter prize number to remove (1-{len(prizes)}): ")
        try:
            self.rule_config.remove_prize(int(text) - 1)
            print("Prize removed.")
        except (ValueError, RuleConfigError):
            print("Invalid prize number.")

    def _run_draw(self):
        prizes = self.rule_config.prizes
        self.results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(self.results)
        print("Draw completed.")
        self.display.display_results()

    def _handle_view_results(self):
        if not self.results:
            print("No draw results yet. Run a draw first.")
            return
        self.display.display_results()

    def _handle_fairness(self):
        if not self.results:
            print("No draw results yet. Run a draw first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _handle_save(self):
        if not self.results:
            print("No draw results yet. Run a draw first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    LotteryCLI().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
