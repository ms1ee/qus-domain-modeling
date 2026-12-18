"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.console import enable_ansi


MAIN_MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Employee list summary
3. Preview / query employees
4. Configure lottery rules (prizes)
5. Run lottery
6. View draw results
7. Fairness report
8. Save results to TXT
0. Exit
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive console application wiring all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.draw_employees = []
        self.has_results = False

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview_employees,
            "4": self._configure_prizes,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._fairness_report,
            "8": self._save_results,
        }
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- helpers -------------------------------------------------------

    def _require_employees(self) -> bool:
        if not self.employee_manager.has_employees():
            print("Please import an employee list first (option 1).")
            return False
        return True

    @staticmethod
    def _ask_positive_int(prompt: str) -> int:
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value > 0:
                return value
            print("Please enter a positive integer.")

    @staticmethod
    def _ask_yes_no(prompt: str) -> bool:
        while True:
            raw = input(prompt).strip().lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            print("Please enter y or n.")

    # ----- 2.1 employee list --------------------------------------------

    def _import_employees(self):
        path = input("Enter path of employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败，已终止导入：{exc}")
            return
        except (OSError, ValueError) as exc:
            print(f"导入失败，已终止导入：无法读取文件（{exc}）")
            return
        print(f"Imported {count} employee record(s) successfully.")
        print(self.employee_manager.format_summary())

    def _show_summary(self):
        if not self._require_employees():
            return
        print(self.employee_manager.format_summary())

    def _preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure: 1) ascending  2) descending [default 2]: ").strip()
        ascending = order == "1"
        label = "ascending" if ascending else "descending"
        records = self.employee_manager.preview(ascending=ascending, limit=10)
        print(f"Top {len(records)} records by length of employment ({label}):")
        print(EmployeeManager.format_records(records))
        query = input("Enter employee ID to query (leave blank to skip): ").strip()
        if query:
            record = self.employee_manager.query_by_id(query)
            if record is None:
                print(f"Employee ID '{query}' not found.")
            else:
                print(EmployeeManager.format_records([record]))

    # ----- 2.2 rule configuration ---------------------------------------

    def _configure_prizes(self):
        while True:
            prizes = self.rule_config.prizes
            print(f"\n--- Prize configuration (max {MAX_PRIZES}) ---")
            if not prizes:
                print("(no prizes configured)")
            for index, prize in enumerate(prizes, start=1):
                print(
                    f"{index}. {prize['name']} | quantity={prize['quantity']} | "
                    f"weight={WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                    f"repeat allowed={'yes' if prize['allow_duplicate'] else 'no'}"
                )
            print("1. Add prize   2. Remove prize   3. Change prize order   0. Done")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_prize(self):
        if len(self.rule_config.prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return
        name = input("Prize name (must be unique): ").strip()
        quantity = self._ask_positive_int("Number of items: ")
        print("Weight rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (inversely proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        weight_rule = None
        while weight_rule is None:
            choice = input("Select weight rule (1-3): ").strip()
            weight_rule = WEIGHT_CHOICES.get(choice)
            if weight_rule is None:
                print("Please enter 1, 2 or 3.")
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except RuleConfigError as exc:
            print(f"Error: {exc}")
            return
        print("Prize added.")

    def _remove_prize(self):
        count = len(self.rule_config.prizes)
        if count == 0:
            print("No prizes to remove.")
            return
        index = self._ask_positive_int("Prize number to remove: ")
        try:
            self.rule_config.remove_prize(index - 1)
            print("Prize removed.")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def _reorder_prizes(self):
        count = len(self.rule_config.prizes)
        if count < 2:
            print("At least two prizes are needed to change the order.")
            return
        raw = input(f"Enter new order as comma-separated numbers 1-{count} (e.g. 2,1,3): ")
        try:
            order = [int(part.strip()) - 1 for part in raw.split(",")]
            self.rule_config.reorder(order)
            print("Prize order updated.")
        except (ValueError, RuleConfigError):
            print("Invalid order. Each prize number must appear exactly once.")

    # ----- 2.3 lottery execution ----------------------------------------

    def _run_lottery(self):
        if not self._require_employees():
            return
        if not self.rule_config.prizes:
            print("Please configure at least one prize first (option 4).")
            return
        print(self.rule_config.format_summary())
        if self.rule_config.has_duplicate_risk():
            print("WARNING: Repeated winners are possible under the current configuration.")
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        self.draw_employees = self.employee_manager.employees
        results = self.engine.execute_lottery(self.draw_employees, self.rule_config.prizes)
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.")
        if self.engine.warnings:
            print(f"{len(self.engine.warnings)} prize(s) could not be drawn; see messages above.")

    # ----- 2.4 presentation and verification -----------------------------

    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.show_results()

    def _fairness_report(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.draw_employees)

    def _save_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.draw_employees)
        print(f"Results and fairness report saved to: {path}")

    def run_app(self):
        self.run()


def main():
    enable_ansi()
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
