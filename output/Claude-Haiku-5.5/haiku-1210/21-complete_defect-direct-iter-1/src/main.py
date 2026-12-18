"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU = """
========== 诚城区一区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单（按工龄排序前10条）
4. 按工号查询员工
5. 配置抽奖规则
6. 调整奖项顺序
7. 执行抽奖
8. 查看抽奖结果
9. 查看公平性报告
10. 保存结果与报告（TXT）
0. 退出
========================================"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive console application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    @staticmethod
    def _print_employees(rows):
        if not rows:
            print("没有可显示的记录。")
            return
        print(f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<10}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"{index:<6}{employee['name']:<12}{employee['employee_id']:<12}"
                f"{employee['employee_id'][:2]:<6}{employee['score']:<8}{employee['tenure']:<10}"
            )

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单（功能 1）。")
            return False
        return True

    def _require_results(self):
        if not self.results:
            print("尚无抽奖结果，请先执行抽奖（功能 7）。")
            return False
        return True

    # ------------------------------------------------------------------
    # Features
    # ------------------------------------------------------------------
    def import_employees(self):
        path = self._ask("请输入名单文件路径（CSV/TXT）: ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {count} 人。")
        self.employee_manager.print_statistics()
        self.results = None
        self.display.set_results({})

    def show_statistics(self):
        if self._require_employees():
            self.employee_manager.print_statistics()

    def preview(self):
        if not self._require_employees():
            return
        choice = self._ask("排序方式：1-工龄降序  2-工龄升序 (默认1): ")
        order = "asc" if choice == "2" else "desc"
        self._print_employees(self.employee_manager.preview(order=order, limit=10))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = self._ask("请输入工号: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号对应的员工。")
            return
        self._print_employees([employee])

    def configure_rules(self):
        while True:
            if len(self.rule_config.prizes) >= 5:
                print("已达到最大奖项数量（5个）。")
                break
            name = self._ask("奖项名称: ")
            quantity_text = self._ask("奖项数量（正整数）: ")
            print("权重规则：1-均匀加权  2-积分加权  3-工龄加权")
            weight_choice = self._ask("请选择权重规则 (1/2/3): ")
            dup_text = self._ask("是否允许重复中奖？(y/n): ").lower()
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("配置失败：奖项数量必须为正整数。")
                continue
            if weight_choice not in WEIGHT_CHOICES:
                print("配置失败：请选择有效的权重规则。")
                continue
            if dup_text not in ("y", "n"):
                print("配置失败：请输入 y 或 n。")
                continue
            try:
                self.rule_config.add_prize(
                    name, quantity, WEIGHT_CHOICES[weight_choice], dup_text == "y"
                )
                print("奖项添加成功。")
            except RuleConfigError as exc:
                print(f"配置失败：{exc}")
                continue
            more = self._ask("是否继续添加奖项？(y/n): ").lower()
            if more != "y":
                break
        print(self.rule_config.summary_text())

    def adjust_order(self):
        if self.rule_config.is_empty():
            print("尚未配置任何奖项。")
            return
        self._print_prizes()
        index_text = self._ask("请输入要调整的奖项序号: ")
        direction = self._ask("移动方向：u-上移  d-下移: ").lower()
        try:
            index = int(index_text) - 1
            if direction == "u":
                self.rule_config.move_prize(index, -1)
            elif direction == "d":
                self.rule_config.move_prize(index, 1)
            else:
                print("无效的移动方向。")
                return
        except (ValueError, RuleConfigError) as exc:
            print(f"调整失败：{exc}")
            return
        self._print_prizes()

    def _print_prizes(self):
        for index, prize in enumerate(self.rule_config.prizes, start=1):
            print(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复: {'是' if prize['allow_duplicate'] else '否'}"
            )

    def run_draw(self):
        if not self._require_employees():
            return
        if self.rule_config.is_empty():
            print("请先配置抽奖规则（功能 5）。")
            return
        print(self.rule_config.summary_text())
        confirm = self._ask("确认开始抽奖？(y/n): ").lower()
        if confirm != "y":
            print("已取消抽奖。")
            return
        results = self.engine.execute_lottery(
            self.employee_manager.employees, self.rule_config.prizes
        )
        self.results = results
        self.display.set_results(results)
        print("抽奖完成。")
        for warning in self.engine.warnings:
            print(f"提示：{warning}")

    def view_results(self):
        if self._require_results():
            self.display.display_results()

    def view_fairness(self):
        if self._require_employees() and self._require_results():
            self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if self._require_employees() and self._require_results():
            path = self.display.save_report(self.employee_manager.employees)
            print(f"结果与报告已保存至：{path}")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.adjust_order,
            "7": self.run_draw,
            "8": self.view_results,
            "9": self.view_fairness,
            "10": self.save_results,
        }
        while True:
            print(MENU)
            choice = self._ask("请选择功能: ")
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新选择。")
                continue
            handler()


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
