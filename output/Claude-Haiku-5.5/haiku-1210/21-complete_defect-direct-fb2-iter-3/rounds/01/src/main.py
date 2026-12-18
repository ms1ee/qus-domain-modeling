"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportValidationError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import (  # noqa: E402
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
    PrizeRuleManager,
)
from utils.file_utils import FileUtils  # noqa: E402


MENU = """
==========================================
 成都青羊区一 抽奖系统 (Lottery System)
==========================================
 1. 导入员工名单
 2. 名单统计信息
 3. 名单预览（工龄前10条）
 4. 按工号查询员工
 5. 配置奖项并执行抽奖
 6. 查看抽奖结果
 7. 查看公平性报告
 8. 保存结果与报告为TXT
 0. 退出
==========================================
"""


class LotterySystem:
    """Interactive console application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_manager = PrizeRuleManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.employees = []
        self.results = None

    # ----------------------------------------------------------- utilities
    @staticmethod
    def _input(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "0"

    @staticmethod
    def _format_row(index, emp):
        return (f"{index:>3}. {emp['name']} | 工号:{emp['employee_id']} | "
                f"部门:{emp['employee_id'][:2]} | 积分:{emp['score']} | "
                f"工龄:{emp['tenure']}个月")

    def _require_employees(self):
        if not self.employees:
            print("尚未导入员工名单，请先执行选项 1。")
            return False
        return True

    # -------------------------------------------------------------- actions
    def import_employees(self):
        path = self._input("请输入名单文件路径 (CSV/TXT): ")
        try:
            self.employees = self.employee_manager.import_file(path)
        except ImportValidationError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {len(self.employees)} 名员工。")

    def show_statistics(self):
        if not self._require_employees():
            return
        stats = self.employee_manager.compute_statistics(self.employees)
        for line in self.employee_manager.format_statistics(stats):
            print(line)

    def preview_employees(self):
        if not self._require_employees():
            return
        choice = self._input("按工龄排序：1 升序 / 2 降序 (默认1): ")
        ascending = choice != "2"
        rows = self.employee_manager.preview(ascending=ascending, employees=self.employees)
        print(f"工龄{'升序' if ascending else '降序'}前{len(rows)}条记录：")
        for i, emp in enumerate(rows, start=1):
            print(self._format_row(i, emp))

    def query_employee(self):
        if not self._require_employees():
            return
        emp_id = self._input("请输入要查询的工号: ")
        emp = self.employee_manager.query_by_id(emp_id, employees=self.employees)
        if emp is None:
            print(f"未找到工号为 {emp_id} 的员工。")
        else:
            print(self._format_row(1, emp))

    def configure_and_draw(self):
        if not self._require_employees():
            return

        self.rule_manager.clear()
        print(f"请添加奖项（最多{MAX_PRIZES}个），直接回车结束添加。")
        while self.rule_manager.count() < MAX_PRIZES:
            name = self._input(f"奖项名称 (第{self.rule_manager.count() + 1}个，回车结束): ")
            if not name:
                break
            quantity_text = self._input("奖项数量 (正整数): ")
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("奖项数量必须为正整数。")
                continue
            print("权重规则：")
            for key, rule in WEIGHT_RULE_CHOICES.items():
                print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
            rule_choice = self._input("请选择权重规则 (1/2/3): ")
            if rule_choice not in WEIGHT_RULE_CHOICES:
                print("权重规则选择无效。")
                continue
            dup_choice = self._input("是否允许重复中奖（中奖者可参与后续奖项）？(y/n): ").lower()
            if dup_choice not in ("y", "n", "yes", "no"):
                print("请输入 y 或 n。")
                continue
            try:
                self.rule_manager.add_prize(
                    name,
                    quantity,
                    WEIGHT_RULE_CHOICES[rule_choice],
                    dup_choice in ("y", "yes"),
                )
                print("奖项添加成功。")
            except ValueError as exc:
                print(f"添加失败：{exc}")

        if self.rule_manager.count() == 0:
            print("未配置任何奖项，已取消抽奖。")
            return

        self._adjust_prize_order()

        print(self.rule_manager.summary_text())
        if self.rule_manager.has_repeat_risk():
            print("注意：存在重复中奖风险，请确认后继续。")
        confirm = self._input("确认开始抽奖？(y/n): ").lower()
        if confirm not in ("y", "yes"):
            print("已取消抽奖。")
            return

        prizes = self.rule_manager.get_prizes()
        self.results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(self.results)
        print("抽奖完成。")

    def _adjust_prize_order(self):
        prizes = self.rule_manager.get_prizes()
        if len(prizes) < 2:
            return
        print("当前奖项抽取顺序：")
        for i, p in enumerate(prizes, start=1):
            print(f"  {i}. {p['name']}")
        choice = self._input("是否调整顺序？输入新顺序（如 2,1,3），回车跳过: ")
        if not choice:
            return
        try:
            new_order = [int(x.strip()) - 1 for x in choice.split(",")]
            self.rule_manager.reorder(new_order)
            print("顺序已更新。")
        except ValueError as exc:
            print(f"调整失败：{exc}")

    def view_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果与报告已保存至：{path}")

    # ----------------------------------------------------------------- loop
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = self._input("请选择操作: ")
            if choice == "0":
                print("再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新输入。")
                continue
            try:
                action()
            except (OSError, ValueError) as exc:
                print(f"操作失败：{exc}")


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
