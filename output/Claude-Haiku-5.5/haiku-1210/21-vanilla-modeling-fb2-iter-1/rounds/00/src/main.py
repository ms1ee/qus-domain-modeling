"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeListManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


MENU_TEXT = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. Show employee summary statistics
 3. Preview records (top 10 by tenure)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. Save results to TXT file
 0. Exit
"""


class LotteryApp:
    """Coordinates the menu-driven workflow."""

    def __init__(self):
        self.employee_manager = EmployeeListManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._save_results,
        }
        try:
            while True:
                print(MENU_TEXT)
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    def _import_list(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip()
        path = path.strip('"').strip("'")
        if self.employee_manager.import_file(path):
            self.employee_manager.print_summary()

    def _show_summary(self):
        self.employee_manager.print_summary()

    def _preview(self):
        order = input("Sort by length of employment: 1) descending  2) ascending [1]: ").strip()
        ascending = order == "2"
        self.employee_manager.preview(ascending=ascending)

    def _query(self):
        employee_id = input("Enter employee ID: ").strip()
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print("=== Employee Record ===")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {emp['employee_id'][:2]}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment: {emp['tenure']} months")

    def _run_lottery(self):
        if not self.employee_manager.has_data():
            print("Please import an employee list before running the lottery.")
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not prizes:
            return
        employees = self.employee_manager.employees
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.display.display_results()
        self.display.display_fairness_report(employees)
        self.has_draw = True

    def _view_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        employees = self.employee_manager.employees
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def _save_results(self):
        if not self.has_draw:
            print("No draw results to save. Run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
