"""Entry point: interactive command-line interface for the lottery system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_list import EmployeeList, EmployeeImportError  # noqa: E402
from modules.lottery_config import (  # noqa: E402
    LotteryConfig,
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
==== 成都市青白江区一区抽奖系统 ====
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单 / 按工号查询
4. 配置抽奖规则并开始抽奖
5. 查看抽奖结果
6. 查看公平性报告
7. 保存抽奖结果为TXT文件
0. 退出
"""


class LotteryApp:
    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "0"

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt + " (y/n): ").lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _require_employees(self):
        if not self.employee_list.is_loaded():
            print("请先导入员工名单（菜单选项 1）。")
            return False
        return True

    # ---------------------------------------------------------------- actions
    def import_employees(self):
        path = self._ask("请输入员工名单文件路径（CSV/文本）: ")
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"导入成功，共 {count} 条记录。")
        self.show_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        for line in self.employee_list.format_summary():
            print(line)

    def preview_and_query(self):
        if not self._require_employees():
            return
        order = self._ask("预览排序方式：1. 工龄升序  2. 工龄降序 (默认 1): ")
        ascending = order != "2"
        print("前 10 条记录（按工龄{}）：".format("升序" if ascending else "降序"))
        print(f"{'姓名':<12}{'工号':<12}{'积分':>8}{'工龄(月)':>10}")
        for employee in self.employee_list.preview(ascending=ascending):
            print(
                f"{employee['name']:<12}{employee['employee_id']:<12}"
                f"{employee['score']:>8}{employee['tenure']:>10}"
            )

        employee_id = self._ask("请输入要查询的工号（直接回车跳过）: ")
        if employee_id:
            employee = self.employee_list.query_by_id(employee_id)
            if employee is None:
                print(f"未找到工号为 {employee_id} 的员工。")
            else:
                print(
                    f"姓名：{employee['name']} | 工号：{employee['employee_id']} | "
                    f"部门：{EmployeeList.department_of(employee['employee_id'])} | "
                    f"积分：{employee['score']} | 工龄：{employee['tenure']} 个月"
                )

    def _input_prize(self, config):
        name = self._ask("奖项名称: ")
        while True:
            quantity_text = self._ask("奖项数量（正整数）: ")
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("数量必须为整数。")
                continue
            if quantity <= 0:
                print("数量必须为正整数。")
                continue
            break

        print("权重规则：1. 均匀加权  2. 积分加权  3. 工龄加权")
        rule = None
        while rule is None:
            choice = self._ask("请选择权重规则 (1/2/3): ")
            rule = WEIGHT_RULE_CHOICES.get(choice)
            if rule is None:
                print("无效选择，请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no("是否允许重复中奖")
        config.add_prize(name, quantity, rule, allow_duplicate)

    def _adjust_order(self, config):
        while config.total_prizes > 1:
            print("当前奖项顺序：")
            for index, prize in enumerate(config.prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = self._ask("调整顺序：输入“原序号 新序号”（如 2 1），直接回车跳过: ")
            if not text:
                return
            parts = text.split()
            try:
                if len(parts) != 2:
                    raise ValueError("格式错误")
                source, target = int(parts[0]) - 1, int(parts[1]) - 1
                config.move_prize(source, target)
            except ValueError as exc:
                print(f"调整失败：{exc if str(exc) != '格式错误' else '请按“原序号 新序号”格式输入。'}")

    def configure_and_draw(self):
        if not self._require_employees():
            return

        config = LotteryConfig()
        while config.total_prizes < MAX_PRIZES:
            if not self._ask_yes_no("是否添加一个奖项"):
                break
            try:
                self._input_prize(config)
            except ValueError as exc:
                print(f"添加失败：{exc}")

        if config.total_prizes == 0:
            print("未配置任何奖项，已取消抽奖。")
            return

        self._adjust_order(config)

        print("\n==== 抽奖规则摘要 ====")
        for line in config.summary_lines():
            print(line)

        if not self._ask_yes_no("\n确认开始抽奖"):
            print("已取消抽奖。")
            return

        config.confirm()
        print()
        self.results = self.engine.execute_lottery(
            self.employee_list.employees, config.as_engine_prizes()
        )
        self.display.set_results(self.results)
        print("\n抽奖完成。")

    def view_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖（菜单选项 4）。")
            return
        self.display.display_results()

    def view_fairness(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖（菜单选项 4）。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖（菜单选项 4）。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果已保存至：{path}")

    # ------------------------------------------------------------------- loop
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_and_query,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.view_fairness,
            "7": self.save_results,
        }
        while True:
            print(MENU)
            choice = self._ask("请选择操作: ")
            if choice == "0":
                print("再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选择，请重新输入。")
                continue
            action()


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
