"""Interactive command-line interface."""
from modules.employee_manager import EmployeeManager, EmployeeImportError, get_department
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


class LotteryCLI:
    WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    SEPARATOR = "-" * 70

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.employees = []
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ---- main loop ------------------------------------------------------

    def run(self):
        print("Welcome to the Cheng Qingdao District 1 Lottery System")
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_outputs,
        }
        while True:
            self._print_menu()
            choice = self._input("Please select an option: ")
            if choice is None:
                print()
                break
            if choice == "0":
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()
        print("Goodbye!")

    @staticmethod
    def _print_menu():
        print()
        print("==== Main Menu ====")
        print("1. Import employee list")
        print("2. Show statistics")
        print("3. Preview records (top 10 by length of employment)")
        print("4. Query employee by ID")
        print("5. Configure lottery rules and run draw")
        print("6. View draw results")
        print("7. Show fairness report")
        print("8. Save results and fairness report (TXT)")
        print("0. Exit")

    @staticmethod
    def _input(prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            return None

    def _ask(self, prompt):
        value = self._input(prompt)
        return "" if value is None else value

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    # ---- employee list --------------------------------------------------

    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ")
        if not path:
            print("No file path given.")
            return
        try:
            self.employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Import successful: {len(self.employees)} employee(s) loaded.")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        summary = self.employee_manager.summarize(self.employees)
        print(self.SEPARATOR)
        print("Employee Statistics")
        print(f"Total number of people: {summary['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, count, ratio in summary["departments"]:
            print(f"  Department {dept}: {count} ({ratio:.2%})")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['score_max']}")
        print(f"  Minimum: {summary['score_min']}")
        print(f"  Average: {summary['score_avg']:.2f}")
        print(self.SEPARATOR)

    def preview_records(self):
        if not self._require_employees():
            return
        order = self._ask("Sort by length of employment: 1) ascending 2) descending [1]: ") or "1"
        descending = order == "2"
        rows = self.employee_manager.preview(self.employees, descending=descending)
        print(f"Top {len(rows)} records sorted by length of employment "
              f"({'descending' if descending else 'ascending'}):")
        self._print_table(rows)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.employee_manager.query_by_id(self.employees, employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("Employee found:")
        self._print_table([employee])

    def _print_table(self, rows):
        print(f"{'#':>3} | {'Name':<15} | {'ID':<10} | {'Dept':<4} | {'Points':>6} | {'Tenure(m)':>9}")
        for index, emp in enumerate(rows, start=1):
            print(f"{index:>3} | {emp['name']:<15} | {emp['employee_id']:<10} | "
                  f"{get_department(emp['employee_id']):<4} | {emp['score']:>6} | {emp['tenure']:>9}")

    # ---- rules and draw -------------------------------------------------

    def configure_and_draw(self):
        if not self._require_employees():
            return
        self.rules = RuleConfigurator()
        while True:
            print()
            print("---- Lottery Rule Configuration ----")
            print("1. Add prize")
            print("2. Adjust prize order")
            print("3. Remove prize")
            print("4. Show current rules")
            print("5. Finish configuration")
            print("0. Cancel and return to main menu")
            choice = self._ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._adjust_order()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                self._show_rules()
            elif choice == "5":
                if not self.rules.prizes:
                    print("At least one prize must be configured.")
                    continue
                break
            else:
                print("Invalid option, please try again.")

        self._show_rules()
        if self.rules.has_repeat_risk():
            print("WARNING: Repeated winners are possible. A prize allowing repeat wins may "
                  "lead to the same person winning a later prize.")
        confirm = self._ask("Confirm and start the draw? (y/n): ").lower()
        if confirm not in ("y", "yes"):
            print("Draw cancelled.")
            return
        self._execute_draw()

    def _add_prize(self):
        if len(self.rules.prizes) >= RuleConfigurator.MAX_PRIZES:
            print(f"At most {RuleConfigurator.MAX_PRIZES} prizes can be configured.")
            return
        name = self._ask("Prize name (must be unique): ")
        quantity_text = self._ask("Number of items (positive integer): ")
        print("Weight rule:")
        print("  1) Uniform weighting (every employee has an equal chance)")
        print("  2) Points-based weighting (probability proportional to participation points)")
        print("  3) Tenure-based weighting (probability proportional to length of employment)")
        rule_choice = self._ask("Select weight rule [1-3]: ")
        dup_text = self._ask("Allow repeated wins? (y/n): ").lower()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        if rule_choice not in self.WEIGHT_CHOICES:
            print("Invalid weight rule.")
            return
        if dup_text not in ("y", "n", "yes", "no"):
            print("Please answer y or n for repeated wins.")
            return
        try:
            self.rules.add_prize(name, quantity, self.WEIGHT_CHOICES[rule_choice],
                                 dup_text in ("y", "yes"))
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize added.")

    def _adjust_order(self):
        prizes = self.rules.prizes
        if len(prizes) < 2:
            print("At least two prizes are needed to adjust the order.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']}")
        text = self._ask("Enter the new order as numbers separated by spaces or commas: ")
        try:
            new_order = [int(token) - 1 for token in text.replace(",", " ").split()]
            self.rules.reorder(new_order)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize order updated.")

    def _remove_prize(self):
        prizes = self.rules.prizes
        if not prizes:
            print("No prizes to remove.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']}")
        text = self._ask("Enter the number of the prize to remove: ")
        try:
            self.rules.remove_prize(int(text) - 1)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize removed.")

    def _show_rules(self):
        if not self.rules.prizes:
            print("No prizes configured.")
            return
        print(self.rules.summary_text())

    def _execute_draw(self):
        print("Starting the draw...")
        results = self.engine.execute_lottery(self.employees, self.rules.to_engine_prizes())
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.")
        self.display.display_results()

    # ---- results, verification and output -------------------------------

    def view_results(self):
        if not self.has_results:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employees)

    def save_outputs(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("No draw has been performed yet; the report will contain no winners.")
        path = self.display.save_report(self.employees)
        print(f"Report saved to: {path}")
