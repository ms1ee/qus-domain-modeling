"""Command-line entry point of the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeImportError, EmployeeListManager
from modules.lottery_config import (
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    WEIGHT_RULE_OPTIONS,
    LotteryConfigurator,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee summary statistics
3. Preview top 10 by length of employment
4. Query employee by ID
5. Configure lottery rules and run draw
6. Re-run draw with confirmed rules
7. View draw results
8. Show fairness report
9. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.list_manager = EmployeeListManager(self.file_utils)
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    # ----------------------------------------------------------- input helpers
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt + " (y/n): ").lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    @property
    def employees(self):
        return self.list_manager.employees

    def _require_employees(self):
        if not self.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------------ main loop
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.rerun_draw,
            "7": self.view_results,
            "8": self.show_fairness,
            "9": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = self._ask("Select an option: ")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except (EOFError, KeyboardInterrupt):
                print("\nOperation cancelled.")

    # ------------------------------------------------------------ menu actions
    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ")
        if not path:
            print("No file path provided.")
            return
        try:
            self.list_manager.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        except OSError as error:
            print(f"无法读取文件：{error}")
            return
        except UnicodeDecodeError:
            print("导入失败：文件编码无法识别，请使用 UTF-8 编码。")
            return
        print(f"Successfully imported {len(self.employees)} employees.")
        print(self.list_manager.build_summary())

    def show_summary(self):
        if not self._require_employees():
            return
        print(self.list_manager.build_summary())

    def preview(self):
        if not self._require_employees():
            return
        order = self._ask("Sort by length of employment: (a)scending or (d)escending? [d]: ").lower()
        descending = order != "a"
        rows = self.list_manager.preview_top10(descending=descending)
        print("=== Preview: top 10 by length of employment ===")
        for index, employee in enumerate(rows, start=1):
            print(
                f"  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
            )

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.list_manager.query_by_id(employee_id)
        if employee is None:
            print("No employee found with this ID.")
            return
        print(
            f"Name: {employee['name']} | ID: {employee['employee_id']} | "
            f"Department: {employee['employee_id'][:2]} | Points: {employee['score']} | "
            f"Tenure: {employee['tenure']} months"
        )

    # --------------------------------------------------------- rule configuration
    def configure_and_draw(self):
        if not self._require_employees():
            return
        self.configurator = LotteryConfigurator()

        while len(self.configurator.prizes) < MAX_PRIZES:
            print(f"\n-- Configuring prize {len(self.configurator.prizes) + 1} of up to {MAX_PRIZES} --")
            self._prompt_and_add_prize()
            if len(self.configurator.prizes) >= MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        if not self.configurator.prizes:
            print("No prizes configured.")
            return

        if len(self.configurator.prizes) > 1 and self._ask_yes_no("Adjust prize order?"):
            self._adjust_prize_order()

        print()
        print(self.configurator.build_summary())
        if self.configurator.has_repeat_winner_risk():
            print(
                "WARNING: Repeated winners are possible. Some prizes allow repeat wins, "
                "so one employee may win more than one prize."
            )

        if not self._ask_yes_no("Confirm the rules and start the draw?"):
            print("Configuration was not confirmed. Draw cancelled.")
            return

        self.configurator.confirmed = True
        self.run_draw()

    def _prompt_and_add_prize(self):
        while True:
            name = self._ask("Prize name (unique): ")
            quantity_text = self._ask("Number of items (positive integer): ")
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("The number of items must be a positive integer.")
                continue

            print("Weight rule:")
            for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
                print(f"  {key}. {label}")
            print("  (Uniform: equal chance; Points: probability proportional to points;")
            print("   Tenure: probability proportional to length of employment)")
            rule_choice = self._ask("Select weight rule (1/2/3): ")
            if rule_choice not in WEIGHT_RULE_OPTIONS:
                print("Invalid weight rule choice.")
                continue
            weight_rule = WEIGHT_RULE_OPTIONS[rule_choice][0]

            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")
            try:
                self.configurator.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ValueError as error:
                print(f"Invalid prize configuration: {error}")
                continue
            print(f"Prize '{name}' added.")
            return

    def _adjust_prize_order(self):
        while True:
            print("Current prize order:")
            for position, prize in enumerate(self.configurator.prizes, start=1):
                print(f"  {position}. {prize['name']}")
            text = self._ask("Enter 'from to' positions to move a prize (empty to finish): ")
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Please enter two positive numbers, e.g. '2 1'.")
                continue
            from_index, to_index = int(parts[0]) - 1, int(parts[1]) - 1
            try:
                self.configurator.move_prize(from_index, to_index)
            except ValueError as error:
                print(error)

    def rerun_draw(self):
        if not self._require_employees():
            return
        if not self.configurator.confirmed or not self.configurator.prizes:
            print("No confirmed lottery rules. Please use option 5 first.")
            return
        self.run_draw()

    # --------------------------------------------------------------- drawing
    def run_draw(self):
        prizes = self.configurator.to_engine_prizes()
        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.\n")
        self.display.display_results()

    # --------------------------------------------------------------- results
    def view_results(self):
        if not self.has_results:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    app.run()


if __name__ == "__main__":
    main()
