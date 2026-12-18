"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeList, ImportValidationError  # noqa: E402
from modules.lottery_config import LotteryConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


class LotteryApp:
    """Interactive command-line application."""

    MENU = (
        "\n=== Cheng Qingdao District 1 Lottery System ===\n"
        "1. Import employee list\n"
        "2. Show statistics\n"
        "3. Preview records (top 10 by length of employment)\n"
        "4. Query employee by ID\n"
        "5. Configure prizes\n"
        "6. Run lottery\n"
        "7. View draw results\n"
        "8. Show fairness report\n"
        "9. Save results and report (TXT)\n"
        "0. Exit"
    )

    def __init__(self):
        self.employee_list = EmployeeList()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_prizes,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.show_fairness,
            "9": self.save_outputs,
        }
        while True:
            print(self.MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    def _require_employees(self):
        if not self.employee_list.employees:
            print("Please import an employee list first.")
            return False
        return True

    def _require_results(self):
        if not self.results:
            print("No draw results yet. Run the lottery first.")
            return False
        return True

    def import_list(self):
        path = input("Enter the path of the CSV/TXT employee file: ").strip().strip('"').strip("'")
        try:
            count = self.employee_list.import_file(path)
        except ImportValidationError as exc:
            print(f"导入失败：{exc}")
            return
        self.results = None
        print(f"Import successful. Total employees: {count}")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        stats = self.employee_list.statistics()
        print(f"\nTotal number of people: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept in stats["departments"]:
            print(f"  {dept['code']}: {dept['headcount']} ({dept['ratio'] * 100:.2f}%)")
        points = stats["points"]
        print(
            f"Participation points - max: {points['max']}, min: {points['min']}, "
            f"average: {points['avg']:.2f}"
        )

    def preview(self):
        if not self._require_employees():
            return
        choice = input("Sort by length of employment: 1) ascending  2) descending: ").strip()
        if choice not in ("1", "2"):
            print("Invalid choice.")
            return
        rows = self.employee_list.preview(descending=(choice == "2"))
        self._print_table(
            ["Name", "Employee ID", "Department", "Points", "Tenure(months)"],
            [[e["name"], e["employee_id"], e["employee_id"][:2], e["score"], e["tenure"]] for e in rows],
        )

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_list.query(employee_id)
        if employee is None:
            print("Employee not found.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def configure_prizes(self):
        while True:
            print("\n" + self.config.summary_text())
            print("\n1. Add prize")
            print("2. Adjust prize order")
            print("3. Finish configuration")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._move_prize()
            elif choice == "3":
                break
            else:
                print("Invalid option.")

    def _add_prize(self):
        if self.config.total_prizes >= LotteryConfig.MAX_PRIZES:
            print(f"At most {LotteryConfig.MAX_PRIZES} prizes can be configured.")
            return
        name = input("Prize name (must be unique): ").strip()
        quantity_text = input("Number of items (positive integer): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return

        print("Weight calculation rule:")
        for key, rule in LotteryConfig.RULE_CHOICES.items():
            print(f"  {key}. {LotteryConfig.RULE_LABELS[rule]}")
        rule_choice = input("Select a rule: ").strip()
        if rule_choice not in LotteryConfig.RULE_CHOICES:
            print("Invalid weight rule.")
            return
        weight_rule = LotteryConfig.RULE_CHOICES[rule_choice]

        allow_text = input("Allow repeated wins for this prize? (y/n): ").strip().lower()
        if allow_text not in ("y", "n"):
            print("Please answer y or n.")
            return

        try:
            self.config.add_prize(name, quantity, weight_rule, allow_text == "y")
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Invalid prize configuration: {exc}")

    def _move_prize(self):
        if self.config.total_prizes < 2:
            print("At least two prizes are required to adjust the order.")
            return
        try:
            source = int(input("Current position of the prize: ").strip())
            target = int(input("New position: ").strip())
            self.config.move_prize(source, target)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Invalid input: {exc}")

    def run_draw(self):
        if not self._require_employees():
            return
        if self.config.total_prizes == 0:
            print("Please configure at least one prize first.")
            return

        print("\n" + self.config.summary_text())
        if input("Confirm and start the draw? (y/n): ").strip().lower() != "y":
            print("Draw cancelled.")
            return

        self.config.confirmed = True
        try:
            results = self.engine.execute_lottery(
                self.employee_list.employees,
                self.config.to_engine_prizes(),
            )
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return

        self.results = results
        self.display.set_results(results)
        print("Draw completed.")

    def view_results(self):
        if not self._require_results():
            return
        self.display.set_results(self.results)
        self.display.display_results()

    def show_fairness(self):
        if not self._require_employees() or not self._require_results():
            return
        self.display.set_results(self.results)
        self.display.display_fairness_report(self.employee_list.employees)

    def save_outputs(self):
        if not self._require_employees() or not self._require_results():
            return
        self.display.set_results(self.results)
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results and fairness report saved to: {path}")

    @staticmethod
    def _print_table(headers, rows):
        if not rows:
            print("No records to display.")
            return
        table = [[str(cell) for cell in row] for row in rows]
        widths = [len(str(h)) for h in headers]
        for row in table:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        line = "  ".join(str(h).ljust(widths[i]) for i, h in enumerate(headers))
        print(line)
        print("-" * len(line))
        for row in table:
            print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
