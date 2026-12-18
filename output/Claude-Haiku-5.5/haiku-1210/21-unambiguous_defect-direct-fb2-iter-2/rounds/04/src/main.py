"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line)."""

from modules.employee_manager import EmployeeManager, EmployeeListError, format_employee_table
from modules.prize_config import PrizeConfig, PrizeConfigError, WEIGHT_RULE_CHOICES, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


def ask(prompt=""):
    return input(prompt).strip()


def confirm(prompt):
    return ask(f"{prompt} (y/n): ").lower() in ("y", "yes")


class LotterySystem:
    """Interactive command-line controller tying all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.prize_config = PrizeConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.has_results = False

    # ------------------------------------------------------------------ menus
    def run(self):
        while True:
            print("\n========== Cheng Qingdao District 1 Lottery System ==========")
            print("1. Import employee list")
            print("2. Show employee summary statistics")
            print("3. Preview / query employees")
            print("4. Configure prizes")
            print("5. Run lottery")
            print("6. View draw results")
            print("7. Show fairness report")
            print("8. Save draw results and fairness report")
            print("0. Exit")
            choice = ask("Select an option: ")
            if choice == "1":
                self._import_employees()
            elif choice == "2":
                self._show_summary()
            elif choice == "3":
                self._preview_menu()
            elif choice == "4":
                self._configure_prizes()
            elif choice == "5":
                self._run_lottery()
            elif choice == "6":
                self._view_results()
            elif choice == "7":
                self._show_fairness()
            elif choice == "8":
                self._save_report()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------- employee actions
    def _import_employees(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"\'')
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeListError as exc:
            print(f"错误：{exc}")
            return
        print(f"Import successful. {len(employees)} employee(s) loaded.")
        self.has_results = False

    def _show_summary(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import first.")
            return
        for line in self.employee_manager.summary_lines():
            print(line)

    def _preview_menu(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import first.")
            return
        print("1. Top 10 by length of employment (ascending)")
        print("2. Top 10 by length of employment (descending)")
        print("3. Query by employee ID")
        choice = ask("Select: ")
        if choice in ("1", "2"):
            rows = self.employee_manager.preview_by_tenure(descending=(choice == "2"))
            print(format_employee_table(rows))
        elif choice == "3":
            employee_id = ask("Employee ID: ")
            record = self.employee_manager.find_by_id(employee_id)
            if record is None:
                print("Employee not found.")
            else:
                print(format_employee_table([record]))
        else:
            print("Invalid option.")

    # ---------------------------------------------------------- prize config
    def _configure_prizes(self):
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Adjust prize order")
            print("4. Show prize list")
            print("0. Back")
            choice = ask("Select: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_prize(self):
        if len(self.prize_config) >= MAX_PRIZES:
            print(f"已达到最大奖项数量（{MAX_PRIZES}个），无法继续添加。")
            return
        name = ask("Prize name (must be unique): ")
        quantity = ask("Number of items (positive integer): ")
        print("Weight calculation rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        rule_choice = ask("Select rule (1/2/3): ")
        if rule_choice not in WEIGHT_RULE_CHOICES:
            print("Invalid weight rule.")
            return
        allow_duplicate = confirm("Allow repeated wins for this prize?")
        try:
            prize = self.prize_config.add_prize(name, quantity, WEIGHT_RULE_CHOICES[rule_choice], allow_duplicate)
            print(f"Prize added: {prize['name']}")
        except PrizeConfigError as exc:
            print(f"错误：{exc}")

    def _remove_prize(self):
        self._show_prizes()
        if len(self.prize_config) == 0:
            return
        index = ask("Enter prize number to remove: ")
        try:
            removed = self.prize_config.remove_prize(int(index) - 1)
            print(f"Removed prize: {removed['name']}")
        except (ValueError, IndexError):
            print("Invalid prize number.")
        except PrizeConfigError as exc:
            print(f"错误：{exc}")

    def _reorder_prizes(self):
        self._show_prizes()
        if len(self.prize_config) < 2:
            print("At least two prizes are required to change the order.")
            return
        try:
            source = int(ask("Enter the prize number to move: ")) - 1
            target = int(ask("Enter the new position: ")) - 1
            self.prize_config.move_prize(source, target)
            print("Prize order updated.")
            self._show_prizes()
        except (ValueError, IndexError):
            print("Invalid position.")
        except PrizeConfigError as exc:
            print(f"错误：{exc}")

    def _show_prizes(self):
        for line in self.prize_config.summary_lines():
            print(line)

    # ------------------------------------------------------------ lottery
    def _run_lottery(self):
        employees = self.employee_manager.employees
        prizes = self.prize_config.prizes()
        if not employees:
            print("No employee list loaded. Please import first.")
            return
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        print("\n--- Lottery Rule Summary ---")
        for line in self.prize_config.summary_lines():
            print(line)
        if self.prize_config.has_duplicate_risk():
            print("REMINDER: Repeated winners are possible under the current configuration.")
        if not confirm("Confirm and start the draw?"):
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(employees, prizes)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()

    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_report(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
            print(f"Report saved to: {path}")
        except OSError as exc:
            print(f"错误：无法保存文件：{exc}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")


if __name__ == "__main__":
    main()
