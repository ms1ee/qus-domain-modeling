"""Entry point: interactive command-line interface of the lottery system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_list import EmployeeList, EmployeeImportError, department_code  # noqa: E402
from modules.lottery_rule import (  # noqa: E402
    LotteryRule,
    LotteryRuleError,
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    WEIGHT_RULE_DESCRIPTIONS,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
==============================================
        承青道区一号抽奖系统 / Lottery
==============================================
1. 导入员工名单
2. 查看统计信息
3. 预览 / 查询员工
4. 配置抽奖规则并开始抽奖
5. 查看抽奖结果及公平性报告
6. 保存抽奖结果与公平性报告
0. 退出
"""


class LotteryApp:
    """Coordinates the employee list, rule configuration, draw and result modules."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.draw_done = False

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("请输入正整数。")
                continue
            if value > 0:
                return value
            print("请输入正整数。")

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        while True:
            print(MENU)
            choice = self._ask("请选择操作: ")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview_employees()
            elif choice == "4":
                self.configure_and_draw()
            elif choice == "5":
                self.view_results()
            elif choice == "6":
                self.save_results()
            elif choice == "0":
                print("感谢使用，再见！")
                return
            else:
                print("无效选项，请重新选择。")

    # ----- employee list -------------------------------------------------
    def import_employees(self) -> None:
        path = self._ask("请输入员工名单文件路径（CSV/TXT）: ")
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"导入成功，共导入 {count} 人。")
        self.show_statistics()

    def show_statistics(self) -> None:
        if not self.employee_list.employees:
            print("尚未导入员工名单。")
            return
        print(f"员工总人数：{self.employee_list.total_count}")
        print("部门人数及占比（部门取员工编号前两位）：")
        for item in self.employee_list.department_statistics():
            print(f"  部门 {item['code']}：{item['headcount']} 人，占比 {item['ratio'] * 100:.2f}%")
        points = self.employee_list.points_statistics()
        print("参与积分分布：")
        print(f"  最大值：{points['max']}")
        print(f"  最小值：{points['min']}")
        print(f"  平均值：{points['average']:.2f}")

    def _print_employee_table(self, rows) -> None:
        print(f"{'No.':<5}{'姓名':<12}{'员工编号':<12}{'部门':<6}{'积分':<8}{'在职月数':<8}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"{index:<5}{employee['name']:<12}{employee['employee_id']:<12}"
                f"{department_code(employee['employee_id']):<6}"
                f"{employee['score']:<8}{employee['tenure']:<8}"
            )

    def preview_employees(self) -> None:
        if not self.employee_list.employees:
            print("尚未导入员工名单。")
            return
        print("1. 按在职月数升序预览前10条")
        print("2. 按在职月数降序预览前10条")
        order = self._ask("请选择排序方式: ")
        if order not in ("1", "2"):
            print("无效选项。")
            return
        rows = self.employee_list.preview_by_tenure(descending=(order == "2"), limit=10)
        self._print_employee_table(rows)
        while True:
            employee_id = self._ask("输入员工编号查询（回车返回）: ")
            if not employee_id:
                return
            employee = self.employee_list.find_by_id(employee_id)
            if employee is None:
                print("未找到该员工编号。")
            else:
                self._print_employee_table([employee])

    # ----- rule configuration and draw ------------------------------------
    def _print_weight_options(self) -> None:
        print("权重规则说明：")
        for key in ("equal", "score", "tenure"):
            number = {"equal": 1, "score": 2, "tenure": 3}[key]
            print(f"  {number}. {WEIGHT_RULE_LABELS[key]}：{WEIGHT_RULE_DESCRIPTIONS[key]}")

    def _input_prize(self) -> bool:
        name = self._ask("奖项名称（需唯一）: ")
        quantity = self._ask_positive_int("奖项数量（正整数）: ")
        self._print_weight_options()
        choice_map = {"1": "equal", "2": "score", "3": "tenure"}
        weight_rule = None
        while weight_rule is None:
            choice = self._ask("请选择权重规则（1/2/3）: ")
            weight_rule = choice_map.get(choice)
            if weight_rule is None:
                print("请输入 1、2 或 3。")
        allow_duplicate = self._ask_yes_no("是否允许重复中奖? (y/n): ")
        try:
            self.rule.add_prize(name, quantity, weight_rule, allow_duplicate)
        except LotteryRuleError as exc:
            print(exc)
            return False
        print("奖项已添加。")
        return True

    def _reorder_prizes(self) -> None:
        if self.rule.total_prizes < 2:
            return
        if not self._ask_yes_no("是否调整奖项抽取顺序? (y/n): "):
            return
        while True:
            print("当前抽取顺序：")
            for line in self.rule.summary_lines()[1:]:
                if line.startswith("  "):
                    print(line)
            text = self._ask("输入要移动的奖项序号和目标序号（如 2 1），回车结束: ")
            if not text:
                return
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("格式错误，请输入两个序号，例如：2 1")
                continue
            try:
                self.rule.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except LotteryRuleError as exc:
                print(exc)

    def configure_and_draw(self) -> None:
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return

        self.rule = LotteryRule()
        print(f"请配置奖项（最多 {MAX_PRIZES} 个）。")
        while self.rule.total_prizes < MAX_PRIZES:
            if self.rule.total_prizes > 0 and not self._ask_yes_no("是否继续添加奖项? (y/n): "):
                break
            self._input_prize()
        if self.rule.total_prizes == 0:
            print("未配置任何奖项，已取消抽奖。")
            return

        self._reorder_prizes()

        print("\n========== 抽奖规则摘要 ==========")
        for line in self.rule.summary_lines():
            print(line)
        print("==================================")

        if not self._ask_yes_no("确认以上规则并开始抽奖? (y/n): "):
            print("已取消抽奖。")
            return
        self.rule.confirm()

        print("\n开始抽奖...")
        results = self.engine.execute_lottery(
            self.employee_list.employees,
            self.rule.get_engine_prizes(),
        )
        self.display.set_results(results)
        self.draw_done = True
        print("抽奖完成。可通过菜单 5 查看结果，或通过菜单 6 保存结果。")

    # ----- results -------------------------------------------------------
    def view_results(self) -> None:
        if not self.draw_done:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        self.display.display_results(use_color=True)
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self) -> None:
        if not self.draw_done:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果已保存至：{path}")


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
