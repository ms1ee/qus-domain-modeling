"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeManager, EmployeeImportError
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list (CSV/text)
2. Employee list statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Save draw results and fairness report (TXT)
0. Exit
"""


class LotterySystemApp:
    """Command-line application wiring all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._save_results,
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

    def _require_list(self):
        if not self.manager.is_loaded():
            print("No employee list loaded. Please import one first (option 1).")
            return False
        return True

    def _import_list(self):
        path = input("Enter the employee file path: ").strip()
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Import successful: {count} employee record(s) loaded.")
        self.manager.display_statistics()

    def _show_statistics(self):
        if self._require_list():
            self.manager.display_statistics()

    def _preview(self):
        if not self._require_list():
            return
        choice = input("Sort by length of employment: 1) ascending  2) descending [2]: ").strip()
        order = "asc" if choice == "1" else "desc"
        self.manager.display_preview(order)

    def _query(self):
        if not self._require_list():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.query(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print(
            f"Name: {employee['name']} | ID: {employee['employee_id']} | "
            f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
        )

    def _run_lottery(self):
        if not self._require_list():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def _view_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def _save_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotterySystemApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the system.")


if __name__ == "__main__":
    main()
