"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import EmployeeFormatError  # noqa: E402


MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview / query employees
4. Configure prizes and run lottery
5. View draw results
6. Show fairness report
7. Save results and report to TXT
0. Exit
==============================================================
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_and_query,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.show_fairness,
            "7": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def import_employees(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.load_from_file(path)
            print(f"导入成功，共导入 {count} 条员工记录。")
            self.has_results = False
            self.display.set_results({})
        except EmployeeFormatError as error:
            print(f"导入失败：{error}")
        except OSError as error:
            print(f"导入失败：无法读取文件（{error}）。")

    def _require_data(self):
        if not self.manager.has_data():
            print("请先导入员工名单（选项 1）。")
            return False
        return True

    def show_statistics(self):
        if not self._require_data():
            return
        stats = self.manager.statistics()
        print("\n========== Employee Statistics ==========")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept]
            print(f"  Dept {dept}: {count} ({ratio:.2%})")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print("=========================================")

    def preview_and_query(self):
        if not self._require_data():
            return
        order = input("Sort by tenure: 1) ascending  2) descending [1]: ").strip()
        descending = order == "2"
        records = self.manager.preview(descending=descending)
        label = "descending" if descending else "ascending"
        print(f"\nTop {len(records)} records by length of employment ({label}):")
        print(f"{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':<10}{'Tenure(m)':<10}")
        for emp in records:
            print(f"{emp['name']:<14}{emp['employee_id']:<14}{emp['department']:<8}"
                  f"{emp['score']:<10}{emp['tenure']:<10}")

        employee_id = input("\nEnter an employee ID to query (press Enter to skip): ").strip()
        if employee_id:
            emp = self.manager.find_by_id(employee_id)
            if emp is None:
                print("No employee found with this ID.")
            else:
                print(f"Name: {emp['name']}\nEmployee ID: {emp['employee_id']}\n"
                      f"Department: {emp['department']}\nPoints: {emp['score']}\n"
                      f"Tenure (months): {emp['tenure']}")

    def configure_and_draw(self):
        if not self._require_data():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure_interactive(input_func=input, output_func=print)
        if not prizes:
            print("No prizes configured.")
            return
        configurator.prizes = prizes
        print(configurator.summary())

        confirm = input("Confirm and start the draw? (y/n): ").strip().lower()
        if confirm != "y":
            print("Draw cancelled.")
            return

        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 4).")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 4).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 4).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
