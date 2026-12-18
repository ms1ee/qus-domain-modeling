"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_config import LotteryConfig, WEIGHT_RULE_CHOICES, WEIGHT_RULE_EXPLANATION
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee summary statistics
3. Preview employees (by length of employment)
4. Query employee by ID
5. Configure lottery prizes
6. Run lottery
7. View draw results
8. Show fairness report
9. Save results and fairness report to TXT
0. Exit
"""


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def ask_yes_no(prompt):
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")


def import_list(mgr):
    path = ask("Path to employee list (CSV/TXT): ")
    try:
        mgr.import_file(path)
    except EmployeeImportError as exc:
        print(f"错误：{exc}")
        return
    print(f"Imported {len(mgr.employees)} employee record(s).")
    print(mgr.format_summary())


def preview(mgr):
    if not mgr.employees:
        print("No employee list loaded. Please import first.")
        return
    order = ask("Sort order - 'asc' or 'desc' [asc]: ").lower() or "asc"
    if order not in ("asc", "desc"):
        print("Invalid order, using asc.")
        order = "asc"
    print(mgr.format_preview(order, 10))


def query(mgr):
    if not mgr.employees:
        print("No employee list loaded. Please import first.")
        return
    emp_id = ask("Employee ID: ")
    emp = mgr.find_by_id(emp_id)
    if emp is None:
        print(f"No employee found with ID '{emp_id}'.")
    else:
        print(mgr.format_employee_line(1, emp))


def add_prize_interactive(config):
    name = ask("Prize name: ")
    qty_text = ask("Number of items (positive integer): ")
    try:
        quantity = int(qty_text)
    except ValueError:
        print("Number of items must be a positive integer.")
        return
    print("Weight rules:")
    print("  1. Uniform weighting")
    print("  2. Points-based weighting")
    print("  3. Tenure-based weighting")
    choice = ask("Choose weight rule (1/2/3): ")
    rule_map = {"1": "equal", "2": "score", "3": "tenure"}
    if choice not in rule_map:
        print("Invalid weight rule choice.")
        return
    allow = ask_yes_no("Allow repeated wins for this prize?")
    try:
        config.add_prize(name, quantity, rule_map[choice], allow)
        print(f"Prize '{name}' added.")
    except ValueError as exc:
        print(f"Error: {exc}")


def configure_prizes(config):
    print(WEIGHT_RULE_EXPLANATION)
    while True:
        print()
        print(config.rule_summary())
        print("Options: [a] add prize  [x] remove prize  [r] reorder prizes  "
              "[c] confirm and finish  [b] back")
        choice = ask("Choice: ").lower()
        if choice == "a":
            if config.is_full():
                print("Maximum number of prizes (5) reached.")
            else:
                add_prize_interactive(config)
        elif choice == "x":
            if not config.prizes:
                print("No prizes to remove.")
                continue
            idx_text = ask("Prize number to remove: ")
            try:
                removed = config.remove_prize(int(idx_text) - 1)
                print(f"Removed '{removed['name']}'.")
            except ValueError:
                print("Invalid prize number.")
        elif choice == "r":
            if len(config.prizes) < 2:
                print("At least two prizes are needed to reorder.")
                continue
            order_text = ask("New order (e.g. 2,1,3): ")
            try:
                order = [int(x.strip()) for x in order_text.split(",") if x.strip()]
                config.reorder(order)
                print("Prize order updated.")
            except ValueError as exc:
                print(f"Error: {exc}")
        elif choice == "c":
            if not config.prizes:
                print("Please add at least one prize before confirming.")
                continue
            if config.has_repeat_risk():
                print("WARNING: Repeated winners are possible under the current configuration.")
            if ask_yes_no("Confirm this configuration and proceed to the draw?"):
                config.confirm()
                print("Configuration confirmed.")
                return True
        elif choice == "b":
            return False
        else:
            print("Unknown option.")


def run_draw(mgr, config, engine, display, state):
    if not mgr.employees:
        print("No employee list loaded. Please import first.")
        return
    if not config.user_confirmed:
        print("Please configure and confirm the prizes first (option 5).")
        return
    try:
        results = engine.execute_lottery(mgr.employees, config.to_engine_prizes())
    except ValueError as exc:
        print(f"Error: {exc}")
        return
    state["results"] = results
    display.set_results(results)
    print()
    display.display_results()


def main():
    mgr = EmployeeManager()
    config = LotteryConfig()
    engine = LotteryEngine()
    display = ResultDisplay(file_utils=FileUtils())
    state = {"results": None}

    while True:
        print(MENU)
        choice = ask("Select an option: ")
        if choice == "1":
            import_list(mgr)
        elif choice == "2":
            print(mgr.format_summary())
        elif choice == "3":
            preview(mgr)
        elif choice == "4":
            query(mgr)
        elif choice == "5":
            if not mgr.employees:
                print("Tip: import the employee list first (option 1).")
            configure_prizes(config)
        elif choice == "6":
            run_draw(mgr, config, engine, display, state)
        elif choice == "7":
            if state["results"] is None:
                print("No draw results yet. Run the lottery first.")
            else:
                display.display_results()
        elif choice == "8":
            if not mgr.employees:
                print("No employee list loaded. Please import first.")
            else:
                display.display_fairness_report(mgr.employees)
        elif choice == "9":
            if state["results"] is None:
                print("No draw results yet. Run the lottery first.")
            elif not mgr.employees:
                print("No employee list loaded. Please import first.")
            else:
                path = display.save_report(mgr.employees)
                print(f"Report saved to: {path}")
        elif choice == "0":
            print("Goodbye.")
            return 0
        else:
            print("Unknown option, please try again.")


if __name__ == "__main__":
    sys.exit(main())
