"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_list_manager import EmployeeListManager, EmployeeImportError  # noqa: E402
from modules.lottery_configurator import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. View list statistics
3. Preview list (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. View fairness report
8. Save results to TXT file
0. Exit
"""


class LotteryApp:
    """Coordinates the menu-driven workflow."""

    def __init__(self):
        self.manager = EmployeeListManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            try:
                if choice == "1":
                    self.import_list()
                elif choice == "2":
                    self.manager.print_statistics()
                elif choice == "3":
                    self.preview()
                elif choice == "4":
                    self.query()
                elif choice == "5":
                    self.run_lottery()
                elif choice == "6":
                    self.view_results()
                elif choice == "7":
                    self.view_fairness()
                elif choice == "8":
                    self.save_results()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
            except KeyboardInterrupt:
                print("\nOperation interrupted.")
            except EOFError:
                print("\nInput closed. Exiting.")
                return

    def import_list(self):
        path = input("Enter the path of the employee list (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except FileNotFoundError:
            print("错误：文件不存在。")
            return
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        except (OSError, UnicodeDecodeError) as exc:
            print(f"错误：无法读取文件（{exc}）。")
            return
        print(f"导入成功，共导入 {count} 人。")
        self.manager.print_statistics()

    def preview(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        order = input("Sort order - 1: ascending, 2: descending (default 1): ").strip()
        self.manager.print_preview(ascending=(order != "2"))

    def query(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        employee_id = input("Enter employee ID: ").strip()
        self.manager.print_query(employee_id)

    def run_lottery(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        prizes = self.configurator.configure(len(self.manager.employees))
        if not prizes:
            return
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nLottery draw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results to save. Please run the lottery first.")
            return
        try:
            path = self.display.save_report(self.manager.employees)
        except OSError as exc:
            print(f"错误：保存失败（{exc}）。")
            return
        print(f"Results saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
