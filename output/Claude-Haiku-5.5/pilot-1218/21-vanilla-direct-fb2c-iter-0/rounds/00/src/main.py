"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import MAX_PRIZES, VALID_WEIGHT_RULES, WEIGHT_RULE_LABELS, RuleConfigurator

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MAIN_MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules
6. Run lottery
7. View draw results
8. Show fairness report
9. Save results to TXT
0. Exit"""


def ask(prompt):
    return input(prompt).strip()


def ask_positive_int(prompt):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value > 0:
            return value
        print("Value must be a positive integer.")


def ask_int_in_range(prompt, low, high):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if low <= value <= high:
            return value
        print(f"Please enter a number between {low} and {high}.")


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please enter y or n.")


class LotteryApp:
    """Interactive controller tying together all modules."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_rules,
            "6": self._run_lottery,
            "7": self._view_results,
            "8": self._fairness_report,
            "9": self._save_results,
        }
        while True:
            print(MAIN_MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- employee list -----

    def _import_employees(self):
        path = ask("Enter the employee list file path: ").strip('"').strip("'")
        try:
            count = self.employee_manager.import_file(path)
        except ImportFormatError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止。")
            return
        print(f"Successfully imported {count} employee(s).")
        self._show_statistics()

    def _show_statistics(self):
        if not self._require_employees():
            return
        stats = self.employee_manager.get_statistics()
        print("\n--- Employee Statistics ---")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Dept {dept}: {count} person(s), {ratio * 100:.2f}%")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    def _preview(self):
        if not self._require_employees():
            return
        order = ask("Sort by length of employment: ascending (asc) or descending (desc) [desc]: ").lower()
        descending = order != "asc"
        records = self.employee_manager.preview(descending=descending)
        label = "descending" if descending else "ascending"
        print(f"\n--- Top {len(records)} employees by length of employment ({label}) ---")
        for index, emp in enumerate(records, start=1):
            print(
                f"{index:>2}. {emp['name']:<16} ID: {emp['employee_id']:<10} "
                f"Dept: {EmployeeManager.get_department(emp['employee_id'])} "
                f"Points: {emp['score']:<6} Tenure: {emp['tenure']} months"
            )

    def _query(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        emp = self.employee_manager.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("--- Employee Record ---")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {EmployeeManager.get_department(emp['employee_id'])}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment: {emp['tenure']} months")

    # ----- rules -----

    def _configure_rules(self):
        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show current rules")
            print("5. Finish configuration")
            choice = ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_rules()
            elif choice == "5":
                break
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if len(self.rules.get_prizes()) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes can be configured.")
            return
        name = ask("Prize name (must be unique): ")
        quantity = ask_positive_int("Number of items (positive integer): ")
        print("Weight calculation rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        weight_rule = None
        while weight_rule is None:
            weight_rule = WEIGHT_CHOICES.get(ask("Select weight rule (1-3): "))
            if weight_rule is None:
                print("Please enter 1, 2 or 3.")
        allow_duplicate = ask_yes_no("Allow repeated wins across later prizes? (y/n): ")
        try:
            self.rules.add_prize(name, quantity, weight_rule, allow_duplicate)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize added.")

    def _remove_prize(self):
        prizes = self.rules.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_rules()
        index = ask_int_in_range("Prize number to remove: ", 1, len(prizes)) - 1
        self.rules.remove_prize(index)
        print("Prize removed.")

    def _reorder_prizes(self):
        prizes = self.rules.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        self._show_rules()
        source = ask_int_in_range("Prize number to move: ", 1, len(prizes)) - 1
        destination = ask_int_in_range("New position: ", 1, len(prizes)) - 1
        self.rules.move_prize(source, destination)
        print("Prize order updated.")

    def _show_rules(self):
        prizes = self.rules.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current prizes (draw order):")
        for index, prize in enumerate(prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {repeat_text}"
            )

    # ----- draw -----

    def _run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.rules.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure lottery rules first.")
            return
        print(self.rules.build_summary(len(self.employee_manager.employees)))
        if not ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        print("\nDraw completed.")
        self.display.display_results()

    def _view_results(self):
        if not self.display.has_results():
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_results()

    def _fairness_report(self):
        if not self._require_employees():
            return
        if not self.display.has_results():
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if not self._require_employees():
            return
        if not self.display.has_results():
            print("No draw results available. Please run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")

    def _require_employees(self):
        if not self.employee_manager.has_employees():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")


if __name__ == "__main__":
    main()
