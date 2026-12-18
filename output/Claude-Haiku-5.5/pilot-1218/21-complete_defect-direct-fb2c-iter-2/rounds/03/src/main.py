"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator, WEIGHT_RULES, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

MENU_TEXT = """
==========================================
 成都青羊区一区抽奖系统 / Lottery System
==========================================
 1. 导入员工名单
 2. 查看统计信息
 3. 预览员工名单（按工龄排序）
 4. 按工号查询员工
 5. 配置奖项规则
 6. 调整奖项顺序
 7. 开始抽奖
 8. 查看抽奖结果
 9. 查看公平性报告
10. 保存抽奖结果与报告
 0. 退出
=========================================="""


class LotterySystem:
    """Interactive controller tying the modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.drawn = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_int(self, prompt):
        text = self._ask(prompt)
        try:
            return int(text)
        except ValueError:
            return None

    # ------------------------------------------------------------------
    # Menu actions
    # ------------------------------------------------------------------
    def import_employees(self):
        path = self._ask("请输入员工名单文件路径（CSV/文本，字段：姓名,工号,参与积分,工龄）：")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {count} 名员工。")
        self.employee_manager.print_statistics()

    def show_statistics(self):
        self.employee_manager.print_statistics()

    def preview(self):
        choice = self._ask("排序方式：1. 工龄升序  2. 工龄降序 请选择：")
        if choice not in ("1", "2"):
            print("无效选择。")
            return
        self.employee_manager.print_preview(descending=(choice == "2"))

    def query(self):
        employee_id = self._ask("请输入要查询的工号：")
        record = self.employee_manager.query_by_id(employee_id)
        if record is None:
            print("未找到该工号对应的员工。")
            return
        print(
            f"姓名: {record['name']} | 工号: {record['employee_id']} | "
            f"参与积分: {record['score']} | 工龄: {record['tenure']}个月"
        )

    def configure_prizes(self):
        while True:
            self.rules.print_summary()
            print("1. 添加奖项  2. 删除奖项  3. 完成配置")
            choice = self._ask("请选择：")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                if self.rules.prize_count() == 0:
                    print("请至少配置一个奖项。")
                    continue
                return
            else:
                print("无效选项。")

    def _add_prize(self):
        if self.rules.prize_count() >= RuleConfigurator.MAX_PRIZES:
            print(f"最多只能设置{RuleConfigurator.MAX_PRIZES}个奖项。")
            return
        name = self._ask("奖项名称：")
        quantity = self._ask_int("奖项数量（正整数）：")
        if quantity is None:
            print("数量必须为正整数。")
            return
        print("权重规则：")
        rule_keys = list(WEIGHT_RULES)
        for index, key in enumerate(rule_keys, start=1):
            print(f"  {index}. {WEIGHT_RULE_LABELS[key]}")
        rule_choice = self._ask("请选择权重规则（1-3）：")
        if rule_choice not in ("1", "2", "3"):
            print("无效的权重规则。")
            return
        weight_rule = rule_keys[int(rule_choice) - 1]
        dup_choice = self._ask("是否允许重复中奖？（y/n）：").lower()
        if dup_choice not in ("y", "n"):
            print("请输入 y 或 n。")
            return
        try:
            self.rules.add_prize(name, quantity, weight_rule, dup_choice == "y")
            print("奖项添加成功。")
        except ValueError as exc:
            print(f"错误：{exc}")

    def _remove_prize(self):
        self.rules.print_summary()
        index = self._ask_int("请输入要删除的奖项序号：")
        if index is None:
            print("无效序号。")
            return
        try:
            removed = self.rules.remove_prize(index - 1)
            print(f"已删除奖项：{removed['name']}")
        except ValueError as exc:
            print(f"错误：{exc}")

    def adjust_order(self):
        if self.rules.prize_count() < 2:
            print("至少需要两个奖项才能调整顺序。")
            return
        self.rules.print_summary()
        source = self._ask_int("请输入要移动的奖项序号：")
        target = self._ask_int("请输入移动到的目标序号：")
        if source is None or target is None:
            print("无效序号。")
            return
        try:
            self.rules.move_prize(source - 1, target - 1)
            print("奖项顺序已更新。")
        except ValueError as exc:
            print(f"错误：{exc}")

    def run_draw(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单。")
            return
        if self.rules.prize_count() == 0:
            print("请先配置奖项规则。")
            return

        self.rules.print_summary()
        confirm = self._ask("确认开始抽奖？（y/n）：").lower()
        if confirm != "y":
            print("已取消抽奖。")
            return

        employees = self.employee_manager.get_employees()
        prizes = self.rules.get_prizes()
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.drawn = True

        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if not self.drawn:
            print("尚未进行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.drawn:
            print("尚未进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.get_employees())

    def save_results(self):
        if not self.drawn:
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employee_manager.get_employees())
        print(f"结果与公平性报告已保存至：{path}")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_prizes,
            "6": self.adjust_order,
            "7": self.run_draw,
            "8": self.view_results,
            "9": self.view_fairness,
            "10": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("请选择操作：")
            if choice == "0":
                print("感谢使用，再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新输入。")
                continue
            action()


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
