"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeListManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import (
    MAX_PRIZES,
    WEIGHT_DESCRIPTIONS,
    WEIGHT_LABELS,
    WEIGHT_RULES,
    RuleConfigurator,
)


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(prompt + " (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def ask_int(prompt: str):
    text = ask(prompt)
    try:
        return int(text)
    except ValueError:
        return None


def employee_menu(manager: EmployeeListManager) -> None:
    while True:
        print("\n--- Employee List Management ---")
        print("1. Import employee list (CSV/text)")
        print("2. Show summary statistics")
        print("3. Preview top 10 by length of employment")
        print("4. Query employee by ID")
        print("0. Back")
        choice = ask("Select: ")
        if choice == "1":
            path = ask("Path to employee file: ")
            if manager.import_file(path):
                manager.print_summary()
        elif choice == "2":
            manager.print_summary()
        elif choice == "3":
            if not manager.has_data():
                print("No employee list loaded.")
                continue
            order = ask("Sort order - (d)escending or (a)scending [d]: ").lower()
            manager.preview(descending=(order != "a"))
        elif choice == "4":
            if not manager.has_data():
                print("No employee list loaded.")
                continue
            manager.query_and_print(ask("Employee ID: "))
        elif choice == "0":
            return
        else:
            print("Invalid option.")


def configure_rules(config: RuleConfigurator) -> None:
    while True:
        print("\n--- Lottery Rule Configuration ---")
        config.print_summary()
        print("1. Add prize")
        print("2. Change prize order")
        print("3. Remove prize")
        print("0. Back")
        choice = ask("Select: ")
        if choice == "1":
            add_prize(config)
        elif choice == "2":
            change_order(config)
        elif choice == "3":
            remove_prize(config)
        elif choice == "0":
            return
        else:
            print("Invalid option.")


def add_prize(config: RuleConfigurator) -> None:
    if config.is_full():
        print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        return
    name = ask("Prize name: ")
    quantity = ask_int("Number of items (positive integer): ")
    if quantity is None:
        print("Number of items must be an integer.")
        return
    print("Weight rule:")
    for index, rule in enumerate(WEIGHT_RULES, start=1):
        print(f"  {index}. {WEIGHT_LABELS[rule]} - {WEIGHT_DESCRIPTIONS[rule]}")
    choice = ask("Select weight rule (1-3): ")
    if choice not in ("1", "2", "3"):
        print("Invalid weight rule.")
        return
    weight_rule = WEIGHT_RULES[int(choice) - 1]
    allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
    try:
        prize = config.add_prize(name, quantity, weight_rule, allow_duplicate)
        print(f"Prize '{prize['name']}' added.")
    except ValueError as exc:
        print(f"Error: {exc}")


def change_order(config: RuleConfigurator) -> None:
    if len(config.prizes) < 2:
        print("At least two prizes are required to change the order.")
        return
    source = ask_int("Prize number to move: ")
    destination = ask_int("New position: ")
    if source is None or destination is None:
        print("Invalid input.")
        return
    try:
        config.move_prize(source - 1, destination - 1)
        print("Prize order updated.")
    except ValueError as exc:
        print(f"Error: {exc}")


def remove_prize(config: RuleConfigurator) -> None:
    index = ask_int("Prize number to remove: ")
    if index is None:
        print("Invalid input.")
        return
    try:
        config.remove_prize(index - 1)
        print("Prize removed.")
    except ValueError as exc:
        print(f"Error: {exc}")


def run_draw(manager, config, engine, display):
    if not manager.has_data():
        print("Please import an employee list first.")
        return None
    if not config.prizes:
        print("Please configure at least one prize first.")
        return None

    config.print_summary()
    if not ask_yes_no("Confirm the rules and start the draw?"):
        print("Draw cancelled.")
        return None

    config.confirmed = True
    results = engine.execute_lottery(manager.employees, config.to_prizes())
    display.set_results(results)
    print("Draw completed.")
    return results


def main() -> None:
    manager = EmployeeListManager()
    config = RuleConfigurator()
    engine = LotteryEngine()
    display = ResultDisplay()
    has_results = False

    while True:
        print("\n===== Cheng Qingdao District 1 Lottery System =====")
        print("1. Employee list management")
        print("2. Lottery rule configuration")
        print("3. Run lottery draw")
        print("4. View draw results")
        print("5. View fairness report")
        print("6. Save results and fairness report (TXT)")
        print("0. Exit")
        choice = ask("Select: ")

        if choice == "1":
            employee_menu(manager)
        elif choice == "2":
            configure_rules(config)
        elif choice == "3":
            if run_draw(manager, config, engine, display) is not None:
                has_results = True
        elif choice == "4":
            if not has_results:
                print("No draw results yet. Run the draw first.")
            else:
                display.display_results()
        elif choice == "5":
            if not has_results:
                print("No draw results yet. Run the draw first.")
            else:
                display.display_fairness_report(manager.employees)
        elif choice == "6":
            if not has_results:
                print("No draw results yet. Run the draw first.")
            else:
                path = display.save_report(manager.employees)
                print(f"Results and fairness report saved to: {path}")
        elif choice == "0":
            print("Goodbye.")
            return
        else:
            print("Invalid option.")


if __name__ == "__main__":
    sys.exit(main())
