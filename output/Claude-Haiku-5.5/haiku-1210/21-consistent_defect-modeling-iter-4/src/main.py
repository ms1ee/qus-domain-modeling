"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_list import EmployeeList  # noqa: E402
from modules.lottery_config import (  # noqa: E402
    MAX_PRIZES,
    WEIGHT_CHOICES,
    LotteryConfig,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单（前10条，按在职月数排序）
4. 按工号查询员工
5. 配置奖项并执行抽奖
6. 查看抽奖结果（按奖项分组）
7. 查看公平性报告
8. 保存抽奖结果与公平性报告（TXT）
0. 退出
==============================================================="""


class ExitRequested(Exception):
    """Raised when the user cancels input (Ctrl+C / EOF)."""


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def ask_yes_no(prompt):
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_positive_int(prompt):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("请输入正整数。")
            continue
        if value > 0:
            return value
        print("请输入正整数。")


def ask_weight_choice():
    print("权重规则：1-统一权重  2-积分权重  3-任期权重")
    while True:
        choice = ask("请选择权重规则 (1/2/3): ")
        if choice in WEIGHT_CHOICES:
            return WEIGHT_CHOICES[choice]
        print("无效选择，请输入 1、2 或 3。")


def parse_order(text, count):
    parts = [part.strip() for part in text.replace("，", ",").split(",") if part.strip()]
    try:
        order = [int(part) for part in parts]
    except ValueError:
        raise ValueError("顺序必须为数字，并使用逗号分隔。")
    if sorted(order) != list(range(1, count + 1)):
        raise ValueError(f"顺序必须包含 1 到 {count} 的每个编号一次。")
    return order


def import_employees(state):
    path = ask("请输入名单文件路径（CSV/TXT）: ").strip('"').strip("'")
    if not path:
        print("未输入文件路径。")
        return
    employee_list = EmployeeList()
    try:
        count = employee_list.import_file(path)
    except (OSError, ValueError) as exc:
        print(f"错误：{exc}")
        return
    state["employees"] = employee_list
    print(f"导入成功，共 {count} 条记录。")
    print(employee_list.format_statistics())


def show_statistics(state):
    employee_list = state["employees"]
    if employee_list is None or not employee_list.records:
        print("请先导入员工名单（选项1）。")
        return
    print(employee_list.format_statistics())


def preview(state):
    employee_list = state["employees"]
    if employee_list is None or not employee_list.records:
        print("请先导入员工名单（选项1）。")
        return
    print("排序方式：1-按在职月数升序  2-按在职月数降序")
    ascending = ask("请选择 (1/2): ") != "2"
    rows = employee_list.preview(ascending=ascending)
    print(f"前 {len(rows)} 条记录：")
    for index, emp in enumerate(rows, start=1):
        print(
            f"{index}. {emp['name']} | ID: {emp['employee_id']} | "
            f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
        )


def query(state):
    employee_list = state["employees"]
    if employee_list is None or not employee_list.records:
        print("请先导入员工名单（选项1）。")
        return
    employee_id = ask("请输入要查询的工号: ")
    emp = employee_list.query_by_id(employee_id)
    if emp is None:
        print(f"未找到工号为 {employee_id} 的员工。")
        return
    print(
        f"姓名: {emp['name']} | 工号: {emp['employee_id']} | 部门: {emp['employee_id'][:2]} | "
        f"参与积分: {emp['score']} | 在职月数: {emp['tenure']}"
    )


def configure_and_draw(state):
    employee_list = state["employees"]
    if employee_list is None or not employee_list.records:
        print("请先导入员工名单（选项1）。")
        return

    config = LotteryConfig()
    print(f"最多可配置 {MAX_PRIZES} 个奖项。")
    while True:
        name = ask("奖项名称（须唯一）: ")
        quantity = ask_positive_int("奖项数量（正整数）: ")
        weight_rule = ask_weight_choice()
        allow_duplicate = ask_yes_no("是否允许重复中奖")
        try:
            config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except ValueError as exc:
            print(f"配置失败：{exc}")
        else:
            print(f"已添加奖项：{name.strip()}")

        if config.total_prizes >= MAX_PRIZES:
            print("已达到奖项数量上限。")
            break
        if not ask_yes_no("是否继续添加奖项"):
            break

    if config.total_prizes == 0:
        print("未配置任何奖项，已返回主菜单。")
        return

    if config.total_prizes > 1 and ask_yes_no("是否调整奖项抽取顺序"):
        order_text = ask(f"请输入新的顺序（逗号分隔，例如 {','.join(str(i) for i in range(1, config.total_prizes + 1))}）: ")
        try:
            config.reorder(parse_order(order_text, config.total_prizes))
        except ValueError as exc:
            print(f"顺序未修改：{exc}")

    print(config.summary_text())
    if not ask_yes_no("确认以上规则并开始抽奖"):
        print("已取消抽奖。")
        return

    try:
        config.confirm()
        results = state["engine"].execute_lottery(employee_list.records, config.prizes)
    except ValueError as exc:
        print(f"抽奖失败：{exc}")
        return

    state["display"].set_results(results)
    state["has_results"] = True
    print("抽奖完成。")
    state["display"].display_results()
    print()
    state["display"].display_fairness_report(employee_list.records)


def show_results(state):
    if not state.get("has_results"):
        print("尚未执行抽奖，请先使用选项5。")
        return
    state["display"].display_results()


def show_fairness(state):
    employee_list = state["employees"]
    if not state.get("has_results") or employee_list is None:
        print("尚未执行抽奖，请先使用选项5。")
        return
    state["display"].display_fairness_report(employee_list.records)


def save_results(state):
    employee_list = state["employees"]
    if not state.get("has_results") or employee_list is None:
        print("尚未执行抽奖，无可保存的结果。")
        return
    path = state["display"].save_report(employee_list.records)
    print(f"结果已保存至：{path}")


def main():
    state = {
        "employees": None,
        "display": ResultDisplay(),
        "engine": LotteryEngine(),
        "has_results": False,
    }
    handlers = {
        "1": import_employees,
        "2": show_statistics,
        "3": preview,
        "4": query,
        "5": configure_and_draw,
        "6": show_results,
        "7": show_fairness,
        "8": save_results,
    }
    try:
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能: ")
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            handler(state)
    except ExitRequested:
        print("已退出程序。")


if __name__ == "__main__":
    main()
