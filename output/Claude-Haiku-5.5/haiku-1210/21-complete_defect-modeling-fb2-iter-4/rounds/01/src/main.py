"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.rule_config import MAX_PRIZES, WEIGHT_RULE_LABELS, RuleConfig
from modules.result_display import ResultDisplay


MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee summary
3. Preview records (top 10 by tenure)
4. Query employee by ID
5. Configure lottery rules
6. Run lottery draw
7. View draw results
8. Show fairness report
9. Save results and fairness report (TXT)
0. Exit
"""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_int(prompt: str) -> int | None:
    text = ask(prompt)
    if text.isdigit() and int(text) > 0:
        return int(text)
    print("请输入正整数。")
    return None


def import_employees(manager: EmployeeManager) -> None:
    path = ask("Enter the path of the employee file (CSV/TXT): ")
    try:
        count = manager.import_file(path)
        print(f"Imported {count} employee(s) successfully.")
    except EmployeeImportError as error:
        print(f"导入失败：{error}")
    except (FileNotFoundError, ValueError) as error:
        print(f"导入失败：{error}")


def preview_records(manager: EmployeeManager) -> None:
    if not manager.employees:
        print("请先导入员工名单。")
        return
    order = ask("Sort by tenure: 1) descending  2) ascending: ")
    ascending = order == "2"
    rows = manager.preview(ascending=ascending, limit=10)
    print(f"--- Top {len(rows)} records sorted by tenure ({'ascending' if ascending else 'descending'}) ---")
    for index, e in enumerate(rows, start=1):
        print(
            f"{index}. {e['name']} | ID: {e['employee_id']} | Points: {e['score']} | "
            f"Tenure (months): {e['tenure']}"
        )


def query_employee(manager: EmployeeManager) -> None:
    if not manager.employees:
        print("请先导入员工名单。")
        return
    employee_id = ask("Enter employee ID: ")
    found = manager.find_by_id(employee_id)
    if found is None:
        print("未找到该工号的员工。")
    else:
        print(
            f"Name: {found['name']} | ID: {found['employee_id']} | Points: {found['score']} | "
            f"Tenure (months): {found['tenure']}"
        )


def add_prize_flow(config: RuleConfig) -> None:
    if config.total_prizes() >= MAX_PRIZES:
        print(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        return
    name = ask("Prize name (must be unique): ")
    quantity = ask_int("Number of items (positive integer): ")
    if quantity is None:
        return
    print("Weight rule: 1) Uniform  2) Points-based  3) Tenure-based")
    rule_choice = ask("Choose 1/2/3: ")
    rule = {"1": "equal", "2": "score", "3": "tenure"}.get(rule_choice)
    if rule is None:
        print("权重规则选择无效。")
        return
    repeat_choice = ask("Allow repeated wins for this prize? (y/n): ").lower()
    allow_duplicate = repeat_choice in ("y", "yes")
    try:
        config.add_prize(name, quantity, rule, allow_duplicate)
        print("Prize added.")
    except ValueError as error:
        print(f"配置失败：{error}")


def configure_rules(config: RuleConfig) -> None:
    while True:
        print(config.summary_text())
        print("1) Add prize  2) Remove prize  3) Change prize order  4) Confirm and proceed  0) Back")
        choice = ask("> ")
        if choice == "1":
            add_prize_flow(config)
        elif choice == "2":
            index = ask_int("Prize number to remove: ")
            if index is not None:
                try:
                    removed = config.remove_prize(index - 1)
                    print(f"Removed prize: {removed['name']}")
                except ValueError as error:
                    print(f"操作失败：{error}")
        elif choice == "3":
            source = ask_int("Prize number to move: ")
            target = ask_int("New position: ")
            if source is not None and target is not None:
                try:
                    config.move_prize(source - 1, target - 1)
                    print("Prize order updated.")
                except ValueError as error:
                    print(f"操作失败：{error}")
        elif choice == "4":
            if config.total_prizes() == 0:
                print("请先至少配置一个奖项。")
                continue
            if config.repeat_winner_risk():
                print("WARNING: There is a risk of repeated winners.")
            answer = ask("Confirm the rules and proceed to the draw? (y/n): ").lower()
            if answer in ("y", "yes"):
                config.confirm()
                print("Rules confirmed.")
                return
        elif choice == "0":
            return
        else:
            print("无效选项。")


def run_draw(manager: EmployeeManager, config: RuleConfig, display: ResultDisplay):
    if not manager.employees:
        print("请先导入员工名单。")
        return False
    if not config.confirmed:
        print("请先配置并确认抽奖规则。")
        return False
    engine = LotteryEngine()
    results = engine.execute_lottery(manager.employees, config.get_prizes())
    display.set_results(results)
    print("Draw completed.")
    return True


def save_outputs(manager: EmployeeManager, display: ResultDisplay) -> None:
    if not display.results:
        print("No draw results to save. Please run the draw first.")
        return
    path = display.save_report(manager.employees)
    print(f"Report saved to: {path}")


def main() -> None:
    manager = EmployeeManager()
    config = RuleConfig()
    display = ResultDisplay()

    while True:
        print(MENU)
        choice = ask("Select an option: ")
        if choice == "1":
            import_employees(manager)
        elif choice == "2":
            if manager.employees:
                print(manager.summary_text())
            else:
                print("请先导入员工名单。")
        elif choice == "3":
            preview_records(manager)
        elif choice == "4":
            query_employee(manager)
        elif choice == "5":
            configure_rules(config)
        elif choice == "6":
            run_draw(manager, config, display)
        elif choice == "7":
            display.display_results()
        elif choice == "8":
            if manager.employees:
                display.display_fairness_report(manager.employees)
            else:
                print("请先导入员工名单。")
        elif choice == "9":
            save_outputs(manager, display)
        elif choice == "0":
            print("Goodbye.")
            return
        else:
            print("无效选项，请重新选择。")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        sys.exit(0)
