"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeImportError, EmployeeManager, format_employee_table
from modules.lottery_config import MAX_PRIZES, WEIGHT_RULE_LABELS, LotteryConfiguration
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. View fairness report
8. Save results and fairness report to TXT
0. Exit
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotterySystemApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.config = LotteryConfiguration()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.view_statistics,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _ensure_loaded(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import one first (option 1).")
            return False
        return True

    def import_list(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        except (OSError, ValueError) as exc:
            print(f"导入失败：{exc}")
            return
        self.has_results = False
        print(f"Imported {len(employees)} employee(s) from {path}.")
        print(self.manager.format_summary())

    def view_statistics(self):
        if self._ensure_loaded():
            print(self.manager.format_summary())

    def preview(self):
        if not self._ensure_loaded():
            return
        order = input("Sort by tenure: [d]escending (default) / [a]scending: ").strip().lower()
        descending = order != "a"
        records = self.manager.preview(descending=descending)
        direction = "descending" if descending else "ascending"
        print(f"Top {len(records)} record(s) sorted by length of employment ({direction}):")
        print(format_employee_table(records))

    def query_employee(self):
        if not self._ensure_loaded():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(format_employee_table([employee]))

    def _input_prize(self):
        """Ask for one prize's settings until they are accepted."""
        while True:
            name = input("Prize name (must be unique): ").strip()
            quantity_text = input("Number of winners (positive integer): ").strip()
            print("Weighting rule:")
            print("  1. Uniform weighting (every employee has an equal chance)")
            print("  2. Points-based weighting (probability proportional to participation points)")
            print("  3. Tenure-based weighting (probability proportional to length of employment)")
            rule_choice = input("Select weighting rule (1/2/3): ").strip()
            allow_text = input("Allow repeated wins for this prize? (y/n): ").strip().lower()
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("Number of winners must be a positive integer. Please re-enter this prize.")
                continue
            if rule_choice not in WEIGHT_CHOICES:
                print("Invalid weighting rule. Please re-enter this prize.")
                continue
            try:
                self.config.add_prize(name, quantity, WEIGHT_CHOICES[rule_choice],
                                      allow_text == "y")
            except ValueError as exc:
                print(f"{exc} Please re-enter this prize.")
                continue
            print(f"Prize '{name}' added.")
            return

    def _adjust_order(self):
        print("Current order:")
        for prize in self.config.prizes:
            print(f"  {prize['order']}. {prize['name']}")
        text = input("Enter new order as comma-separated positions (e.g. 2,1,3), "
                     "or press Enter to keep: ").strip()
        if not text:
            return
        try:
            new_order = [int(part) for part in text.split(",")]
            self.config.reorder(new_order)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Invalid order, keeping current order. ({exc})")

    def configure_and_draw(self):
        if not self._ensure_loaded():
            return
        self.config = LotteryConfiguration()
        while True:
            self._input_prize()
            if len(self.config.prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if input("Add another prize? (y/n): ").strip().lower() != "y":
                break

        if len(self.config.prizes) > 1 and \
                input("Adjust prize order? (y/n): ").strip().lower() == "y":
            self._adjust_order()

        print(self.config.format_summary())
        if input("Confirm and start the draw? (y/n): ").strip().lower() != "y":
            print("Draw cancelled.")
            return

        self.config.confirm()
        try:
            results = self.engine.execute_lottery(self.manager.employees,
                                                  self.config.to_engine_prizes())
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self._ensure_loaded():
            return
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._ensure_loaded():
            return
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotterySystemApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
