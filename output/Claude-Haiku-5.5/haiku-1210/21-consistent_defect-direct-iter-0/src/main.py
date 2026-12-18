"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import EmployeeImportError, FileUtils  # noqa: E402

MAX_PRIZES = 5
WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting (inversely proportional to points)"),
    "3": ("tenure", "Tenure-based weighting (proportional to length of employment)"),
}
WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_OPTIONS.values()}


class LotterySystem:
    """Interactive menu-driven application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.employees = []
        self.prizes = []
        self.results = None

    # ----- Input helpers -----

    @staticmethod
    def _input(prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise SystemExit(0)

    def ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def ask_positive_int(self, prompt):
        while True:
            raw = self._input(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value > 0:
                return value
            print("The value must be a positive integer.")

    # ----- Main loop -----

    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            self.print_menu()
            choice = self._input("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option. Please try again.")
                continue
            action()

    @staticmethod
    def print_menu():
        print()
        print("==== Cheng Qingdao District 1 Lottery System ====")
        print("1. Import employee list")
        print("2. Show summary statistics")
        print("3. Preview records (top 10 by length of employment)")
        print("4. Query employee by ID")
        print("5. Configure lottery rules and run draw")
        print("6. View draw results")
        print("7. Show fairness report")
        print("8. Save results and report to TXT")
        print("0. Exit")

    # ----- Employee list -----

    def import_list(self):
        path = self._input("Enter path to employee list (CSV/TXT): ").strip("\"' ")
        try:
            employees = self.file_utils.load_employees(path)
        except EmployeeImportError as exc:
            print("错误：{}".format(exc))
            return
        self.employees = employees
        print("Imported {} employee record(s).".format(len(employees)))
        self.show_summary()

    def show_summary(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        summary = self.file_utils.summarize(self.employees)
        print("Total employees: {}".format(summary["total"]))
        print("Department headcount ratios:")
        for dept, info in summary["departments"].items():
            print("  Dept {}: {} ({:.2%})".format(dept, info["count"], info["ratio"]))
        print("Participation points - max: {}, min: {}, average: {:.2f}".format(
            summary["score_max"], summary["score_min"], summary["score_avg"]))

    def preview(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        print("1. Ascending   2. Descending")
        descending = self._input("Select sort order: ") == "2"
        sorted_employees = self.file_utils.sort_by_tenure(self.employees, descending)
        self.print_table(sorted_employees[:10])

    def query(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        employee_id = self._input("Enter employee ID: ")
        employee = self.file_utils.find_by_id(self.employees, employee_id)
        if employee is None:
            print("No employee found with ID {}.".format(employee_id))
            return
        self.print_table([employee])

    @staticmethod
    def print_table(employees):
        print("{:<8}{:<16}{:<14}{:<12}{:<10}{:<18}".format(
            "Index", "Name", "Employee ID", "Department", "Points", "Tenure(months)"))
        for index, employee in enumerate(employees, start=1):
            print("{:<8}{:<16}{:<14}{:<12}{:<10}{:<18}".format(
                index, employee["name"], employee["employee_id"],
                FileUtils.department_of(employee["employee_id"]),
                employee["score"], employee["tenure"]))

    # ----- Lottery configuration and draw -----

    def configure_and_draw(self):
        if not self.employees:
            print("Please import an employee list first.")
            return
        prizes = self.configure_prizes()
        if not prizes:
            return
        self.show_rule_summary(prizes)
        if not self.ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        prizes = self.adjust_order(prizes)
        self.prizes = prizes
        self.results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(self.results)
        print("Draw completed. Use the menu to view results, fairness report, or save.")

    def configure_prizes(self):
        prizes = []
        names = set()
        while len(prizes) < MAX_PRIZES:
            print("--- Prize {} ---".format(len(prizes) + 1))
            name = self._input("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in names:
                print("Prize name must be unique.")
                continue
            quantity = self.ask_positive_int("Number of items: ")

            print("Weight calculation rule:")
            for key, (_, label) in WEIGHT_OPTIONS.items():
                print("  {}. {}".format(key, label))
            weight_rule = None
            while weight_rule is None:
                choice = self._input("Select weight rule (1-3): ")
                if choice in WEIGHT_OPTIONS:
                    weight_rule = WEIGHT_OPTIONS[choice][0]
                else:
                    print("Please select 1, 2 or 3.")

            allow_duplicate = self.ask_yes_no(
                "Allow repeated wins (draw people who won an earlier prize)? (y/n): ")

            prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            })
            names.add(name)

            if len(prizes) >= MAX_PRIZES:
                print("Maximum of {} prizes reached.".format(MAX_PRIZES))
                break
            if not self.ask_yes_no("Add another prize? (y/n): "):
                break
        return prizes

    @staticmethod
    def show_rule_summary(prizes):
        print("=== Rule Summary ===")
        for index, prize in enumerate(prizes, start=1):
            print("{}. {} | items: {} | weighting: {} | repeated wins: {}".format(
                index, prize["name"], prize["quantity"],
                WEIGHT_LABELS[prize["weight_rule"]],
                "allowed" if prize["allow_duplicate"] else "not allowed"))
        print("Total number of prizes: {}".format(len(prizes)))
        if any(prize["allow_duplicate"] for prize in prizes) and len(prizes) > 1:
            print("WARNING: There is a risk of repeated winners under the current rules.")

    def adjust_order(self, prizes):
        while True:
            print("Current prize order:")
            for index, prize in enumerate(prizes, start=1):
                print("  {}. {}".format(index, prize["name"]))
            if not self.ask_yes_no("Adjust prize order? (y/n): "):
                return prizes
            raw = self._input("Enter new order as comma-separated numbers (e.g. 2,1,3): ")
            try:
                order = [int(item.strip()) for item in raw.split(",")]
            except ValueError:
                print("Invalid input. Please enter numbers separated by commas.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print("The order must include each prize number exactly once.")
                continue
            prizes = [prizes[number - 1] for number in order]

    # ----- Results -----

    def view_results(self):
        if self.results is None:
            print("No draw results yet. Please run the draw first.")
            return
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("No draw results yet. Please run the draw first.")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if self.results is None:
            print("No draw results yet. Please run the draw first.")
            return
        path = self.display.save_report(self.employees)
        print("Results saved to: {}".format(path))


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
