"""Entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import (
    EmployeeImportError,
    EmployeeListManager,
    compute_statistics,
    department_of,
    find_by_id,
    top_by_tenure,
)
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
==================== MAIN MENU ====================
1. Import employee list (CSV/TXT)
2. Show employee list statistics
3. Preview top 10 by length of employment
4. Query employee by employee ID
5. Configure lottery rules and run draw
6. View draw results
7. View fairness report
8. Save results and fairness report to TXT
0. Exit
==================================================="""


class LotteryApp:
    """Interactive command-line controller."""

    def __init__(self):
        self.manager = EmployeeListManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.configurator = LotteryConfigurator()
        self.has_draw = False

    def run(self):
        print("Cheng Qingdao District 1 Lottery System")
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            try:
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _require_draw(self):
        if not self.has_draw:
            print("No draw results available. Please run the lottery first.")
            return False
        return True

    def import_list(self):
        path = input("Enter the path of the employee list file: ").strip().strip('"')
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {len(employees)} employees from {path}.")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        stats = compute_statistics(self.manager.employees)
        print("\n=== Employee List Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['points_max']}")
        print(f"  Minimum: {stats['points_min']}")
        print(f"  Average: {stats['points_average']:.2f}")

    def preview(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: 1) ascending  2) descending [2]: ").strip()
        descending = order != "1"
        rows = top_by_tenure(self.manager.employees, descending=descending, limit=10)
        label = "descending" if descending else "ascending"
        print(f"\n=== Top 10 by length of employment ({label}) ===")
        self._print_employee_table(rows)

    def query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = find_by_id(self.manager.employees, employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("\n=== Employee Record ===")
        self._print_employee_table([employee])

    def _print_employee_table(self, rows):
        if not rows:
            print("(no records)")
            return
        print(f"{'Name':<20}{'Employee ID':<15}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}")
        for e in rows:
            print(
                f"{e['name']:<20}{e['employee_id']:<15}{department_of(e['employee_id']):<6}"
                f"{e['score']:<10}{e['tenure']:<10}"
            )

    def run_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("Lottery was not started.")
            return
        print("\nStarting the draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        if not self._require_draw():
            return
        self.display.display_results()

    def view_fairness(self):
        if not self._require_draw():
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._require_draw():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
