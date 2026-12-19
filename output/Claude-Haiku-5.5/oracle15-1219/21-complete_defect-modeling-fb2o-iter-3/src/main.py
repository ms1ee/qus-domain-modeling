"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeImportError, EmployeeListManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import LotteryRuleConfigurator
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show summary statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and run draw
6. View draw results
7. View fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Interactive controller tying all modules together."""

    def __init__(self, input_func=input):
        self._input = input_func
        self.employee_manager = EmployeeListManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save,
        }
        while True:
            print(MENU)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _import_list(self):
        path = self._ask("Enter the employee file path (CSV/TXT): ").strip('"')
        try:
            self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {len(self.employee_manager.employees)} employee(s) from {path}.")
        self.employee_manager.print_summary()

    def _show_summary(self):
        if not self.employee_manager.employees:
            print("No employee list loaded.")
            return
        self.employee_manager.print_summary()

    def _preview(self):
        if not self.employee_manager.employees:
            print("No employee list loaded.")
            return
        order = self._ask("Sort by length of employment - asc or desc [desc]: ").lower()
        if order not in ("asc", "desc"):
            order = "desc"
        rows = self.employee_manager.preview(order=order,
                                             limit=EmployeeListManager.PREVIEW_SIZE)
        self._print_employee_rows(rows)

    def _query(self):
        if not self.employee_manager.employees:
            print("No employee list loaded.")
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"Employee ID not found: {employee_id}")
            return
        self._print_employee_rows([employee])

    def _configure_and_draw(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        configurator = LotteryRuleConfigurator(input_func=self._input)
        configurator.configure_interactively()
        if not configurator.confirm_interactively():
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(self.employee_manager.employees,
                                              configurator.prizes)
        self.results = results
        self.display.set_results(results)
        self.display.display_results()

    def _view_results(self):
        if self.results is None:
            print("No draw has been run yet.")
            return
        self.display.display_results()

    def _view_fairness(self):
        if self.results is None:
            print("No draw has been run yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save(self):
        if self.results is None:
            print("No draw has been run yet.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")

    @staticmethod
    def _print_employee_rows(rows):
        if not rows:
            print("No records to display.")
            return
        print("Name | Employee ID | Points | Tenure (months)")
        for employee in rows:
            print(f"{employee['name']} | {employee['employee_id']} | "
                  f"{employee['score']} | {employee['tenure']}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
