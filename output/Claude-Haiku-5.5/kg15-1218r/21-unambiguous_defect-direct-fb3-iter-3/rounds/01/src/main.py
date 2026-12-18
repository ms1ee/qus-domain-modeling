"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, ImportFailedError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.console import ask, ask_yes_no

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Employee list summary statistics
3. Preview top 10 by length of employment
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. View fairness report
8. Save draw results and fairness report to TXT
0. Exit
"""


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def import_list(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except ImportFailedError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止，员工名单未被更新。")
            return
        print(f"Imported {count} employee record(s) successfully.")
        self.employee_manager.print_summary()

    def show_summary(self):
        self.employee_manager.print_summary()

    def preview(self):
        choice = ask("Sort by length of employment: 1) descending  2) ascending [1]: ")
        descending = choice != "2"
        self.employee_manager.preview(descending=descending)

    def query(self):
        emp_id = ask("Enter employee ID: ")
        emp = self.employee_manager.query_by_id(emp_id)
        if emp is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        print(f"Name: {emp['name']}\nEmployee ID: {emp['employee_id']}\n"
              f"Department: {emp['employee_id'][:2]}\n"
              f"Participation points: {emp['score']}\n"
              f"Length of employment (months): {emp['tenure']}")

    def run_draw(self):
        if not self.employee_manager.employees:
            print("Please import the employee list first (option 1).")
            return
        prizes = self.rule_configurator.configure()
        if not prizes:
            print("No prizes configured.")
            return
        prizes = self.rule_configurator.adjust_order(prizes)
        print(self.rule_configurator.summary(prizes))
        if self.rule_configurator.has_repeat_risk(prizes):
            print("WARNING: Repeated winners are possible under this configuration "
                  "(some prizes allow winners to be drawn again).")
        if not ask_yes_no("Confirm and start the draw? [y/N]: "):
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.has_draw = True
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
