"""Entry point: interactive command-line interface of the lottery system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.lottery_rules import (  # noqa: E402
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
    LotteryRuleConfig,
)
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import (  # noqa: E402
    ask,
    ask_choice,
    ask_int,
    ask_yes_no,
    colorize,
)
from utils.file_utils import FileUtils  # noqa: E402


class LotteryApp:
    """Interactive application controller."""

    MENU = (
        "\n========== Cheng Qingdao District 1 Lottery System ==========\n"
        "1. Import employee list\n"
        "2. Show employee list statistics\n"
        "3. Preview employees (top 10 by length of employment)\n"
        "4. Query employee by ID\n"
        "5. Configure lottery rules and run draw\n"
        "6. View draw results\n"
        "7. View fairness report\n"
        "8. Save results and fairness report (TXT)\n"
        "0. Exit\n"
    )

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rules = LotteryRuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ----- main loop ----------------------------------------------------
    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        while True:
            print(self.MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print(colorize("Invalid option, please try again.", "red"))
                continue
            handler()

    # ----- employee list ------------------------------------------------
    def _import_employees(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(colorize(str(exc), "red"))
            return
        self.display.set_results({})
        print(colorize(f"Import successful: {count} employee(s) loaded.", "green"))
        self._print_summary()

    def _require_employees(self):
        if not self.employee_manager.is_loaded():
            print(colorize("Please import an employee list first.", "red"))
            return False
        return True

    def _print_summary(self):
        manager = self.employee_manager
        print("\n=== Employee List Summary ===")
        print(f"Source file: {manager.source_file_path}")
        print(f"Imported at: {manager.imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"Total number of people: {manager.total_count()}")
        print("Department headcount ratios (dept = first 2 digits of employee ID):")
        for code, count, ratio in manager.department_stats():
            print(f"  Dept {code}: {count} ({ratio:.2%})")
        stats = manager.points_stats()
        print(
            f"Participation points - max: {stats['max']}, min: {stats['min']}, "
            f"average: {stats['avg']:.2f}"
        )

    def _show_statistics(self):
        if self._require_employees():
            self._print_summary()

    def _print_employee_table(self, employees):
        print(f"  {'Name':<16}{'Employee ID':<14}{'Dept':<7}{'Points':<9}{'Tenure(m)':<10}")
        for employee in employees:
            print(
                f"  {employee.name:<16}{employee.employee_id:<14}{employee.department_code:<7}"
                f"{employee.participation_points:<9}{employee.length_of_employment_months:<10}"
            )

    def _preview(self):
        if not self._require_employees():
            return
        descending = ask_yes_no("Sort by length of employment descending? (y/n): ")
        order = "descending" if descending else "ascending"
        print(f"\n=== Preview: top 10 by length of employment ({order}) ===")
        self._print_employee_table(self.employee_manager.preview(descending=descending))

    def _query(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(colorize(f"No employee found with ID '{employee_id}'.", "red"))
            return
        print("\n=== Employee Details ===")
        print(f"Name: {employee.name}")
        print(f"Employee ID: {employee.employee_id}")
        print(f"Department: {employee.department_code}")
        print(f"Participation points: {employee.participation_points}")
        print(f"Length of employment: {employee.length_of_employment_months} months")

    # ----- lottery rules and draw ---------------------------------------
    def _ask_prize_name(self, rules):
        while True:
            name = ask("Prize name: ")
            if not name:
                print(colorize("Prize name cannot be empty.", "red"))
                continue
            if any(prize.name.lower() == name.lower() for prize in rules.prizes):
                print(colorize("Prize name must be unique.", "red"))
                continue
            return name

    def _configure_and_draw(self):
        if not self._require_employees():
            return
        rules = LotteryRuleConfig()
        print(f"\n=== Lottery Rule Configuration (maximum {rules.MAX_PRIZES} prizes) ===")
        while len(rules.prizes) < rules.MAX_PRIZES:
            if rules.prizes and not ask_yes_no("Add another prize? (y/n): "):
                break
            name = self._ask_prize_name(rules)
            quantity = ask_int("Number of items: ", minimum=1)
            print("Weighting rules:")
            print("  1. Uniform weighting - every employee has an equal chance")
            print("  2. Points-based weighting - probability proportional to participation points")
            print("  3. Tenure-based weighting - probability proportional to length of employment")
            print("  (individual weight = individual metric value / total metric value)")
            weight_choice = ask_choice("Select weighting rule [1-3]: ", list(WEIGHT_RULE_CHOICES))
            allow_repeat = ask_yes_no("Allow repeated wins for this prize? (y/n): ")
            try:
                rules.add_prize(
                    name, quantity, WEIGHT_RULE_CHOICES[weight_choice], allow_repeat
                )
            except ValueError as exc:
                print(colorize(str(exc), "red"))
                continue
            print(colorize(f"Prize '{name}' added.", "green"))

        if not rules.prizes:
            print(colorize("No prizes configured. Returning to menu.", "yellow"))
            return

        if ask_yes_no("Adjust the draw order? (y/n): "):
            self._adjust_order(rules)

        print(rules.summary_text())
        if rules.has_repeat_winner_risk():
            print(colorize("Reminder: repeated winners are possible under this configuration.", "yellow"))

        if not ask_yes_no("Confirm the configuration and start the draw? (y/n): "):
            print("Configuration cancelled.")
            return
        rules.confirm()
        self.rules = rules
        self._run_draw(rules)

    def _adjust_order(self, rules):
        while True:
            print("Current draw order:")
            for prize in sorted(rules.prizes, key=lambda p: p.draw_order):
                print(f"  {prize.draw_order}. {prize.name}")
            if not ask_yes_no("Move a prize to another position? (y/n): "):
                break
            source = ask_int("Current position of the prize: ", minimum=1)
            target = ask_int("New position: ", minimum=1)
            try:
                rules.move_prize(source - 1, target - 1)
            except ValueError as exc:
                print(colorize(str(exc), "red"))

    def _run_draw(self, rules):
        employees = self.employee_manager.to_engine_list()
        prizes = rules.to_engine_format()
        try:
            results = self.engine.execute_lottery(employees, prizes)
        except ValueError as exc:
            print(colorize(f"Draw failed: {exc}", "red"))
            return
        self.display.set_results(results)
        print(colorize("Draw completed.", "green"))
        self.display.show_results()

    # ----- results ------------------------------------------------------
    def _view_results(self):
        if not self.display.has_results():
            print(colorize("No draw results yet. Run a draw first (option 5).", "yellow"))
            return
        self.display.show_results()

    def _view_fairness(self):
        if not self._require_employees():
            return
        if not self.display.has_results():
            print(colorize("No draw results yet. Run a draw first (option 5).", "yellow"))
            return
        self.display.display_fairness_report(self.employee_manager.to_engine_list())

    def _save_results(self):
        if not self._require_employees():
            return
        if not self.display.has_results():
            print(colorize("No draw results yet. Run a draw first (option 5).", "yellow"))
            return
        path = self.display.save_report(self.employee_manager.to_engine_list())
        print(colorize(f"Results and fairness report saved to: {path}", "green"))


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
