"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Show employee statistics
 3. Preview records (top 10 by tenure)
 4. Query employee by ID
 5. Configure prizes and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results to TXT
 0. Exit
"""


class LotteryApp:
    """Interactive controller tying the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self.display.display_results,
            "7": self._show_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----------------------------------------------------------- employee ops
    def _import_list(self):
        path = input("Enter path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        print(self.manager.format_statistics())

    def _show_statistics(self):
        if not self._require_employees():
            return
        print(self.manager.format_statistics())

    def _preview(self):
        if not self._require_employees():
            return
        raw = input("Sort by tenure: 1) ascending  2) descending: ").strip()
        if raw not in ("1", "2"):
            print("Invalid choice.")
            return
        print(self.manager.format_preview(descending=(raw == "2")))

    def _query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(
            f"Name: {employee['name']} | ID: {employee['employee_id']} | "
            f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
        )

    # ----------------------------------------------------------- lottery ops
    def _run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            return
        while True:
            self.configurator.print_summary(prizes)
            action = input(
                "Enter new prize order (e.g. 2,1,3), press Enter to keep, or 'c' to cancel: "
            ).strip()
            if action == "":
                break
            if action.lower() == "c":
                print("Draw cancelled.")
                return
            try:
                prizes = self.configurator.reorder(prizes, action)
            except ValueError as exc:
                print(exc)

        confirm = input("Confirm rules and start the draw? (y/n): ").strip().lower()
        if confirm not in ("y", "yes"):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("Draw completed. Use options 6 and 7 to view results.")

    def _show_fairness(self):
        if not self._require_results():
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_results(self):
        if not self._require_results():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")

    # ---------------------------------------------------------------- guards
    def _require_employees(self):
        if not self.manager.has_employees():
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first (option 5).")
            return False
        return True


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
