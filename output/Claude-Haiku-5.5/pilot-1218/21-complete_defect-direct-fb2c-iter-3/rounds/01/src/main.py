"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager, department_of  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import WEIGHT_RULE_LABELS, RuleConfig  # noqa: E402


def ask(prompt):
    return input(prompt).strip()


def ask_positive_int(prompt):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
            if value > 0:
                return value
        except ValueError:
            pass
        print("请输入正整数。")


def ask_yes_no(prompt):
    while True:
        text = ask(prompt).lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------ main loop
    def run(self):
        print("=" * 50)
        print("程庆道区1号抽奖系统")
        print("=" * 50)
        while True:
            print("\n主菜单:")
            print("  1. 导入员工名单")
            print("  2. 查看员工统计信息")
            print("  3. 预览员工记录 / 按编号查询")
            print("  4. 配置奖项并开始抽奖")
            print("  5. 查看抽奖结果")
            print("  6. 查看公平性报告")
            print("  7. 保存抽奖结果与公平性报告")
            print("  0. 退出")
            choice = ask("请选择: ")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.manager.print_statistics()
            elif choice == "3":
                self.preview_menu()
            elif choice == "4":
                self.configure_and_draw()
            elif choice == "5":
                self.view_results()
            elif choice == "6":
                self.view_fairness()
            elif choice == "7":
                self.save_outputs()
            elif choice == "0":
                print("已退出系统。")
                break
            else:
                print("无效的选项，请重新选择。")

    # ------------------------------------------------------ employee module
    def import_employees(self):
        path = ask("请输入员工名单文件路径（CSV/文本）: ")
        try:
            self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {len(self.manager.employees)} 条记录。")
        self.manager.print_statistics()

    def preview_menu(self):
        print("  a. 按司龄降序预览前10条")
        print("  b. 按司龄升序预览前10条")
        print("  c. 按员工编号查询")
        choice = ask("请选择: ").lower()
        if choice == "a":
            self.manager.preview(descending=True)
        elif choice == "b":
            self.manager.preview(descending=False)
        elif choice == "c":
            employee_id = ask("请输入员工编号: ")
            emp = self.manager.find_by_id(employee_id)
            if emp is None:
                print("未找到该员工编号对应的员工。")
            else:
                print(
                    f"姓名: {emp['name']} | 员工编号: {emp['employee_id']} | "
                    f"部门: {department_of(emp['employee_id'])} | 积分: {emp['score']} | "
                    f"司龄(月): {emp['tenure']}"
                )
        else:
            print("无效的选项。")

    # ------------------------------------------------------- rules module
    def configure_and_draw(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        while True:
            self._show_prizes()
            print("  1. 添加奖项")
            print("  2. 调整奖项顺序")
            print("  3. 删除奖项")
            print("  4. 完成配置并进入抽奖")
            print("  0. 返回主菜单")
            choice = ask("请选择: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._reorder_prizes()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                if not self.rules.prizes:
                    print("请至少添加一个奖项。")
                    continue
                self._show_rule_summary()
                if ask_yes_no("确认以上配置并开始抽奖？(y/n): "):
                    self._perform_draw()
                    return
            elif choice == "0":
                return
            else:
                print("无效的选项。")

    def _show_prizes(self):
        prizes = self.rules.prizes
        print("\n当前奖项列表:")
        if not prizes:
            print("  （暂无奖项）")
        for index, prize in enumerate(prizes, start=1):
            duplicate_text = "允许重复" if prize["allow_duplicate"] else "不允许重复"
            print(
                f"  {index}. {prize['name']} | 名额 {prize['quantity']} | "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]} | {duplicate_text}"
            )

    def _add_prize(self):
        name = ask("奖项名称: ")
        quantity = ask_positive_int("名额数量（正整数）: ")
        print("加权规则: 1. 均匀加权  2. 积分加权  3. 司龄加权")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        weight_rule = None
        while weight_rule is None:
            weight_rule = rule_map.get(ask("请选择加权规则 (1-3): "))
            if weight_rule is None:
                print("请输入 1、2 或 3。")
        allow_duplicate = ask_yes_no("是否允许重复中奖？(y/n): ")
        try:
            self.rules.add_prize(name, quantity, weight_rule, allow_duplicate)
            print("奖项添加成功。")
        except ValueError as exc:
            print(f"错误：{exc}")

    def _reorder_prizes(self):
        prizes = self.rules.prizes
        if len(prizes) < 2:
            print("奖项数量不足，无法调整顺序。")
            return
        number = ask_positive_int("请输入要调整的奖项序号: ") - 1
        direction = ask("移动方向 (u: 上移 / d: 下移): ").lower()
        offset = -1 if direction == "u" else 1 if direction == "d" else 0
        if offset == 0 or not self.rules.move_prize(number, offset):
            print("调整失败：序号或方向无效。")
        else:
            print("顺序已调整。")

    def _remove_prize(self):
        if not self.rules.prizes:
            print("暂无可删除的奖项。")
            return
        number = ask_positive_int("请输入要删除的奖项序号: ") - 1
        if self.rules.remove_prize(number):
            print("奖项已删除。")
        else:
            print("删除失败：序号无效。")

    def _show_rule_summary(self):
        print("\n抽奖规则摘要:")
        for line in self.rules.summary_lines():
            print(line)
        if self.rules.has_repeat_risk():
            print("提醒：存在允许重复中奖的奖项，同一员工可能在多个奖项中中奖（存在重复中奖风险）。")
        else:
            print("所有奖项均不允许重复中奖，每位员工最多中奖一次。")

    # -------------------------------------------------------- draw module
    def _perform_draw(self):
        employees = self.manager.employees
        try:
            self.results = self.engine.execute_lottery(employees, self.rules.to_engine_prizes())
        except ValueError as exc:
            print(f"抽奖失败：{exc}")
            self.results = None
            return
        self.display.set_results(self.results)
        print("\n抽奖完成，结果如下：")
        self.display.display_results()
        print()
        self.display.display_fairness_report(employees)

    # ------------------------------------------------------- results module
    def view_results(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_outputs(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        try:
            results_path = self.display.save_results()
            report_path = self.display.save_report(self.manager.employees)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"抽奖结果已保存至: {results_path}")
        print(f"公平性报告已保存至: {report_path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断。")


if __name__ == "__main__":
    main()
