import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.formatting import format_table, enable_ansi_colors  # noqa: E402


MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. Employee statistics
 3. Preview records (top 10 by tenure)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. View fairness report
 8. Save results to TXT
 0. Exit
"""


def require_employees(manager):
    if not manager.employees:
        print("No employee data loaded. Please import an employee list first.")
        return False
    return True


def handle_import(manager):
    path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
    if not path:
        print("No file path entered.")
        return
    try:
        count = manager.import_file(path)
    except EmployeeImportError as exc:
        print(f"[Error] {exc}")
        return
    print(f"Import successful: {count} employee record(s) loaded.")
    manager.print_summary()


def handle_preview(manager):
    if not require_employees(manager):
        return
    order = input("Sort by length of employment: [A]scending / [D]escending (default A): ").strip().lower()
    manager.print_preview(descending=order.startswith("d"))


def handle_query(manager):
    if not require_employees(manager):
        return
    emp_id = input("Enter employee ID: ").strip()
    employee = manager.find_by_id(emp_id)
    if employee is None:
        print(f"Employee ID '{emp_id}' not found.")
        return
    print(format_table(
        ["Name", "Employee ID", "Department", "Points", "Tenure (months)"],
        [[employee["name"], employee["employee_id"], manager.department_of(employee["employee_id"]),
          employee["score"], employee["tenure"]]],
    ))


def handle_draw(manager, display):
    if not require_employees(manager):
        return False
    prizes = RuleConfigurator().configure()
    if prizes is None:
        print("Draw cancelled.")
        return False
    engine = LotteryEngine()
    results = engine.execute_lottery(manager.employees, prizes)
    display.set_results(results)
    print("\nDraw completed.\n")
    display.display_results()
    display.display_fairness_report(manager.employees)
    return True


def handle_save(display, manager, has_results):
    if not has_results:
        print("No draw results available to save.")
        return
    if not require_employees(manager):
        return
    path = display.save_report(manager.employees)
    print(f"Results and fairness report saved to: {path}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except (ValueError, OSError):
            pass
    enable_ansi_colors()

    manager = EmployeeManager()
    display = ResultDisplay()
    has_results = False

    try:
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            elif choice == "1":
                handle_import(manager)
            elif choice == "2":
                if require_employees(manager):
                    manager.print_summary()
            elif choice == "3":
                handle_preview(manager)
            elif choice == "4":
                handle_query(manager)
            elif choice == "5":
                if handle_draw(manager, display):
                    has_results = True
            elif choice == "6":
                if not has_results:
                    print("No draw results available yet.")
                else:
                    display.display_results()
            elif choice == "7":
                if not has_results:
                    print("No draw results available yet.")
                else:
                    display.display_fairness_report(manager.employees)
            elif choice == "8":
                handle_save(display, manager, has_results)
            else:
                print("Invalid option. Please try again.")
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
