"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys
import os

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, format_employee
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run draw
6. View draw results
7. View fairness report
8. Save results to TXT file
0. Exit
"""


def import_employees(manager):
    path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"')
    if not path:
        print("No file path entered.")
        return
    try:
        count = manager.import_file(path)
    except (ValueError, OSError) as exc:
        print(f"导入失败：{exc}")
        return
    print(f"Imported {count} employee record(s) successfully.")
    for line in manager.summary_lines():
        print(line)


def show_statistics(manager):
    if not manager.employees:
        print("请先导入员工名单。")
        return
    for line in manager.summary_lines():
        print(line)


def preview_employees(manager):
    if not manager.employees:
        print("请先导入员工名单。")
        return
    choice = input("Sort by tenure: 1) ascending  2) descending [2]: ").strip()
    order = "asc" if choice == "1" else "desc"
    rows = manager.preview(order)
    print(f"Top {len(rows)} employees sorted by tenure ({'ascending' if order == 'asc' else 'descending'}):")
    for idx, employee in enumerate(rows, start=1):
        print(f"{idx:>3}. {format_employee(employee)}")


def query_employee(manager):
    if not manager.employees:
        print("请先导入员工名单。")
        return
    employee_id = input("Enter employee ID: ").strip()
    employee = manager.query(employee_id)
    if employee is None:
        print(f"Employee ID '{employee_id}' not found.")
    else:
        print(format_employee(employee))


def run_draw(manager, engine, display, configurator, state):
    employees = manager.employees
    if not employees:
        print("请先导入员工名单。")
        return
    prizes = configurator.configure(len(employees))
    if prizes is None:
        return
    results = engine.execute_lottery(employees, prizes)
    display.set_results(results)
    state["drawn"] = True
    print("\nDraw completed.")
    display.display_results(use_color=True)
    display.display_fairness_report(employees)


def view_results(display, state):
    if not state.get("drawn"):
        print("No draw results yet. Run a draw first.")
        return
    display.display_results(use_color=True)


def view_fairness(manager, display, state):
    if not state.get("drawn"):
        print("No draw results yet. Run a draw first.")
        return
    display.display_fairness_report(manager.employees)


def save_results(manager, display, state):
    if not state.get("drawn"):
        print("No draw results yet. Run a draw first.")
        return
    path = display.save_report(manager.employees)
    print(f"Results saved to: {path}")


def main():
    manager = EmployeeManager(FileUtils())
    engine = LotteryEngine()
    display = ResultDisplay(FileUtils())
    configurator = RuleConfigurator()
    state = {"drawn": False}

    while True:
        print(MENU_TEXT)
        choice = input("Select an option: ").strip()
        if choice == "1":
            import_employees(manager)
        elif choice == "2":
            show_statistics(manager)
        elif choice == "3":
            preview_employees(manager)
        elif choice == "4":
            query_employee(manager)
        elif choice == "5":
            run_draw(manager, engine, display, configurator, state)
        elif choice == "6":
            view_results(display, state)
        elif choice == "7":
            view_fairness(manager, display, state)
        elif choice == "8":
            save_results(manager, display, state)
        elif choice == "0":
            print("Goodbye.")
            break
        else:
            print("Invalid option, please try again.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
