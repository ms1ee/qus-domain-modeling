import sys

from modules.employee_manager import EmployeeManager, EmployeeFormatError
from modules.rule_config import RuleConfig, RuleError, WEIGHT_RULE_LABELS
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.console import ask, ask_yes_no

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
==============================================================="""


class LotteryApp:
    """Interactive command-line controller for the lottery system."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please run option 1 first.")
            return False
        return True

    def _require_results(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first (option 5).")
            return False
        return True

    def import_list(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"').strip("'")
        try:
            employees = self.manager.load_file(path)
        except EmployeeFormatError as exc:
            print(exc)
            return
        print(f"Import successful: {len(employees)} records loaded.")
        self.manager.print_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.manager.print_statistics()

    def preview_records(self):
        if not self._require_employees():
            return
        order = ask("Sort by length of employment: 1) ascending  2) descending [1]: ") or "1"
        ascending = order != "2"
        self.manager.print_preview(ascending=ascending)

    def query_employee(self):
        if not self._require_employees():
            return
        emp_id = ask("Enter employee ID: ")
        self.manager.print_query(emp_id)

    def _input_prize(self, rules):
        while True:
            name = ask("Prize name: ")
            qty_text = ask("Number of items (positive integer): ")
            print("Weight rule:")
            print("  1) " + WEIGHT_RULE_LABELS["equal"])
            print("  2) " + WEIGHT_RULE_LABELS["score"])
            print("  3) " + WEIGHT_RULE_LABELS["tenure"])
            choice = ask("Choose weight rule [1-3]: ")
            allow_dup = ask_yes_no(
                "Allow repeated wins (winners stay in the pool for later prizes)? (y/n): "
            )
            try:
                quantity = int(qty_text)
            except ValueError:
                print("Error: the number of items must be a positive integer. Please re-enter this prize.")
                continue
            if choice not in WEIGHT_CHOICES:
                print("Error: invalid weight rule choice. Please re-enter this prize.")
                continue
            try:
                rules.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_dup)
                print(f"Prize '{name.strip()}' added.")
                return
            except RuleError as exc:
                print(f"Error: {exc} Please re-enter this prize.")

    def configure_and_draw(self):
        if not self._require_employees():
            return

        rules = RuleConfig()
        print("\n-- Prize configuration (maximum 5 prizes) --")
        while True:
            self._input_prize(rules)
            if rules.total_prizes() >= RuleConfig.MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not ask_yes_no("Add another prize? (y/n): "):
                break

        if rules.total_prizes() > 1 and ask_yes_no("Adjust prize order? (y/n): "):
            for i, line in enumerate(rules.summary_lines()[1:-2] if False else rules.order_lines(), 1):
                print(line)
            order_text = ask("Enter new order as numbers separated by spaces (e.g. 2 1 3): ")
            try:
                new_order = [int(x) - 1 for x in order_text.split()]
                rules.reorder(new_order)
            except (ValueError, RuleError) as exc:
                print(f"Error: invalid order ({exc}). Keeping the original order.")

        print()
        for line in rules.summary_lines():
            print(line)
        if rules.has_repeat_risk():
            print("WARNING: Repeated winners are possible. Some employees may win more than one prize.")

        if not ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(self.manager.employees, rules.to_engine_prizes())
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.\n")
        self.display.display_results()

    def view_results(self):
        if not self._require_results():
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees() or not self._require_results():
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._require_employees() or not self._require_results():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    sys.exit(main())
