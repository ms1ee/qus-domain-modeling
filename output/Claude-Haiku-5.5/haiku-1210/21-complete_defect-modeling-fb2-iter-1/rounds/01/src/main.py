from modules.employee_manager import EmployeeManager
from modules.lottery_config import LotteryConfigurator, WEIGHT_RULE_OPTIONS
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import EmployeeImportError


MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show summary statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery prizes
6. Adjust prize order
7. Run lottery
8. View draw results
9. Show fairness report
10. Save results and fairness report (TXT)
0. Exit
"""

YES_ANSWERS = ("y", "yes")


class LotteryApp:
    MAX_PRIZES = LotteryConfigurator.MAX_PRIZES

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes(self, prompt):
        return self._ask(prompt).lower() in YES_ANSWERS

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_prizes,
            "6": self.adjust_prize_order,
            "7": self.run_lottery,
            "8": self.view_results,
            "9": self.show_fairness_report,
            "10": self.save_results,
        }
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.manager.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def import_list(self):
        path = self._ask("Enter the employee list file path (CSV/TXT): ")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated.")
            return
        self.results = None
        self.display.set_results({})
        print(f"Imported {count} employees from {path}.")
        self.manager.print_summary()

    def show_summary(self):
        if self._require_employees():
            self.manager.print_summary()

    def preview(self):
        if not self._require_employees():
            return
        order = self._ask("Sort order: 1) ascending  2) descending [1]: ")
        self.manager.print_preview(ascending=(order != "2"))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def configure_prizes(self):
        if not self._require_employees():
            return
        self.configurator = LotteryConfigurator()
        self.results = None

        while self.configurator.total_prizes < self.MAX_PRIZES:
            name = self._ask("Prize name (must be unique): ")
            quantity_text = self._ask("Number of items (positive integer): ")
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("Error: number of items must be a positive integer.")
                continue

            print("Weight rule:")
            for index, (_, label) in enumerate(WEIGHT_RULE_OPTIONS, start=1):
                print(f"  {index}. {label}")
            rule_text = self._ask("Select weight rule [1-3]: ")
            if rule_text not in ("1", "2", "3"):
                print("Error: invalid weight rule selection.")
                continue
            weight_rule = WEIGHT_RULE_OPTIONS[int(rule_text) - 1][0]

            allow_duplicate = self._ask_yes("Allow repeated wins for this prize? (y/n): ")

            try:
                self.configurator.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            print("Prize added.")

            if self.configurator.total_prizes >= self.MAX_PRIZES:
                print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes("Add another prize? (y/n): "):
                break

        if self.configurator.total_prizes == 0:
            print("No prizes configured.")
            return

        print(self.configurator.build_summary())
        if self._ask_yes("Confirm the rules and start the draw? (y/n): "):
            self.configurator.confirmed = True
            self._execute_draw()
        else:
            print("Configuration not confirmed. The draw was not started.")

    def adjust_prize_order(self):
        if self.configurator.total_prizes < 2:
            print("At least two prizes are needed to adjust the order.")
            return
        print(self.configurator.build_summary())
        try:
            source = int(self._ask("Move prize at position: "))
            target = int(self._ask("To position: "))
            self.configurator.move_prize(source, target)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize order updated.")
        print(self.configurator.build_summary())

    def run_lottery(self):
        if not self._require_employees():
            return
        if self.configurator.total_prizes == 0:
            print("Please configure prizes first (option 5).")
            return
        print(self.configurator.build_summary())
        if self._ask_yes("Confirm and run the draw now? (y/n): "):
            self.configurator.confirmed = True
            self._execute_draw()
        else:
            print("Draw cancelled.")

    def _execute_draw(self):
        prizes = [dict(prize) for prize in self.configurator.prizes]
        self.results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(self.results)
        print(f"Draw completed ({self.engine.algorithm}). "
              f"Started: {self.engine.started_at:%Y-%m-%d %H:%M:%S}, "
              f"completed: {self.engine.completed_at:%Y-%m-%d %H:%M:%S}.")

    def view_results(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 7).")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 7).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._require_employees():
            return
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 7).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
