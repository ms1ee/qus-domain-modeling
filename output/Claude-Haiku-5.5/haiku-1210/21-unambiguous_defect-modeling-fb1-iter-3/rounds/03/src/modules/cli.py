"""Interactive command-line interface for the lottery system."""

from modules.employee_list import EmployeeList, EmployeeImportError
from modules.lottery_rule import LotteryRule, WEIGHT_CHOICES, WEIGHT_LABELS
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


class LotterySystemCLI:
    MENU = (
        "\n========== Cheng Qingdao District 1 Lottery System ==========\n"
        "1. Import employee list\n"
        "2. Show employee list summary\n"
        "3. Preview records (top 10 by length of employment)\n"
        "4. Query employee by ID\n"
        "5. Configure lottery rules and run draw\n"
        "6. View draw results\n"
        "7. Show fairness report\n"
        "8. Save draw results and fairness report (TXT)\n"
        "0. Exit"
    )

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_list = EmployeeList(self.file_utils)
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save_results,
        }
        while True:
            print(self.MENU)
            try:
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break
            except Exception as exc:  # keep the CLI alive on unexpected errors
                print(f"Error: {exc}")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes_no(self, prompt, default=False):
        suffix = " [Y/n]: " if default else " [y/N]: "
        answer = self._ask(prompt + suffix).lower()
        if not answer:
            return default
        return answer in ("y", "yes")

    # ------------------------------------------------------------------ #
    # Employee list management
    # ------------------------------------------------------------------ #
    def _import_list(self):
        path = self._ask("Enter the employee file path (CSV/TXT): ")
        try:
            self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print("Import succeeded.")
        print(self.employee_list.format_summary())

    def _show_summary(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import first.")
            return
        print(self.employee_list.format_summary())

    def _preview(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import first.")
            return
        order = self._ask("Sort by length of employment: 1) Descending  2) Ascending [1]: ")
        descending = order != "2"
        records = self.employee_list.preview(descending=descending, limit=10)
        print(f"\n{'No.':>4} {'Name':<16} {'Employee ID':<14} {'Points':>8} {'Tenure(m)':>10}")
        for idx, emp in enumerate(records, 1):
            print(
                f"{idx:>4} {emp['name']:<16} {emp['employee_id']:<14} "
                f"{emp['score']:>8} {emp['tenure']:>10}"
            )

    def _query(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import first.")
            return
        emp_id = self._ask("Enter employee ID: ")
        emp = self.employee_list.find_by_id(emp_id)
        if emp is None:
            print(f"Employee ID '{emp_id}' not found.")
            return
        print(
            f"Name: {emp['name']}\n"
            f"Employee ID: {emp['employee_id']}\n"
            f"Department: {emp['employee_id'][:2]}\n"
            f"Participation points: {emp['score']}\n"
            f"Length of employment: {emp['tenure']} months"
        )

    # ------------------------------------------------------------------ #
    # Rule configuration and draw
    # ------------------------------------------------------------------ #
    def _input_prize(self, rule):
        name = self._ask("Prize name: ")
        qty_text = self._ask("Number of items (positive integer): ")
        try:
            quantity = int(qty_text)
        except ValueError:
            raise ValueError("Number of items must be a positive integer.")

        print("Weight rule: 1) Uniform  2) Points-based  3) Tenure-based")
        choice = self._ask("Choose weight rule (1/2/3): ")
        if choice not in WEIGHT_CHOICES:
            raise ValueError("Invalid weight rule choice.")
        allow_repeat = self._ask_yes_no("Allow repeated wins for this prize?", default=False)
        rule.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_repeat)
        print(f"Prize '{name.strip()}' added.")

    def _adjust_order(self, rule):
        while True:
            print("Current draw order:")
            for idx, prize in enumerate(rule.prizes, 1):
                print(f"  {idx}. {prize['name']}")
            text = self._ask("Enter 'FROM TO' to move a prize, or press Enter to finish: ")
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                print("Invalid input. Use the format: FROM TO (e.g. 2 1).")
                continue
            try:
                rule.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                print(exc)

    def _configure_and_draw(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import first.")
            return

        self.rule = LotteryRule()
        while self.rule.total_prizes < LotteryRule.MAX_PRIZES:
            if self.rule.total_prizes >= 1 and not self._ask_yes_no("Add another prize?", default=False):
                break
            try:
                self._input_prize(self.rule)
            except ValueError as exc:
                print(f"Invalid prize: {exc}")

        if self.rule.total_prizes == 0:
            print("No prizes configured. Draw cancelled.")
            return

        if self._ask_yes_no("Adjust the prize draw order?", default=False):
            self._adjust_order(self.rule)

        print(self.rule.describe())
        if not self._ask_yes_no("Confirm the rules and start the draw?", default=False):
            print("Draw cancelled.")
            return

        self.rule.confirm()
        self._run_draw()

    def _run_draw(self):
        employees = self.employee_list.employees
        print("Starting lottery draw...")
        results = self.engine.execute_lottery(employees, self.rule.to_engine_prizes())
        self.display.set_results(results)
        self.has_results = True
        self.display.display_results()
        self.display.display_fairness_report(employees)

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Run a draw first.")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.has_results:
            print("No draw results yet. Run a draw first.")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def _save_results(self):
        if not self.has_results:
            print("No draw results yet. Run a draw first.")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results and fairness report saved to: {path}")
