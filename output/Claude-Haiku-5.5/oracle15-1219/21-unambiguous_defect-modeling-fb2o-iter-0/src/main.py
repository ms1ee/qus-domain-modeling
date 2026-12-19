"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee list summary
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.configurator = RuleConfigurator()

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._run_draw,
            "6": self._show_results,
            "7": self._show_fairness,
            "8": self._save,
        }
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _import_list(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print("导入失败：{}".format(exc))
            return
        print("Import successful: {} employee(s) loaded.".format(len(employees)))
        print(self.manager.build_summary())

    def _show_summary(self):
        if not self.manager.has_employees():
            print("Please import an employee list first.")
            return
        print(self.manager.build_summary())

    def _preview(self):
        if not self.manager.has_employees():
            print("Please import an employee list first.")
            return
        order = input("Sort by tenure: 1) descending  2) ascending [1]: ").strip()
        print(self.manager.build_preview(descending=(order != "2")))

    def _query(self):
        if not self.manager.has_employees():
            print("Please import an employee list first.")
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.query(employee_id)
        if employee is None:
            print("No employee found with ID '{}'.".format(employee_id))
            return
        print("Name: {}".format(employee["name"]))
        print("Employee ID: {}".format(employee["employee_id"]))
        print("Department: {}".format(self.manager.department_code(employee["employee_id"])))
        print("Participation points: {}".format(employee["score"]))
        print("Length of employment (months): {}".format(employee["tenure"]))

    def _run_draw(self):
        if not self.manager.has_employees():
            print("Please import an employee list first.")
            return
        prizes = self.configurator.configure(len(self.manager.employees))
        if prizes is None:
            print("Draw cancelled.")
            return
        print("Starting lottery...")
        try:
            results = self.engine.execute_lottery(self.manager.employees, prizes)
        except ValueError as exc:
            print("Draw failed: {}".format(exc))
            return
        self.display.set_results(results)
        print("Lottery completed.")
        self.display.display_results()

    def _show_results(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.manager.employees)
        print("Results and fairness report saved to: {}".format(path))


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
