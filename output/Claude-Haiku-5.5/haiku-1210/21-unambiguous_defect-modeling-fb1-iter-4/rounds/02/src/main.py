"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeList
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfig
from utils.file_utils import EmployeeImportError


class LotteryApp:
    MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview / query employees
4. Configure lottery rules
5. Run lottery draw
6. View draw results
7. View fairness report
8. Save results and report to TXT
0. Exit
=============================================================="""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _input(prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise SystemExit(0)

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(f"{prompt} (y/n): ").lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def _ask_int(self, prompt):
        while True:
            text = self._input(prompt)
            try:
                return int(text)
            except ValueError:
                print("Please enter a valid integer.")

    def _require_employees(self):
        if not self.employee_list.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_or_query,
            "4": self.configure_rules,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_outputs,
        }
        while True:
            print(self.MENU)
            choice = self._input("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            try:
                handler()
            except ValueError as exc:
                print(f"Error: {exc}")

    # ------------------------------------------------------------------ #
    # Employee list
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = self._input("Enter the path of the employee file (CSV/TXT): ").strip("\"' ")
        try:
            count = self.employee_list.import_file(path)
        except (EmployeeImportError, OSError) as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Import successful: {count} employee record(s) loaded from {path}.")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        stats = self.employee_list.statistics()
        print("\n=== Employee Statistics ===")
        print(f"Total people: {stats['total_people']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for code, info in self.employee_list.department_headcount().items():
            print(f"  {code}: {info['headcount']} ({info['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['max_points']}")
        print(f"  Minimum: {stats['min_points']}")
        print(f"  Average: {stats['average_points']:.2f}")

    def preview_or_query(self):
        if not self._require_employees():
            return
        print("a. Top 10 by length of employment (ascending)")
        print("b. Top 10 by length of employment (descending)")
        print("c. Query employee by ID")
        choice = self._input("Select: ").lower()
        if choice in ("a", "b"):
            order = "asc" if choice == "a" else "desc"
            rows = self.employee_list.preview(order)
            print(f"\n=== Top {len(rows)} by length of employment ({order}) ===")
            self._print_employee_rows(rows)
        elif choice == "c":
            employee_id = self._input("Enter employee ID: ")
            employee = self.employee_list.query_by_id(employee_id)
            if employee is None:
                print("No employee found with that ID.")
            else:
                self._print_employee_rows([employee])
        else:
            print("Invalid selection.")

    @staticmethod
    def _print_employee_rows(rows):
        for index, e in enumerate(rows, start=1):
            print(
                f"{index:>3}. {e['name']} | ID: {e['employee_id']} | Dept: {e['employee_id'][:2]} | "
                f"Points: {e['score']} | Tenure: {e['tenure']} months"
            )

    # ------------------------------------------------------------------ #
    # Rules
    # ------------------------------------------------------------------ #
    def configure_rules(self):
        if not self._require_employees():
            return
        self.rule_config.reset()
        print("Weighting options: 1 = Uniform, 2 = Points-based, 3 = Tenure-based")

        while len(self.rule_config.prizes) < RuleConfig.MAX_PRIZES:
            if not self._ask_yes_no("Add a prize?"):
                break
            self._add_prize_interactive()

        if not self.rule_config.prizes:
            print("No prizes configured.")
            return

        if self._ask_yes_no("Adjust the prize draw order?"):
            self._adjust_order_interactive()

        print()
        print(self.rule_config.summary())
        if self._ask_yes_no("Confirm the rules and proceed to the draw process?"):
            self.rule_config.confirm()
            print("Rules confirmed. Use option 5 to run the draw.")
        else:
            print("Rules not confirmed.")

    def _add_prize_interactive(self):
        while True:
            name = self._input("Prize name (must be unique): ")
            quantity_text = self._input("Number of items (positive integer): ")
            weight_text = self._input("Weighting rule (1 = Uniform, 2 = Points, 3 = Tenure): ")
            allow = self._ask_yes_no("Allow repeated wins for this prize?")
            weight_rule = {"1": "equal", "2": "score", "3": "tenure"}.get(weight_text)
            try:
                quantity = int(quantity_text)
                if weight_rule is None:
                    raise ValueError("Weighting rule must be 1, 2 or 3.")
                self.rule_config.add_prize(name, quantity, weight_rule, allow)
                print(f"Prize '{name}' added.")
                return
            except ValueError as exc:
                print(f"Invalid prize configuration: {exc}")
                if not self._ask_yes_no("Try again?"):
                    return

    def _adjust_order_interactive(self):
        while True:
            for position, prize in enumerate(self.rule_config.prizes, start=1):
                print(f"{position}. {prize['name']}")
            text = self._input("Enter the new order as positions separated by commas (e.g. 2,1): ")
            try:
                new_order = [int(part) for part in text.replace(" ", "").split(",") if part]
                self.rule_config.reorder(new_order)
                print("Draw order updated.")
                return
            except ValueError as exc:
                print(f"Invalid order: {exc}")
                if not self._ask_yes_no("Try again?"):
                    return

    # ------------------------------------------------------------------ #
    # Draw
    # ------------------------------------------------------------------ #
    def run_draw(self):
        if not self._require_employees():
            return
        if not self.rule_config.prizes or not self.rule_config.user_confirmed:
            print("Please configure and confirm lottery rules first (option 4).")
            return
        if self._ask_yes_no("Adjust the prize draw order before drawing?"):
            self._adjust_order_interactive()
        results = self.engine.execute_lottery(
            self.employee_list.employees,
            self.rule_config.to_engine_prizes(),
        )
        self.display.set_results(results)
        print("\nDraw finished.")
        self.display.display_results()

    def view_results(self):
        self.display.display_results()

    def view_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_outputs(self):
        if not self._require_employees():
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
