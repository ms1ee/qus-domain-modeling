"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
1. Import employee list
2. Show import summary
3. Preview / query employees
4. Configure rules and run draw
5. View draw results
6. Show fairness report
7. Save results to TXT file
0. Exit
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self, input_func=input):
        self._input = input_func
        self._file_utils = FileUtils()
        self._employee_manager = EmployeeManager(self._file_utils)
        self._configurator = LotteryConfigurator(input_func)
        self._engine = LotteryEngine()
        self._display = ResultDisplay(self._file_utils)
        self._last_results_ready = False

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview_menu,
            "4": self._run_draw,
            "5": self._view_results,
            "6": self._show_fairness,
            "7": self._save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _require_employees(self):
        if not self._employee_manager.has_employees():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ").strip('"').strip("'")
        if not path:
            print("File path cannot be empty.")
            return
        try:
            employees = self._employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated. Previously loaded data (if any) is kept.")
            return
        print(f"Successfully imported {len(employees)} employee record(s).")
        for line in self._employee_manager.summary_lines():
            print(line)

    def _show_summary(self):
        if not self._require_employees():
            return
        for line in self._employee_manager.summary_lines():
            print(line)

    def _preview_menu(self):
        if not self._require_employees():
            return
        print("\n1. Top 10 by length of employment (descending)")
        print("2. Top 10 by length of employment (ascending)")
        print("3. Query employee by ID")
        print("0. Back")
        choice = self._ask("Select an option: ")
        if choice in ("1", "2"):
            descending = choice == "1"
            records = self._employee_manager.preview(descending=descending)
            direction = "descending" if descending else "ascending"
            print(f"\nTop {len(records)} records by length of employment ({direction}):")
            for line in self._employee_manager.format_employee_table(records):
                print(line)
        elif choice == "3":
            employee_id = self._ask("Enter employee ID: ")
            employee = self._employee_manager.query_by_id(employee_id)
            if employee is None:
                print("No employee found with that ID.")
            else:
                for line in self._employee_manager.format_employee_table([employee]):
                    print(line)
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    def _run_draw(self):
        if not self._require_employees():
            return
        employees = self._employee_manager.employees
        prizes = self._configurator.configure(employees)
        if prizes is None:
            return
        results = self._engine.execute_lottery(employees, prizes)
        self._display.set_results(results)
        self._last_results_ready = True
        print("\nDraw completed.")
        self._display.display_results()
        self._display.display_fairness_report(employees)

    def _view_results(self):
        if not self._last_results_ready:
            print("No draw has been performed yet.")
            return
        self._display.display_results()

    def _show_fairness(self):
        if not self._last_results_ready:
            print("No draw has been performed yet.")
            return
        self._display.display_fairness_report(self._employee_manager.employees)

    def _save_results(self):
        if not self._last_results_ready:
            print("No draw results to save. Please run a draw first.")
            return
        path = self._display.save_report(self._employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting program.")


if __name__ == "__main__":
    main()
