"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import MAX_PRIZES, WEIGHT_RULE_LABELS, LotteryRuleConfigurator
from modules.result_display import ResultDisplay

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and run draw
6. View draw results
7. View fairness report
8. Save results and fairness report (TXT)
0. Exit
"""


class LotteryCLI:
    """Interactive console application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule = LotteryRuleConfigurator()
        self.display = ResultDisplay()
        self.results = None
        self.handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_outputs,
        }

    def run(self):
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        try:
            while True:
                choice = input(MENU_TEXT + "Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = self.handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                try:
                    handler()
                except (ValueError, OSError) as exc:
                    print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("Please import the employee list first (option 1).")
            return False
        return True

    def _ask_yes_no(self, prompt):
        return input(prompt).strip().lower() in ("y", "yes")

    def import_employees(self):
        path = input("Enter the employee file path (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        self.results = None
        print("Import successful.")
        self.employee_manager.print_summary()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.employee_manager.print_summary()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: 1) ascending  2) descending [1]: ").strip()
        descending = order == "2"
        records = self.employee_manager.preview(descending=descending, limit=10)
        self.employee_manager.print_table(records)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        self.employee_manager.print_table([employee])

    def _collect_prizes(self):
        while self.rule.total_prizes < MAX_PRIZES:
            print(f"\nConfiguring prize {self.rule.total_prizes + 1} (max {MAX_PRIZES}):")
            name = input("Prize name (must be unique): ")
            try:
                quantity = int(input("Number of items (positive integer): ").strip())
                print("Weight rules:")
                for key, label in (("1", "equal"), ("2", "score"), ("3", "tenure")):
                    print(f"  {key}. {WEIGHT_RULE_LABELS[WEIGHT_CHOICES[key]]}")
                choice = input("Select weight rule [1/2/3]: ").strip()
                if choice not in WEIGHT_CHOICES:
                    raise ValueError("Invalid weight rule choice.")
                allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
                self.rule.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_duplicate)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
                continue
            if self.rule.total_prizes >= MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

    def _adjust_order(self):
        if self.rule.total_prizes < 2:
            return
        print("\nCurrent prize order:")
        for prize in self.rule.prizes:
            print(f"  {prize['draw_order']}. {prize['name']}")
        answer = input(
            "Enter new order as numbers separated by spaces (e.g. 2 1 3), or press Enter to keep: "
        ).strip()
        if not answer:
            return
        try:
            order = [int(item) for item in answer.split()]
            self.rule.reorder(order)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Order not changed: {exc}")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        self.rule = LotteryRuleConfigurator()
        self._collect_prizes()
        if self.rule.total_prizes == 0:
            print("No prizes configured. Draw cancelled.")
            return
        self._adjust_order()
        print(self.rule.summary_text())
        if not self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        self.rule.confirm()

        engine = LotteryEngine()
        results = engine.execute_lottery(self.employee_manager.employees, self.rule.prizes)
        self.results = results
        self.display.set_results(results)
        print(
            f"\nDraw completed using {engine.algorithm_name}. "
            f"Started: {engine.started_at:%Y-%m-%d %H:%M:%S}, "
            f"finished: {engine.completed_at:%Y-%m-%d %H:%M:%S}"
        )
        self.display.display_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    def view_results(self):
        if not self.results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self):
        if not self.results:
            print("No draw results to save. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryCLI().run()


if __name__ == "__main__":
    main()
