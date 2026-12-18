"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
from modules.employee_list import EmployeeImportError, EmployeeList, format_records
from modules.lottery_config import MAX_PRIZES, LotteryConfiguration, PrizeConfigError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils

MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
 1. Import employee list
 2. Show employee statistics summary
 3. Preview records (top 10 by length of employment)
 4. Query employee by ID
 5. Configure lottery rules (prizes)
 6. Run lottery draw
 7. View draw results and fairness report
 8. Save results and fairness report to TXT
 0. Exit
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    return input(prompt).strip()


class LotteryApp:
    def __init__(self):
        self.file_utils = FileUtils()
        self.employees = EmployeeList(self.file_utils)
        self.config = LotteryConfiguration(max_prizes=MAX_PRIZES)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    def run(self):
        actions = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure,
            "6": self._run_draw,
            "7": self._view_results,
            "8": self._save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    def _import_list(self):
        path = ask("Enter the employee list file path (CSV/TXT): ").strip('"').strip("'")
        try:
            count = self.employees.import_file(path)
        except EmployeeImportError as error:
            print(error)
            return
        except FileNotFoundError as error:
            print(error)
            return
        except ValueError as error:
            print(error)
            return
        self.display.set_results({})
        print("Import successful: {0} employees loaded.".format(count))
        print(self.employees.format_summary())

    def _require_employees(self):
        if self.employees.total_count == 0:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _show_summary(self):
        if not self._require_employees():
            return
        print(self.employees.format_summary())

    def _preview(self):
        if not self._require_employees():
            return
        order = ask("Sort by length of employment: [a] ascending / [d] descending (default d): ").lower()
        descending = order != "a"
        records = self.employees.preview(descending=descending, limit=10)
        print(format_records(records))

    def _query(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        record = self.employees.find_by_id(employee_id)
        if record is None:
            print("No employee found with ID: " + employee_id)
            return
        print(format_records([record]))

    def _configure(self):
        """Configure prizes. Returns True when the user confirms the rules."""
        while True:
            print(self.config.rule_summary())
            print("\nOptions: [a] add prize  [m] move prize  [d] delete prize  [c] confirm rules  [b] back")
            choice = ask("Select: ").lower()
            if choice == "a":
                self._add_prize()
            elif choice == "m":
                self._move_prize()
            elif choice == "d":
                self._delete_prize()
            elif choice == "c":
                if not self.config.prizes:
                    print("Please add at least one prize before confirming.")
                    continue
                print(self.config.rule_summary())
                answer = ask("Confirm these rules and proceed to the draw? [y/n]: ").lower()
                if answer == "y":
                    self.config.confirm()
                    print("Rules confirmed.")
                    return True
            elif choice == "b":
                return False
            else:
                print("Invalid option.")

    def _add_prize(self):
        if self.config.total_prizes >= self.config.max_prizes:
            print("A maximum of {0} prizes is allowed.".format(self.config.max_prizes))
            return
        name = ask("Prize name (must be unique): ")
        quantity_text = ask("Number of items (positive integer): ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weight rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        rule = WEIGHT_CHOICES.get(ask("Select weight rule [1-3]: "))
        if rule is None:
            print("Invalid weight rule.")
            return
        repeat = ask("Allow repeated wins for this prize? [y/n]: ").lower()
        if repeat not in ("y", "n"):
            print("Please answer y or n.")
            return
        try:
            self.config.add_prize(name, quantity, rule, repeat == "y")
            print("Prize added.")
        except PrizeConfigError as error:
            print(error)

    def _move_prize(self):
        if len(self.config.prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        try:
            source = int(ask("Prize number to move: ")) - 1
            target = int(ask("New position: ")) - 1
            self.config.move_prize(source, target)
            print("Prize order updated.")
        except ValueError:
            print("Please enter valid numbers.")
        except PrizeConfigError as error:
            print(error)

    def _delete_prize(self):
        try:
            index = int(ask("Prize number to delete: ")) - 1
            removed = self.config.remove_prize(index)
            print("Deleted prize: " + removed["name"])
        except ValueError:
            print("Please enter a valid number.")
        except PrizeConfigError as error:
            print(error)

    def _run_draw(self):
        if not self._require_employees():
            return
        if not self.config.user_confirmed:
            print("Lottery rules must be configured and confirmed before drawing.")
            if not self._configure():
                return
        print("Starting the lottery draw...")
        results = self.engine.execute_lottery(
            self.employees.employees, self.config.to_engine_prizes()
        )
        self.display.set_results(results)
        self.display.display_results()
        self.display.display_fairness_report(self.employees.employees)

    def _view_results(self):
        if not self.display.has_results():
            print("No draw results available. Run a draw first (option 6).")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.employees.employees)

    def _save_results(self):
        if not self.display.has_results():
            print("No draw results available. Run a draw first (option 6).")
            return
        path = self.display.save_report(self.employees.employees)
        print("Results saved to: " + path)


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
