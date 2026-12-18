"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import WEIGHT_RULE_LABELS, RuleConfig  # noqa: E402


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return "0"


def confirm(prompt: str) -> bool:
    return ask(prompt + " (y/n): ").lower() in ("y", "yes", "是")


def print_menu() -> None:
    print("\n==== Cheng Qingdao District 1 Lottery System ====")
    print("1. 导入员工名单 (Import employee list)")
    print("2. 查看统计信息 (View statistics)")
    print("3. 预览工龄排序前10名 (Preview top 10 by tenure)")
    print("4. 按工号查询 (Query by employee ID)")
    print("5. 配置抽奖规则 (Configure lottery rules)")
    print("6. 执行抽奖 (Run lottery)")
    print("7. 查看抽奖结果 (View results)")
    print("8. 查看公平性报告 (View fairness report)")
    print("9. 保存结果到TXT (Save results to TXT)")
    print("0. 退出 (Exit)")


def handle_import(manager: EmployeeManager) -> None:
    path = ask("请输入员工名单文件路径: ")
    try:
        count = manager.import_file(path)
    except EmployeeImportError as exc:
        print(f"错误: {exc}")
        return
    print(f"导入成功，共 {count} 条记录。")
    print(manager.format_statistics())


def handle_preview(manager: EmployeeManager) -> None:
    if not manager.employees:
        print("尚未导入员工名单。")
        return
    descending = ask("按工龄降序排列? (y=降序 / n=升序, 默认y): ").lower() not in ("n", "no")
    order = "descending" if descending else "ascending"
    print(f"Top 10 by tenure ({order}):")
    for idx, emp in enumerate(manager.preview(descending), 1):
        print(
            f"{idx:2d}. {emp['name']} | ID: {emp['employee_id']} | "
            f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
        )


def handle_query(manager: EmployeeManager) -> None:
    emp_id = ask("请输入工号: ")
    emp = manager.query_by_id(emp_id)
    if emp is None:
        print("未找到该工号的员工。")
        return
    print(
        f"Name: {emp['name']}\nID: {emp['employee_id']}\n"
        f"Points: {emp['score']}\nTenure: {emp['tenure']} months"
    )


def add_prize_interactive(rules: RuleConfig) -> None:
    name = ask("奖项名称: ")
    try:
        quantity = int(ask("奖项数量(正整数): "))
    except ValueError:
        print("错误: 奖项数量必须为正整数。")
        return
    print("权重规则: 1=平均加权(uniform)  2=积分加权(points)  3=工龄加权(tenure)")
    rule_key = ask("请选择权重规则 (1/2/3): ")
    if rule_key not in WEIGHT_CHOICES:
        print("错误: 无效的权重规则选择。")
        return
    allow = confirm("是否允许重复中奖")
    try:
        rules.add_prize(name, quantity, WEIGHT_CHOICES[rule_key], allow)
        print("奖项添加成功。")
    except ValueError as exc:
        print(f"错误: {exc}")


def move_prize_interactive(rules: RuleConfig) -> None:
    if not rules.prizes:
        print("当前没有奖项。")
        return
    try:
        src = int(ask("请输入要移动的奖项序号: ")) - 1
        dst = int(ask("请输入移动到的目标序号: ")) - 1
        rules.move_prize(src, dst)
        print("奖项顺序已更新。")
    except (ValueError, IndexError) as exc:
        print(f"错误: {exc if isinstance(exc, IndexError) else '请输入有效的序号。'}")


def show_prizes(rules: RuleConfig) -> None:
    if not rules.prizes:
        print("当前没有奖项。")
        return
    for idx, prize in enumerate(rules.prizes, 1):
        print(
            f"{idx}. {prize['name']} | 数量: {prize['quantity']} | "
            f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
            f"重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
        )


def configure_rules(rules: RuleConfig) -> None:
    while True:
        print("\n-- 抽奖规则配置 --")
        print("1. 添加奖项  2. 调整奖项顺序  3. 查看当前奖项  0. 返回")
        choice = ask("请选择: ")
        if choice == "1":
            if len(rules.prizes) >= RuleConfig.MAX_PRIZES:
                print(f"错误: 最多只能设置 {RuleConfig.MAX_PRIZES} 个奖项。")
            else:
                add_prize_interactive(rules)
        elif choice == "2":
            show_prizes(rules)
            move_prize_interactive(rules)
        elif choice == "3":
            show_prizes(rules)
        elif choice == "0":
            return
        else:
            print("无效选择。")


def run_lottery(manager: EmployeeManager, rules: RuleConfig, display: ResultDisplay,
                engine: LotteryEngine) -> bool:
    if not manager.employees:
        print("错误: 请先导入员工名单。")
        return False
    if not rules.prizes:
        print("错误: 请先配置抽奖规则。")
        return False
    print(rules.summary(len(manager.employees)))
    if not confirm("确认开始抽奖"):
        print("已取消抽奖。")
        return False
    results = engine.execute_lottery(manager.employees, rules.get_prizes())
    display.set_results(results)
    print("抽奖完成。可通过菜单 7 查看结果。")
    return True


def main() -> None:
    manager = EmployeeManager()
    rules = RuleConfig()
    engine = LotteryEngine()
    display = ResultDisplay()

    while True:
        print_menu()
        choice = ask("请选择功能: ")
        if choice == "1":
            handle_import(manager)
        elif choice == "2":
            if manager.employees:
                print(manager.format_statistics())
            else:
                print("尚未导入员工名单。")
        elif choice == "3":
            handle_preview(manager)
        elif choice == "4":
            handle_query(manager)
        elif choice == "5":
            configure_rules(rules)
        elif choice == "6":
            run_lottery(manager, rules, display, engine)
        elif choice == "7":
            display.display_results()
        elif choice == "8":
            if manager.employees:
                display.display_fairness_report(manager.employees)
            else:
                print("尚未导入员工名单。")
        elif choice == "9":
            if manager.employees:
                path = display.save_report(manager.employees)
                print(f"结果已保存到: {os.path.abspath(path)}")
            else:
                print("尚未导入员工名单。")
        elif choice == "0":
            print("再见！")
            return
        else:
            print("无效选择，请重新输入。")


if __name__ == "__main__":
    main()
