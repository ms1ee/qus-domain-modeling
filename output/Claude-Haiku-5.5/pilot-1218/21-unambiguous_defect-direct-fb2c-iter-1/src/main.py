"""Entry point: Cheng Qingdao District 1 Lottery System (command-line)."""

import os
import sys

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils


class LotteryApp:
    """Command-line application controller."""

    MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. View employee statistics
 3. Preview / query employees
 4. Configure prizes and run draw
 5. View draw results
 6. View fairness report
 7. Save results and report (TXT)
 0. Exit
"""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    def run(self) -> None:
        while True:
            print(self.MENU)
            choice = input("Select an option: ").strip()
            try:
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.employee_manager.print_statistics()
                elif choice == "3":
                    self.preview_menu()
                elif choice == "4":
                    self.run_draw()
                elif choice == "5":
                    self.display.display_results()
                elif choice == "6":
                    self.display.display_fairness_report(self.employee_manager.employees)
                elif choice == "7":
                    self.save_outputs()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option. Please try again.")
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                return

    def import_employees(self) -> None:
        path = input("Enter the employee file path (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path provided.")
            return
        try:
            employees = self.employee_manager.import_file(path)
        except ImportFormatError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止。")
            return
        except FileNotFoundError:
            print(f"导入失败：找不到文件 {path}")
            return
        except (OSError, UnicodeDecodeError) as exc:
            print(f"导入失败：无法读取文件（{exc}）")
            return
        print(f"成功导入 {len(employees)} 名员工。")
        self.employee_manager.print_statistics()

    def preview_menu(self) -> None:
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        print("a. Top 10 by length of employment (ascending)")
        print("b. Top 10 by length of employment (descending)")
        print("c. Query employee by ID")
        choice = input("Select: ").strip().lower()
        if choice == "a":
            self.employee_manager.print_preview("asc")
        elif choice == "b":
            self.employee_manager.print_preview("desc")
        elif choice == "c":
            employee_id = input("Employee ID: ").strip()
            self.employee_manager.print_query(employee_id)
        else:
            print("Invalid selection.")

    def run_draw(self) -> None:
        employees = self.employee_manager.employees
        if not employees:
            print("Please import an employee list first.")
            return

        prizes = self.rule_configurator.configure()
        if not prizes:
            print("No prizes configured.")
            return
        prizes = self.rule_configurator.adjust_order(prizes)
        if not self.rule_configurator.confirm(prizes):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results, prizes)
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def save_outputs(self) -> None:
        if not self.display.has_results():
            print("No draw results to save. Please run a draw first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main() -> None:
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences in Windows terminals
    app = LotteryApp()
    app.run()


if __name__ == "__main__":
    sys.exit(main())
