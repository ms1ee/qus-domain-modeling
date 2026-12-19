"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

MENU = """
========== 诚心青岛一区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计
3. 预览员工（按工龄排序前10）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存抽奖结果与报告(TXT)
0. 退出
"""

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_outputs,
        }
        while True:
            print(MENU)
            try:
                choice = input("请输入选项: ").strip()
                if choice == "0":
                    print("感谢使用，再见！")
                    break
                action = actions.get(choice)
                if action is None:
                    print("无效选项，请重新输入。")
                    continue
                action()
            except (KeyboardInterrupt, EOFError):
                print("\n程序已退出。")
                break
            except Exception as exc:  # keep the menu alive on unexpected errors
                print(f"操作失败: {exc}")

    # ------------------------------------------------------ employee actions
    def import_employees(self):
        path = input("请输入名单文件路径(CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except (EmployeeImportError, FileNotFoundError, ValueError) as exc:
            print(f"导入失败: {exc}")
            return
        self.has_results = False
        print(f"成功导入 {count} 名员工。")
        print(self.manager.format_statistics())

    def _require_employees(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return False
        return True

    def show_statistics(self):
        if self._require_employees():
            print(self.manager.format_statistics())

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("排序方式 (1=工龄升序, 2=工龄降序): ").strip()
        if order not in ("1", "2"):
            print("无效排序方式。")
            return
        rows = self.manager.preview(descending=(order == "2"))
        self._print_employee_rows(rows)

    def query_employee(self):
        if not self._require_employees():
            return
        emp_id = input("请输入工号: ").strip()
        emp = self.manager.query_by_id(emp_id)
        if emp is None:
            print(f"未找到工号为“{emp_id}”的员工。")
            return
        self._print_employee_rows([emp])

    @staticmethod
    def _print_employee_rows(rows):
        print(f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Points':<8}{'Tenure(m)':<10}")
        for i, emp in enumerate(rows, start=1):
            print(f"{i:<5}{emp['name']:<12}{emp['employee_id']:<14}{emp['score']:<8}{emp['tenure']:<10}")

    # ------------------------------------------------------- draw actions
    def configure_and_draw(self):
        if not self._require_employees():
            return
        self.rules = RuleConfig()
        while True:
            print(self.rules.summary_text())
            print("1. 添加奖项  2. 删除奖项  3. 调整抽奖顺序  4. 完成配置")
            choice = input("请输入选项: ").strip()
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                self._remove_prize_interactive()
            elif choice == "3":
                self._reorder_prizes_interactive()
            elif choice == "4":
                if not self.rules.prizes:
                    print("至少需要配置一个奖项。")
                    continue
                break
            else:
                print("无效选项。")

        warnings = self.rules.repeat_risk_warnings(len(self.manager.employees))
        print(self.rules.summary_text())
        if warnings:
            print("重复中奖风险提示:")
            for warning in warnings:
                print(f"  - {warning}")
        else:
            print("重复中奖风险: 无")

        if input("确认开始抽奖? (y/n): ").strip().lower() != "y":
            print("已取消抽奖。")
            return

        results = self.engine.execute_lottery(self.manager.employees, self.rules.to_engine_prizes())
        self.display.set_results(results)
        self.has_results = True
        print("抽奖完成！")
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def _add_prize_interactive(self):
        name = input("奖项名称: ").strip()
        quantity_text = input("奖项数量(正整数): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("数量必须为正整数。")
            return
        print("权重规则: 1=均匀加权(每人概率相同)  2=积分加权(概率正比于参与积分)  3=工龄加权(概率正比于工龄)")
        weight_choice = input("请选择权重规则 (1/2/3): ").strip()
        if weight_choice not in WEIGHT_CHOICES:
            print("无效的权重规则选择。")
            return
        dup_text = input("是否允许重复中奖? (y/n): ").strip().lower()
        if dup_text not in ("y", "n"):
            print("请输入 y 或 n。")
            return
        try:
            prize = self.rules.add_prize(name, quantity, WEIGHT_CHOICES[weight_choice], dup_text == "y")
            print(f"已添加奖项: {prize['name']}")
        except RuleConfigError as exc:
            print(f"添加失败: {exc}")

    def _remove_prize_interactive(self):
        text = input("请输入要删除的奖项序号: ").strip()
        try:
            index = int(text) - 1
            removed = self.rules.remove_prize(index)
            print(f"已删除奖项: {removed['name']}")
        except (ValueError, RuleConfigError) as exc:
            print(f"删除失败: {exc}")

    def _reorder_prizes_interactive(self):
        count = len(self.rules.prizes)
        text = input(f"请输入新的抽奖顺序(1-{count}，以空格分隔，如 {' '.join(str(i) for i in range(1, count + 1))}): ").strip()
        try:
            order = [int(part) - 1 for part in text.split()]
            self.rules.reorder(order)
            print("抽奖顺序已更新。")
        except (ValueError, RuleConfigError) as exc:
            print(f"调整失败: {exc}")

    # ----------------------------------------------------- result actions
    def view_results(self):
        if not self.has_results:
            print("暂无抽奖结果，请先完成一次抽奖。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.has_results:
            print("暂无抽奖结果，请先完成一次抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_outputs(self):
        if not self.has_results:
            print("暂无抽奖结果，无法保存。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"抽奖结果与公平性报告已保存至: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
