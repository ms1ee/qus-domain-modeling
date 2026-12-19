"""Entry point of the Cheng Qingdao District 1 Lottery System (command-line interface)."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig, RULE_LABELS, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee statistics
3. Preview top 10 records by tenure
4. Query employee by ID
5. Configure lottery rules
6. Run lottery
7. View draw results
8. View fairness report
9. Save results and report to TXT
0. Exit
==============================================================="""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


class LotterySystem:
    """Interactive command-line controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self) -> None:
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_lottery,
            "7": self.view_results,
            "8": self.view_fairness_report,
            "9": self.save_outputs,
        }
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        while True:
            print(MENU_TEXT)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def import_employees(self) -> None:
        path = ask("Enter the path of the employee file (CSV/TXT): ")
        try:
            count = self.employee_manager.import_from_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"Successfully imported {count} employees.")
        self.employee_manager.print_statistics()

    def show_statistics(self) -> None:
        if not self._require_employees():
            return
        self.employee_manager.print_statistics()

    def preview_records(self) -> None:
        if not self._require_employees():
            return
        descending = ask_yes_no("Sort by tenure in descending order?")
        self.employee_manager.print_preview(descending)

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        record = self.employee_manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print("=== Employee Record ===")
        print(f"Name: {record['name']}")
        print(f"Employee ID: {record['employee_id']}")
        print(f"Department: {record['employee_id'][:2]}")
        print(f"Participation points: {record['score']}")
        print(f"Length of employment: {record['tenure']} months")

    def configure_rules(self) -> None:
        self.rule_config.clear()
        while len(self.rule_config.get_prizes()) < MAX_PRIZES:
            index = len(self.rule_config.get_prizes()) + 1
            print(f"\n-- Configuring prize {index} (maximum {MAX_PRIZES}) --")
            name = ask("Prize name (must be unique): ")
            quantity_text = ask("Number of items (positive integer): ")
            print("Weight calculation rule:")
            for key, rule in WEIGHT_CHOICES.items():
                print(f"  {key}. {RULE_LABELS[rule]}")
            weight_choice = ask("Select weight rule (1-3): ")
            allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
            try:
                quantity = int(quantity_text)
                if weight_choice not in WEIGHT_CHOICES:
                    raise ValueError("Invalid weight rule selection.")
                self.rule_config.add_prize(
                    name, quantity, WEIGHT_CHOICES[weight_choice], allow_duplicate
                )
                print("Prize added.")
            except ValueError as exc:
                print(f"Error: {exc}" if str(exc).isascii() else f"Error: {exc}")
                print("Prize was not added. Please try again.")
                continue
            if len(self.rule_config.get_prizes()) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not ask_yes_no("Add another prize?"):
                break

        if not self.rule_config.get_prizes():
            print("No prizes configured.")
            return

        print()
        print(self.rule_config.summary_text())
        if ask_yes_no("Confirm these rules? (Run the draw later from option 6)"):
            self.rule_config.confirm()
            print("Rules confirmed. You can now run the lottery (option 6).")
        else:
            self.rule_config.clear()
            print("Rules discarded.")

    def run_lottery(self) -> None:
        if not self._require_employees():
            return
        if not self.rule_config.confirmed:
            print("Please configure and confirm lottery rules first (option 5).")
            return
        if ask_yes_no("Adjust prize order before drawing?"):
            self.adjust_prize_order()
        print()
        print(self.rule_config.summary_text())
        if not ask_yes_no("Start the draw now?"):
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(
            self.employee_manager.employees, self.rule_config.get_prizes()
        )
        self.display.set_results(results)
        print("Draw completed. Use option 7 to view results.")

    def adjust_prize_order(self) -> None:
        while True:
            prizes = self.rule_config.get_prizes()
            print("Current prize order:")
            for position, prize in enumerate(prizes, start=1):
                print(f"  {position}. {prize['name']}")
            command = ask("Enter 'index u' to move up, 'index d' to move down, or press Enter to finish: ")
            if not command:
                break
            parts = command.split()
            if len(parts) != 2 or not parts[0].isdigit():
                print("Invalid input. Example: 2 u")
                continue
            try:
                self.rule_config.move_prize(int(parts[0]) - 1, parts[1])
            except ValueError as exc:
                print(f"Error: {exc}")

    def view_results(self) -> None:
        self.display.display_results()

    def view_fairness_report(self) -> None:
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self) -> None:
        if not self._require_employees():
            return
        if not self.display.has_results():
            print("No draw results available. The report will contain the fairness analysis only.")
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")


def main() -> None:
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the system.")


if __name__ == "__main__":
    main()
