"""Entry point of the Cheng Qingdao District 1 Lottery System (command line)."""

import sys

from modules.employee_manager import EmployeeManager, LotteryImportError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_configurator import RuleConfigurator


class LotteryApp:
    """Command-line application coordinating all modules."""

    MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Employee list statistics
 3. Preview / query employees
 4. Configure rules and run lottery
 5. View draw results
 6. Show fairness report
 7. Save results to TXT file
 0. Exit
==============================================================="""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.prizes = None
        self.has_draw = False

    def run(self):
        while True:
            print(self.MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.import_list()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview_menu()
            elif choice == "4":
                self.run_lottery()
            elif choice == "5":
                self.display.display_results()
            elif choice == "6":
                self.show_fairness()
            elif choice == "7":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    def import_list(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except LotteryImportError as exc:
            print(exc)
            return
        print(f"Import successful: {count} employees loaded.")
        print(self.manager.format_summary())

    def _require_list(self):
        if not self.manager.is_loaded():
            print("Please import an employee list first (option 1).")
            return False
        return True

    def show_statistics(self):
        if not self._require_list():
            return
        print(self.manager.format_summary())

    def preview_menu(self):
        if not self._require_list():
            return
        order = input("Sort by tenure: 1 = ascending, 2 = descending [1/2]: ").strip()
        descending = order == "2"
        records = self.manager.preview(descending=descending)
        print(f"=== Top {len(records)} records sorted by tenure "
              f"({'descending' if descending else 'ascending'}) ===")
        for index, emp in enumerate(records, start=1):
            print(f"{index:>3}. {emp['name']} | ID: {emp['employee_id']} | "
                  f"Points: {emp['score']} | Tenure: {emp['tenure']} months")
        query = input("Enter an employee ID to query (empty to skip): ").strip()
        if query:
            emp = self.manager.find_by_id(query)
            if emp is None:
                print(f"No employee found with ID: {query}")
            else:
                print(f"Found: {emp['name']} | ID: {emp['employee_id']} | "
                      f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                      f"Tenure: {emp['tenure']} months")

    def run_lottery(self):
        if not self._require_list():
            return
        prizes = self.configurator.configure()
        if not prizes:
            return
        self.prizes = prizes
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("Lottery draw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def show_fairness(self):
        if not self._require_list():
            return
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_draw:
            print("No draw results to save. Run the lottery first (option 4).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
