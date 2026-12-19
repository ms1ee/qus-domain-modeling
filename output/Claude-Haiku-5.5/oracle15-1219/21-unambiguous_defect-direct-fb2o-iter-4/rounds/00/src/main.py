"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.rule_config import (
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    RuleConfig,
    RuleConfigError,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------ #
    # Input helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_positive_int(self, prompt):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def _ask_index(self, prompt, count):
        """Ask for a 1-based index in [1, count]."""
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
                if 1 <= value <= count:
                    return value
            except ValueError:
                pass
            print(f"Please enter a number between 1 and {count}.")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        print("=" * 60)
        print("Cheng Qingdao District 1 Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            try:
                choice = self._ask("Select an option: ")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return
            try:
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_statistics()
                elif choice == "3":
                    self.preview_menu()
                elif choice == "4":
                    self.configure_and_draw()
                elif choice == "5":
                    self.display.display_results()
                elif choice == "6":
                    self.display.display_fairness_report(self.employee_manager.employees)
                elif choice == "7":
                    self.save_outputs()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

    @staticmethod
    def _print_main_menu():
        print("\n--- Main Menu ---")
        print("1. Import employee list")
        print("2. Employee statistics")
        print("3. Preview / query employees")
        print("4. Configure prizes and run lottery")
        print("5. View draw results")
        print("6. Fairness report")
        print("7. Save results and report (TXT)")
        print("0. Exit")

    # ------------------------------------------------------------------ #
    # Employee management
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ")
        path = path.strip('"').strip("'")
        if not path:
            print("No file path entered.")
            return
        try:
            count = self.employee_manager.load_from_file(path)
        except ImportFormatError as exc:
            print(f"\n[错误] {exc}")
            return
        except OSError as exc:
            print(f"\n[错误] 无法读取文件：{exc}。导入已终止。")
            return
        print(f"Import successful: {count} employee record(s) loaded.")

    def show_statistics(self):
        if not self.employee_manager.has_data():
            print("No employee data. Please import an employee list first.")
            return
        stats = self.employee_manager.get_statistics()
        print("\n--- Employee Statistics ---")
        print(f"Total number of people: {stats['total']}")
        print("\nDepartment headcount ratios (department = first 2 digits of ID):")
        print(f"  {'Dept':<8}{'Headcount':>10}{'Ratio':>10}")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  {dept:<8}{count:>10}{ratio * 100:>9.2f}%")
        print("\nParticipation points distribution:")
        print(f"  Maximum : {stats['score_max']}")
        print(f"  Minimum : {stats['score_min']}")
        print(f"  Average : {stats['score_avg']:.2f}")

    def _print_employee_table(self, rows):
        print(f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}")
        for i, e in enumerate(rows, start=1):
            print(
                f"{i:<5}{e['name']:<14}{e['employee_id']:<14}"
                f"{e['employee_id'][:2]:<6}{e['score']:>8}{e['tenure']:>11}"
            )

    def preview_menu(self):
        if not self.employee_manager.has_data():
            print("No employee data. Please import an employee list first.")
            return
        print("\n--- Preview / Query ---")
        print("1. Top 10 by length of employment (ascending)")
        print("2. Top 10 by length of employment (descending)")
        print("3. Query by employee ID")
        choice = self._ask("Select an option: ")
        if choice == "1":
            rows = self.employee_manager.top_by_tenure(descending=False, limit=10)
            self._print_employee_table(rows)
        elif choice == "2":
            rows = self.employee_manager.top_by_tenure(descending=True, limit=10)
            self._print_employee_table(rows)
        elif choice == "3":
            emp_id = self._ask("Enter employee ID: ")
            found = self.employee_manager.find_by_id(emp_id)
            if found is None:
                print(f"No employee found with ID '{emp_id}'.")
            else:
                print(f"Name: {found['name']}")
                print(f"Employee ID: {found['employee_id']}")
                print(f"Department: {found['employee_id'][:2]}")
                print(f"Participation points: {found['score']}")
                print(f"Length of employment: {found['tenure']} month(s)")
        else:
            print("Invalid option.")

    # ------------------------------------------------------------------ #
    # Rule configuration and draw
    # ------------------------------------------------------------------ #
    def configure_and_draw(self):
        if not self.employee_manager.has_data():
            print("No employee data. Please import an employee list first.")
            return
        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show rule summary")
            print("5. Confirm and start draw")
            print("0. Back to main menu")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                self._print_rule_summary()
            elif choice == "5":
                if self._confirm_and_draw():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _print_rule_summary(self):
        print()
        for line in self.rule_config.summary_lines():
            print(line)

    def _add_prize(self):
        if self.rule_config.total_prizes() >= MAX_PRIZES:
            print(f"You can configure at most {MAX_PRIZES} prizes.")
            return
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Number of items (positive integer): ")
        print("Weight calculation rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        rule_choice = self._ask("Select 1/2/3: ")
        if rule_choice not in WEIGHT_CHOICES:
            print("Invalid weight rule selection; prize not added.")
            return
        allow = self._ask("Allow repeated wins for this prize? (y/n): ").lower() == "y"
        try:
            self.rule_config.add_prize(name, quantity, WEIGHT_CHOICES[rule_choice], allow)
            print("Prize added.")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self):
        if self.rule_config.total_prizes() == 0:
            print("No prizes to remove.")
            return
        self._print_rule_summary()
        index = self._ask_index("Prize number to remove: ", self.rule_config.total_prizes())
        removed = self.rule_config.remove_prize(index - 1)
        print(f"Removed prize: {removed['name']}")

    def _move_prize(self):
        count = self.rule_config.total_prizes()
        if count < 2:
            print("At least two prizes are required to change order.")
            return
        self._print_rule_summary()
        src = self._ask_index("Prize number to move: ", count)
        dst = self._ask_index("New position: ", count)
        self.rule_config.move_prize(src - 1, dst - 1)
        print("Prize order updated.")
        self._print_rule_summary()

    def _confirm_and_draw(self):
        prizes = self.rule_config.to_engine_prizes()
        if not prizes:
            print("Please add at least one prize first.")
            return False
        self._print_rule_summary()
        if self.rule_config.has_duplicate_risk():
            print("\nReminder: repeated winners are possible under the current rules.")
        confirm = self._ask("\nConfirm and start the draw? (y/n): ").lower()
        if confirm != "y":
            print("Draw cancelled.")
            return False

        print()
        self.results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(self.results)
        print("\nDraw completed.")
        for name, winners in self.results.items():
            print(f"  {name}: {len(winners)} winner(s)")
        if self.engine.messages:
            print("Notes:")
            for msg in self.engine.messages:
                print(f"  - {msg}")
        return True

    # ------------------------------------------------------------------ #
    # Output
    # ------------------------------------------------------------------ #
    def save_outputs(self):
        if not self.results:
            print("No draw results to save. Please run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
