import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


class LotteryApp:
    """Command-line controller for the Cheng Qingdao District 1 Lottery System."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ----- helpers -------------------------------------------------------
    def _require_employees(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    # ----- menu actions --------------------------------------------------
    def import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path entered.")
            return
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入终止：{exc}")
            return
        print(f"Import successful: {count} employee(s) loaded.")
        self.employee_manager.print_summary()

    def show_overview(self):
        if not self._require_employees():
            return
        self.employee_manager.print_summary()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: [a] ascending / [d] descending (default d): ")
        ascending = order.strip().lower() == "a"
        self.employee_manager.preview(ascending=ascending)
        emp_id = input("Enter an employee ID to query (leave blank to skip): ").strip()
        if emp_id:
            record = self.employee_manager.query(emp_id)
            if record is None:
                print(f"Employee ID '{emp_id}' not found.")
            else:
                self.employee_manager.print_record(record)

    def run_draw(self):
        if not self._require_employees():
            return
        prizes = self.rule_configurator.configure_interactively(
            employee_count=len(self.employee_manager.employees)
        )
        if prizes is None:
            print("Draw cancelled.")
            return
        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.display.set_prize_rules(prizes)
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    def view_results(self):
        self.display.display_results()

    def fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # ----- main loop -----------------------------------------------------
    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_overview,
            "3": self.preview_employees,
            "4": self.run_draw,
            "5": self.view_results,
            "6": self.fairness_report,
            "7": self.save_results,
        }
        print("=" * 60)
        print(" Cheng Qingdao District 1 Lottery System")
        print("=" * 60)
        while True:
            print("\n--- Main Menu ---")
            print("1) Import employee list")
            print("2) Employee statistics overview")
            print("3) Preview / query employees")
            print("4) Configure rules and run draw")
            print("5) View draw results")
            print("6) Fairness report")
            print("7) Save results and report to TXT")
            print("0) Exit")
            try:
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option. Please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
