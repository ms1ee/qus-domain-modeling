"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportValidationError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402

MENU = """
==================== MAIN MENU ====================
 1. Import employee list
 2. View employee statistics
 3. Preview / query employees
 4. Configure lottery rules
 5. Run lottery
 6. View draw results
 7. View fairness report
 8. Save results and fairness report (TXT)
 0. Exit
==================================================="""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def import_employees(manager: EmployeeManager) -> None:
    path = ask("Enter the path of the employee file (CSV/TXT): ")
    try:
        count = manager.load_from_file(path)
    except ImportValidationError as exc:
        print(f"Import failed: {exc}")
        return
    print(f"Imported {count} employees successfully.")
    print(manager.format_statistics())


def preview_employees(manager: EmployeeManager) -> None:
    if not manager.employees:
        print("Please import the employee list first.")
        return
    print("  1. Preview top 10 by length of employment")
    print("  2. Query employee by ID")
    choice = ask("Select: ")
    if choice == "1":
        order = ask("Sort order - asc / desc [desc]: ").lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        records = manager.preview(order=order, limit=10)
        print(manager.format_preview(records))
    elif choice == "2":
        employee_id = ask("Employee ID: ")
        record = manager.query_by_id(employee_id)
        if record is None:
            print("No employee found with that ID.")
        else:
            print(manager.format_preview([record]))
    else:
        print("Invalid selection.")


def configure_rules(manager: EmployeeManager, configurator: RuleConfigurator) -> None:
    if not manager.employees:
        print("Please import the employee list first.")
        return
    configurator.interactive_configure(len(manager.employees))
    print("Rules saved. Run the lottery from the main menu when ready.")


def run_lottery(
    manager: EmployeeManager,
    configurator: RuleConfigurator,
    engine: LotteryEngine,
    display: ResultDisplay,
) -> bool:
    if not manager.employees:
        print("Please import the employee list first.")
        return False
    prizes = configurator.get_prizes()
    if not prizes:
        print("Please configure lottery rules first.")
        return False

    print(configurator.rule_summary())
    if not configurator.confirm():
        print("Draw cancelled.")
        return False

    results = engine.execute_lottery(list(manager.employees), prizes)
    display.set_results(results)
    print()
    display.display_results()
    display.display_fairness_report(manager.employees)
    return True


def main() -> None:
    manager = EmployeeManager()
    configurator = RuleConfigurator()
    engine = LotteryEngine()
    display = ResultDisplay()
    has_results = False

    while True:
        print(MENU)
        choice = ask("Select an option: ")
        try:
            if choice == "1":
                import_employees(manager)
            elif choice == "2":
                if manager.employees:
                    print(manager.format_statistics())
                else:
                    print("Please import the employee list first.")
            elif choice == "3":
                preview_employees(manager)
            elif choice == "4":
                configure_rules(manager, configurator)
            elif choice == "5":
                has_results = run_lottery(manager, configurator, engine, display) or has_results
            elif choice == "6":
                if has_results:
                    display.display_results()
                else:
                    print("No draw results yet. Run the lottery first.")
            elif choice == "7":
                if manager.employees:
                    display.display_fairness_report(manager.employees)
                else:
                    print("Please import the employee list first.")
            elif choice == "8":
                if has_results:
                    path = display.save_report(manager.employees)
                    print(f"Report saved to: {path}")
                else:
                    print("No draw results yet. Run the lottery first.")
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break
        except (ValueError, OSError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    main()
