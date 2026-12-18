"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_config import LotteryConfig
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


class LotteryApp:
    MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. Employee list summary
 3. Preview / query employees
 4. Configure lottery prizes
 5. Run lottery
 6. View draw results
 7. View fairness report
 8. Save results to TXT
 0. Exit
"""

    def __init__(self):
        self.manager = EmployeeManager()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ----- helpers -----
    @staticmethod
    def _ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise SystemExit(0)

    def _ask_int(self, prompt):
        text = self._ask(prompt)
        try:
            return int(text)
        except ValueError:
            return None

    def _ask_yes_no(self, prompt):
        return self._ask(prompt + " [y/n]: ").lower() in ("y", "yes")

    # ----- menu actions -----
    def import_employees(self):
        path = self._ask("Enter path to employee file (CSV/TXT): ")
        if not path:
            print("No file path entered.")
            return
        try:
            self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        except OSError as exc:
            print(f"无法读取文件：{exc}")
            return
        except UnicodeDecodeError:
            print("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")
            return
        print("Import successful.")
        for line in self.manager.format_summary():
            print(line)
        self.has_results = False
        self.display.set_results({})

    def show_summary(self):
        for line in self.manager.format_summary():
            print(line)

    def preview_menu(self):
        if not self.manager.has_employees():
            print("Please import an employee list first.")
            return
        print("  a. Top 10 by tenure (ascending)")
        print("  d. Top 10 by tenure (descending)")
        print("  q. Query by employee ID")
        choice = self._ask("Choose: ").lower()
        if choice in ("a", "d"):
            records = self.manager.preview(ascending=(choice == "a"))
            self._print_employee_table(records)
        elif choice == "q":
            employee_id = self._ask("Employee ID: ")
            record = self.manager.query_by_id(employee_id)
            if record is None:
                print("No employee found with that ID.")
            else:
                self._print_employee_table([record])
        else:
            print("Invalid choice.")

    @staticmethod
    def _print_employee_table(records):
        print(f"  {'Name':<16}{'Employee ID':<14}{'Dept':<8}{'Points':<10}{'Tenure(m)':<10}")
        for record in records:
            print(
                f"  {record['name']:<16}{record['employee_id']:<14}"
                f"{record['employee_id'][:2]:<8}{record['score']:<10}{record['tenure']:<10}"
            )

    def configure_prizes(self):
        while True:
            print("\n--- Prize Configuration ---")
            for line in self.config.summary_lines():
                print(line)
            print("  a. Add prize")
            print("  r. Remove prize")
            print("  m. Move prize (change draw order)")
            print("  b. Back")
            choice = self._ask("Choose: ").lower()
            if choice == "a":
                self._add_prize()
            elif choice == "r":
                self._remove_prize()
            elif choice == "m":
                self._move_prize()
            elif choice == "b":
                return
            else:
                print("Invalid choice.")

    def _add_prize(self):
        if len(self.config.prizes) >= LotteryConfig.MAX_PRIZES:
            print(f"Maximum of {LotteryConfig.MAX_PRIZES} prizes reached.")
            return
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Number of items (positive integer): ")
        if quantity is None:
            print("Number of items must be an integer.")
            return
        print("Weight rule:")
        print("  1. Uniform weighting (equal)")
        print("  2. Points-based weighting (score, inversely proportional)")
        print("  3. Tenure-based weighting (tenure, proportional)")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        rule = rule_map.get(self._ask("Choose (1-3): "))
        if rule is None:
            print("Invalid weight rule.")
            return
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")
        try:
            prize = self.config.add_prize(name, quantity, rule, allow_duplicate)
            print(f"Prize added: {prize['name']}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self):
        index = self._ask_int("Prize number to remove: ")
        if index is None:
            print("Invalid number.")
            return
        try:
            removed = self.config.remove_prize(index - 1)
            print(f"Removed prize: {removed['name']}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _move_prize(self):
        source = self._ask_int("Prize number to move: ")
        target = self._ask_int("New position: ")
        if source is None or target is None:
            print("Invalid number.")
            return
        try:
            self.config.move_prize(source - 1, target - 1)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def run_lottery(self):
        if not self.manager.has_employees():
            print("Please import an employee list first.")
            return
        if self.config.is_empty():
            print("Please configure at least one prize first.")
            return
        print()
        for line in self.config.summary_lines():
            print(line)
        if not self._ask_yes_no("\nConfirm and start the draw?"):
            print("Draw cancelled.")
            return
        employees = self.manager.employees
        results = self.engine.execute_lottery(employees, self.config.prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()
        print()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")

    # ----- main loop -----
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_menu,
            "4": self.configure_prizes,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(self.MENU)
            choice = self._ask("Choose an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option.")
                continue
            action()


def main():
    try:
        LotteryApp().run()
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
