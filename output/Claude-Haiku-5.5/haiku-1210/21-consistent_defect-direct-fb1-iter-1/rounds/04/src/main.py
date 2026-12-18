"""Entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import LotteryRuleManager
from modules.result_display import ResultDisplay
from utils.console import print_header, prompt, prompt_yes_no


MENU = """
------------------------------------------
 1. Import employee list
 2. Show employee statistics
 3. Preview / query employees
 4. Configure prizes and run lottery
 5. View draw results
 6. View fairness report
 7. Save results and report to TXT
 0. Exit
------------------------------------------"""


def import_employees(employee_mgr):
    path = prompt("Enter the path of the employee file (CSV/TXT): ")
    if employee_mgr.import_file(path):
        employee_mgr.show_statistics()


def preview_menu(employee_mgr):
    while True:
        print("\n 1. Top 10 by tenure (ascending)")
        print(" 2. Top 10 by tenure (descending)")
        print(" 3. Query employee by ID")
        print(" 0. Back")
        choice = prompt("Select an option: ")
        if choice == "1":
            employee_mgr.preview("asc")
        elif choice == "2":
            employee_mgr.preview("desc")
        elif choice == "3":
            employee_id = prompt("Enter employee ID: ")
            employee_mgr.query_by_id(employee_id)
        elif choice == "0":
            return
        else:
            print("Invalid option.")


def run_draw(employee_mgr, display):
    employees = employee_mgr.get_employees()
    if not employees:
        print("Please import an employee list first.")
        return

    rule_mgr = LotteryRuleManager()
    if not rule_mgr.configure_interactively():
        print("No prizes configured. Lottery cancelled.")
        return

    rule_mgr.display_summary()
    if not prompt_yes_no("Confirm and start the draw? (y/n): "):
        print("Lottery cancelled.")
        return

    engine = LotteryEngine()
    results = engine.execute_lottery(employees, rule_mgr.get_prizes())
    display.set_results(results)
    print("\nDraw completed.")
    display.display_results()
    display.display_fairness_report(employees)


def main():
    employee_mgr = EmployeeManager()
    display = ResultDisplay()
    print_header("Cheng Qingdao District 1 Lottery System")

    try:
        while True:
            print(MENU)
            choice = prompt("Select an option: ")
            if choice == "1":
                import_employees(employee_mgr)
            elif choice == "2":
                employee_mgr.show_statistics()
            elif choice == "3":
                preview_menu(employee_mgr)
            elif choice == "4":
                run_draw(employee_mgr, display)
            elif choice == "5":
                display.display_results()
            elif choice == "6":
                display.display_fairness_report(employee_mgr.get_employees())
            elif choice == "7":
                if not display.has_results():
                    print("No draw results to save. Please run a lottery first.")
                else:
                    path = display.save_report(employee_mgr.get_employees())
                    print(f"Results and fairness report saved to: {path}")
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the system.")


if __name__ == "__main__":
    main()
