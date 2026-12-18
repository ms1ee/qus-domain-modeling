"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from __future__ import annotations

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import (
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    RuleConfigError,
    RuleConfigurator,
)

MAIN_MENU = """
==================== Cheng Qingdao District 1 Lottery System ====================
 1. Import employee list
 2. Show employee list statistics
 3. Preview records (top 10 by length of employment)
 4. Query employee by ID
 5. Configure lottery prizes
 6. Adjust prize order
 7. Run lottery
 8. View draw results
 9. View fairness report
10. Save results and fairness report (TXT)
 0. Exit
=================================================================================
"""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_int(prompt: str, minimum: int = 1) -> int:
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter an integer.")
            continue
        if value < minimum:
            print(f"Please enter an integer >= {minimum}.")
            continue
        return value


def import_list(manager: EmployeeManager) -> None:
    path = ask("Enter the path of the employee file (CSV/TXT): ")
    if not path:
        print("No file specified.")
        return
    try:
        count = manager.import_file(path)
    except EmployeeImportError as exc:
        print(f"导入失败: {exc}")
        print("Import terminated. The previous employee list (if any) is unchanged.")
        return
    print(f"Import successful: {count} employee record(s) loaded from {path}.")
    manager.print_statistics()


def require_employees(manager: EmployeeManager) -> bool:
    if not manager.employees:
        print("No employee list loaded. Please import an employee list first.")
        return False
    return True


def show_statistics(manager: EmployeeManager) -> None:
    if require_employees(manager):
        manager.print_statistics()


def preview_records(manager: EmployeeManager) -> None:
    if not require_employees(manager):
        return
    order = ""
    while order not in ("asc", "desc"):
        order = ask("Sort by length of employment: 'asc' (ascending) or 'desc' (descending): ").lower()
    manager.print_preview(order)


def query_employee(manager: EmployeeManager) -> None:
    if not require_employees(manager):
        return
    employee_id = ask("Enter employee ID: ")
    employee = manager.query(employee_id)
    if employee is None:
        print(f"No employee found with ID '{employee_id}'.")
        return
    print(
        f"Name: {employee['name']} | ID: {employee['employee_id']} | "
        f"Department: {manager.department_of(employee['employee_id'])} | "
        f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
    )


def add_prize_interactive(configurator: RuleConfigurator) -> None:
    if len(configurator.prizes) >= MAX_PRIZES:
        print(f"At most {MAX_PRIZES} prizes can be configured.")
        return
    name = ask("Prize name (must be unique): ")
    quantity = ask_int("Number of items (positive integer): ")
    print("Weight calculation rule:")
    for key, (_, description) in WEIGHT_RULE_CHOICES.items():
        print(f"  {key}. {description}")
    choice = ""
    while choice not in WEIGHT_RULE_CHOICES:
        choice = ask("Choose weight rule (1/2/3): ")
    weight_rule = WEIGHT_RULE_CHOICES[choice][0]
    print("Repeated wins: if allowed, an employee who already won an earlier prize may be drawn again.")
    allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
    try:
        configurator.add_prize(name, quantity, weight_rule, allow_duplicate)
        print("Prize added.")
    except RuleConfigError as exc:
        print(f"Error: {exc}")


def remove_prize_interactive(configurator: RuleConfigurator) -> None:
    if not configurator.prizes:
        print("No prizes configured.")
        return
    show_prizes(configurator)
    index = ask_int("Enter the number of the prize to remove: ", minimum=1)
    try:
        configurator.remove_prize(index - 1)
        print("Prize removed.")
    except RuleConfigError as exc:
        print(f"Error: {exc}")


def show_prizes(configurator: RuleConfigurator) -> None:
    prizes = configurator.prizes
    if not prizes:
        print("No prizes configured.")
        return
    for idx, prize in enumerate(prizes, start=1):
        print(
            f"{idx}. {prize['name']} | quantity: {prize['quantity']} | "
            f"weight rule: {prize['weight_rule']} | "
            f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
        )


def configure_prizes(configurator: RuleConfigurator) -> None:
    while True:
        print("\n--- Lottery Rule Configuration ---")
        show_prizes(configurator)
        print("1. Add prize\n2. Remove prize\n0. Back")
        choice = ask("Select: ")
        if choice == "1":
            add_prize_interactive(configurator)
        elif choice == "2":
            remove_prize_interactive(configurator)
        elif choice == "0":
            return
        else:
            print("Invalid option.")


def adjust_order(configurator: RuleConfigurator) -> None:
    if len(configurator.prizes) < 2:
        print("At least two prizes are required to adjust the order.")
        return
    show_prizes(configurator)
    count = len(configurator.prizes)
    from_pos = ask_int(f"Move which prize (1-{count})? ", minimum=1)
    to_pos = ask_int(f"Move it to position (1-{count})? ", minimum=1)
    try:
        configurator.move_prize(from_pos - 1, to_pos - 1)
        print("New prize order:")
        show_prizes(configurator)
    except RuleConfigError as exc:
        print(f"Error: {exc}")


def run_lottery(
    manager: EmployeeManager,
    configurator: RuleConfigurator,
    engine: LotteryEngine,
    display: ResultDisplay,
):
    if not require_employees(manager):
        return None
    if not configurator.prizes:
        print("No prizes configured. Please configure prizes first.")
        return None
    print(configurator.build_summary())
    if not ask_yes_no("Confirm the rules and start the draw?"):
        print("Draw cancelled.")
        return None
    results = engine.execute_lottery(manager.employees, configurator.prizes)
    display.set_results(results)
    print("Draw completed.")
    return results


def main() -> None:
    manager = EmployeeManager()
    configurator = RuleConfigurator()
    engine = LotteryEngine()
    display = ResultDisplay()
    has_results = False

    while True:
        print(MAIN_MENU)
        choice = ask("Select an option: ")
        if choice == "1":
            import_list(manager)
        elif choice == "2":
            show_statistics(manager)
        elif choice == "3":
            preview_records(manager)
        elif choice == "4":
            query_employee(manager)
        elif choice == "5":
            configure_prizes(configurator)
        elif choice == "6":
            adjust_order(configurator)
        elif choice == "7":
            if run_lottery(manager, configurator, engine, display) is not None:
                has_results = True
        elif choice == "8":
            if has_results:
                display.display_results(use_color=True)
            else:
                print("No draw results yet. Run the lottery first.")
        elif choice == "9":
            if has_results:
                display.display_fairness_report(manager.employees)
            else:
                print("No draw results yet. Run the lottery first.")
        elif choice == "10":
            if has_results:
                path = display.save_report(manager.employees)
                print(f"Results and fairness report saved to: {path}")
            else:
                print("No draw results yet. Run the lottery first.")
        elif choice == "0":
            print("Goodbye.")
            break
        else:
            print("Invalid option. Please try again.")


if __name__ == "__main__":
    main()
