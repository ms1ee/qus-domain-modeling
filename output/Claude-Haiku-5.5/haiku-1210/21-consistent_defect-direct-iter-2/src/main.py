"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.lottery_config import (  # noqa: E402
    LotteryConfig,
    MAX_PRIZES,
    WEIGHT_CHOICE_MAP,
    WEIGHT_RULE_NAMES,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. 导入员工名单
 2. 查看员工名单统计
 3. 预览 / 查询员工
 4. 配置奖项并开始抽奖
 5. 查看抽奖结果
 6. 查看公平性报告
 7. 保存抽奖结果为TXT文件
 0. 退出
=============================================="""

WEIGHT_EXPLANATION = (
    "权重规则说明:\n"
    "  1) 统一权重: 每位员工中奖概率相等\n"
    "  2) 积分权重: 中奖概率与参与积分成反比 (权重 = (1/积分) / 总和)\n"
    "  3) 工龄权重: 中奖概率与在职月数成正比 (权重 = 工龄 / 总工龄)"
)


def ask(prompt: str) -> str:
    """Read a line from standard input, exiting cleanly on EOF or Ctrl+C."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def ask_yes_no(prompt: str) -> bool:
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n")


def ask_positive_int(prompt: str) -> int:
    """Ask for a positive integer until a valid value is given."""
    while True:
        raw = ask(prompt)
        if raw.isdigit() and int(raw) > 0:
            return int(raw)
        print("请输入正整数")


def ask_weight_rule() -> str:
    """Ask the user to choose a weight rule and return its internal key."""
    print(WEIGHT_EXPLANATION)
    while True:
        choice = ask("请选择权重规则 (1/2/3): ")
        if choice in WEIGHT_CHOICE_MAP:
            return WEIGHT_CHOICE_MAP[choice]
        print("无效选择，请输入 1、2 或 3")


class LotteryApp:
    """Interactive menu-driven application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None
        self.draw_employees = None

    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.view_fairness_report,
            "7": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("请选择操作: ")
            if choice == "0":
                print("感谢使用，再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新选择")
                continue
            action()

    def import_employees(self):
        path = ask("请输入员工名单文件路径 (CSV/TXT): ")
        if not path:
            print("未输入文件路径")
            return
        try:
            count = self.employee_manager.import_from_file(path)
        except EmployeeImportError as error:
            print(f"导入失败，已终止导入: {error}")
            return
        print(f"导入成功，共 {count} 人")
        print(self.employee_manager.format_statistics())

    def show_statistics(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单")
            return
        print(self.employee_manager.format_statistics())

    def preview_employees(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单")
            return
        descending = ask_yes_no("按工龄降序预览前10条? (否则为升序)")
        records = self.employee_manager.preview(descending=descending)
        title = "工龄降序预览(前10条)" if descending else "工龄升序预览(前10条)"
        print(self.employee_manager.format_records(records, title=title))
        while True:
            employee_id = ask("输入员工编号进行精确查询 (直接回车返回): ")
            if not employee_id:
                break
            record = self.employee_manager.query_by_id(employee_id)
            if record is None:
                print("未找到该员工编号")
            else:
                print(self.employee_manager.format_records([record], title="查询结果"))

    def configure_and_draw(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单")
            return

        self.config = LotteryConfig()
        print(f"开始配置奖项 (最多 {MAX_PRIZES} 个)")
        while len(self.config.prizes) < MAX_PRIZES:
            if self.config.prizes and not ask_yes_no("是否继续添加奖项?"):
                break
            self._add_prize_interactive()

        if not self.config.prizes:
            print("未配置任何奖项，已取消抽奖")
            return

        print(self.config.summary_text())
        if self.config.has_duplicate_risk():
            print("警告: 存在重复中奖风险，部分员工可能获得多个奖项。")

        if ask_yes_no("是否调整奖项抽取顺序?"):
            self._reorder_prizes()
            print(self.config.summary_text())

        if not ask_yes_no("确认开始抽奖?"):
            print("已取消抽奖")
            return

        employees = self.employee_manager.employees
        prizes = self.config.get_prizes()
        self.draw_employees = employees
        self.results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(self.results)
        print("抽奖完成，可通过菜单查看结果、公平性报告或保存文件。")

    def _add_prize_interactive(self):
        name = ask("请输入奖项名称 (需唯一): ")
        quantity = ask_positive_int("请输入奖项数量 (正整数): ")
        weight_rule = ask_weight_rule()
        allow_duplicate = ask_yes_no("是否允许重复中奖?")
        try:
            prize = self.config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except ValueError as error:
            print(f"添加失败: {error}")
            return
        print(
            f"已添加奖项: {prize['name']} (数量 {prize['quantity']}, "
            f"{WEIGHT_RULE_NAMES[prize['weight_rule']]})"
        )

    def _reorder_prizes(self):
        raw = ask("请输入新的奖项顺序 (如: 2 1 3): ")
        try:
            order = [int(token) - 1 for token in raw.replace(",", " ").split()]
            self.config.reorder(order)
            print("奖项顺序已调整")
        except ValueError as error:
            print(f"调整失败: {error}")

    def view_results(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖")
            return
        self.display.display_fairness_report(self.draw_employees or [])

    def save_results(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖")
            return
        path = self.display.save_report(self.draw_employees or [])
        print(f"结果已保存至: {path}")


def main():
    app = LotteryApp()
    app.run()


if __name__ == "__main__":
    main()
