"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError, format_record
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import (
    LotteryRules,
    RuleError,
    MAX_PRIZES,
    WEIGHT_RULES,
    WEIGHT_RULE_LABELS,
)
from modules.result_display import ResultDisplay

TITLE = "Cheng Qingdao District 1 Lottery System"
MENU = """
==== Main Menu ====
1. Import employee list
2. Show employee statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes
6. Run lottery
7. View draw results
8. Show fairness report
9. Save results to TXT file
0. Exit
"""


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = LotteryRules()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        print(TITLE)
        try:
            while True:
                print(MENU)
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_statistics()
                elif choice == "3":
                    self.preview_records()
                elif choice == "4":
                    self.query_employee()
                elif choice == "5":
                    self.configure_prizes()
                elif choice == "6":
                    self.run_lottery()
                elif choice == "7":
                    self.view_results()
                elif choice == "8":
                    self.show_fairness_report()
                elif choice == "9":
                    self.save_results()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting program.")

    @staticmethod
    def _ask(prompt):
        return input(prompt)

    def _ask_positive_int(self, prompt):
        while True:
            text = self._ask(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value > 0:
                return value
            print("The value must be a positive integer.")

    def _ask_yes_no(self, prompt):
        while True:
            text = self._ask(prompt).strip().lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("Please answer y or n.")

    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.employee_manager.import_from_file(path)
        except EmployeeImportError as error:
            print(str(error))
            return
        print(f"Import successful: {len(employees)} employee(s) loaded.")
        self.show_statistics()

    def show_statistics(self):
        print("\n".join(self.employee_manager.format_statistics()))

    def preview_records(self):
        if not self.employee_manager.employees:
            print("No employee data loaded. Please import the employee list first.")
            return
        order = self._ask("Sort by length of employment (asc/desc) [desc]: ").strip().lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        records = self.employee_manager.preview(order=order, limit=10)
        print(f"Top {len(records)} records sorted by length of employment ({order}):")
        for index, employee in enumerate(records, start=1):
            print(f"  {index}. {format_record(employee)}")

    def query_employee(self):
        if not self.employee_manager.employees:
            print("No employee data loaded. Please import the employee list first.")
            return
        employee_id = self._ask("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(format_record(employee))

    def configure_prizes(self):
        while True:
            print("\n==== Prize Configuration ====")
            print(self.rules.get_summary())
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Adjust prize order")
            print("0. Back to main menu")
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if self.rules.prize_count() >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return

        name = self._ask("Prize name: ").strip()
        quantity = self._ask_positive_int("Number of items: ")

        print("Weight calculation rule:")
        print("  1. Uniform weighting (equal chance for everyone)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        while True:
            choice = self._ask("Select weight rule (1/2/3): ").strip()
            if choice in rule_map:
                weight_rule = rule_map[choice]
                break
            print("Please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        try:
            prize = self.rules.add_prize(name, quantity, weight_rule, allow_duplicate)
        except RuleError as error:
            print(f"Error: {error}")
            return
        print(
            f"Prize added: {prize['name']} ({WEIGHT_RULE_LABELS[prize['weight_rule']]}, "
            f"quantity {prize['quantity']})"
        )

    def _remove_prize(self):
        if self.rules.prize_count() == 0:
            print("No prizes to remove.")
            return
        index = self._ask_positive_int("Prize number to remove: ") - 1
        try:
            removed = self.rules.remove_prize(index)
        except RuleError as error:
            print(f"Error: {error}")
            return
        print(f"Removed prize: {removed['name']}")

    def _reorder_prizes(self):
        if self.rules.prize_count() < 2:
            print("At least two prizes are required to change the order.")
            return
        text = self._ask("Enter new order as prize numbers separated by commas (e.g. 2,1,3): ")
        try:
            order = [int(part.strip()) - 1 for part in text.split(",") if part.strip()]
        except ValueError:
            print("Invalid input. Please enter numbers separated by commas.")
            return
        try:
            self.rules.reorder(order)
        except RuleError as error:
            print(f"Error: {error}")
            return
        print("Prize order updated.")

    def run_lottery(self):
        if not self.employee_manager.employees:
            print("Please import the employee list first.")
            return
        if self.rules.prize_count() == 0:
            print("Please configure at least one prize first.")
            return

        print("\n==== Rule Summary ====")
        print(self.rules.get_summary())
        if self.rules.has_duplicate_risk():
            print("Reminder: repeated winners are possible under the current configuration.")

        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rules.get_prizes(),
        )
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results available. Please run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
