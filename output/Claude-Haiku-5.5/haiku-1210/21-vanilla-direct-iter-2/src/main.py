"""Entry point: command-line interface for the lottery system."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
1) Import employee list
2) Show statistics
3) Preview employees (top 10 by tenure)
4) Query employee by ID
5) Configure prizes
6) Run lottery
7) View draw results
8) Save results and fairness report
0) Exit
"""


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt):
    text = ask(prompt)
    try:
        return int(text)
    except ValueError:
        print("Invalid input: please enter an integer.")
        return None


def import_employees(manager):
    path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
    try:
        count = manager.import_file(path)
    except EmployeeImportError as error:
        print(error)
        print("Import terminated.")
        return
    except (OSError, ValueError) as error:
        print(f"Failed to read file: {error}")
        print("Import terminated.")
        return
    print(f"Imported {count} employee records successfully.")
    manager.print_statistics()


def show_preview(manager):
    if len(manager) == 0:
        print("No employee data loaded.")
        return
    ascending = ask("Sort by tenure ascending? (y/n, default y): ").lower() != "n"
    manager.print_preview(ascending)


def query_employee(manager):
    if len(manager) == 0:
        print("No employee data loaded.")
        return
    employee_id = ask("Enter employee ID: ")
    emp = manager.find_by_id(employee_id)
    if emp is None:
        print(f"No employee found with ID {employee_id}.")
        return
    print(
        f"Name: {emp['name']} | ID: {emp['employee_id']} | Points: {emp['score']} | "
        f"Tenure: {emp['tenure']} months | Department: {emp['employee_id'][:2]}"
    )


def add_prize_interactive(rules):
    if len(rules) >= MAX_PRIZES:
        print(f"Maximum of {MAX_PRIZES} prizes reached.")
        return
    name = ask("Prize name: ")
    quantity = ask_int("Number of items (positive integer): ")
    if quantity is None or quantity <= 0:
        print("Number of items must be a positive integer.")
        return
    print("Weight rule:")
    print("  1) Uniform weighting (every employee has an equal chance)")
    print("  2) Points-based weighting (probability proportional to points)")
    print("  3) Tenure-based weighting (probability proportional to tenure)")
    choice = ask("Select weight rule (1/2/3): ")
    if choice not in WEIGHT_CHOICES:
        print("Invalid weight rule selection.")
        return
    allow_duplicate = ask("Allow repeated wins for this prize? (y/n): ").lower() == "y"
    try:
        rules.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_duplicate)
        print("Prize added.")
    except ValueError as error:
        print(error)


def configure_prizes(rules):
    while True:
        print("\n--- Prize configuration ---")
        if len(rules) == 0:
            print("(no prizes yet)")
        for index, prize in enumerate(rules.prizes, start=1):
            repeat_text = "yes" if prize["allow_duplicate"] else "no"
            print(
                f"{index}. {prize['name']} x{prize['quantity']} | "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeat: {repeat_text}"
            )
        print("1) Add prize  2) Remove prize  3) Change prize order  4) Done")
        choice = ask("Select: ")
        if choice == "1":
            add_prize_interactive(rules)
        elif choice == "2":
            position = ask_int("Prize number to remove: ")
            if position is None:
                continue
            try:
                rules.remove_prize(position - 1)
                print("Prize removed.")
            except IndexError as error:
                print(error)
        elif choice == "3":
            source = ask_int("Current position of the prize: ")
            target = ask_int("New position: ")
            if source is None or target is None:
                continue
            try:
                rules.move_prize(source - 1, target - 1)
                print("Prize order updated.")
            except IndexError as error:
                print(error)
        elif choice == "4":
            if len(rules) == 0:
                print("At least one prize is required.")
                continue
            return
        else:
            print("Invalid selection.")


def run_lottery(manager, rules, engine, display):
    if len(manager) == 0:
        print("Please import an employee list first.")
        return
    if len(rules) == 0:
        print("Please configure at least one prize first.")
        return

    print(rules.summary(len(manager)))
    for warning in rules.repeat_risk_warnings():
        print(f"WARNING: {warning}")

    if ask("Confirm and start the draw? (y/n): ").lower() != "y":
        print("Draw cancelled.")
        return

    employees = manager.employees
    results = engine.execute_lottery(employees, rules.prizes)
    display.set_results(results)

    print("\nDraw completed.")
    display.display_results()
    display.display_fairness_report(employees)

    if ask("Save results and fairness report to a TXT file? (y/n): ").lower() == "y":
        path = display.save_report(employees)
        print(f"Results saved to: {path}")


def save_report(manager, display):
    if not display.has_results():
        print("No draw results available. Please run the lottery first.")
        return
    path = display.save_report(manager.employees)
    print(f"Results saved to: {path}")


def main():
    manager = EmployeeManager(FileUtils())
    rules = RuleConfig()
    engine = LotteryEngine()
    display = ResultDisplay(FileUtils())

    while True:
        print(MENU)
        choice = ask("Select an option: ")
        if choice == "1":
            import_employees(manager)
        elif choice == "2":
            manager.print_statistics()
        elif choice == "3":
            show_preview(manager)
        elif choice == "4":
            query_employee(manager)
        elif choice == "5":
            configure_prizes(rules)
        elif choice == "6":
            run_lottery(manager, rules, engine, display)
        elif choice == "7":
            display.display_results()
        elif choice == "8":
            save_report(manager, display)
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
