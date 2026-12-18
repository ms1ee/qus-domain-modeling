"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator, ask_yes_no  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
==============================================
   Cheng Qingdao District 1 Lottery System
==============================================
1. 导入员工名单 (Import employee list)
2. 查看统计摘要 (Summary statistics)
3. 预览 / 查询员工 (Preview / query employees)
4. 配置奖项并开始抽奖 (Configure prizes and draw)
5. 查看抽奖结果 (View draw results)
6. 查看公平性报告 (View fairness report)
7. 保存结果为TXT (Save results to TXT)
0. 退出 (Exit)
"""


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ----- menu actions -------------------------------------------------
    def import_list(self):
        path = input("请输入员工名单文件路径 (Enter file path): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {count} 条记录。")
        self.show_summary()

    def show_summary(self):
        if not self._require_data():
            return
        stats = self.manager.statistics()
        print("\n----- 统计摘要 (Summary) -----")
        print(f"员工总人数 (Total): {stats['total']}")
        print("部门人数占比 (Department ratio, first 2 digits of ID):")
        for dept, (count, ratio) in sorted(stats["departments"].items()):
            print(f"  部门 {dept}: {count} 人 ({ratio * 100:.2f}%)")
        print("参与积分分布 (Points distribution):")
        print(f"  最大值 (Max): {stats['score_max']}")
        print(f"  最小值 (Min): {stats['score_min']}")
        print(f"  平均值 (Average): {stats['score_avg']:.2f}")

    def preview_or_query(self):
        if not self._require_data():
            return
        print("1. 按任职月数升序预览前10条 (Preview ascending)")
        print("2. 按任职月数降序预览前10条 (Preview descending)")
        print("3. 按工号精确查询 (Query by employee ID)")
        choice = input("请选择 (Select): ").strip()
        if choice in ("1", "2"):
            order = "asc" if choice == "1" else "desc"
            rows = self.manager.preview(order)
            self._print_employee_rows(rows)
        elif choice == "3":
            eid = input("请输入工号 (Employee ID): ").strip()
            emp = self.manager.query_by_id(eid)
            if emp is None:
                print("未找到该工号的员工。")
            else:
                self._print_employee_rows([emp])
        else:
            print("无效选择。")

    def configure_and_draw(self):
        if not self._require_data():
            return
        self.configurator.clear()
        if not self.configurator.configure():
            print("未配置任何奖项，返回主菜单。")
            return
        self.configurator.reorder()

        print("\n----- 规则摘要 (Rule summary) -----")
        for line in self.configurator.summary_lines():
            print(line)
        if self.configurator.duplicate_risk():
            print("提示：存在允许重复中奖的奖项，同一员工可能在多个奖项中中奖。")

        if not ask_yes_no("确认开始抽奖？(Confirm draw?)", default=False):
            print("已取消抽奖。")
            return

        employees = self.manager.employees
        results = self.engine.execute_lottery(employees, self.configurator.to_engine_prizes())
        self.display.set_results(results)
        print("\n抽奖完成 (Draw completed).")
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if not self.display.has_results():
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self._require_data():
            return
        if not self.display.has_results():
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.display.has_results():
            print("尚无抽奖结果，无法保存。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"结果已保存至 (Saved to): {path}")

    # ----- helpers ------------------------------------------------------
    def _require_data(self):
        if not self.manager.has_data():
            print("请先导入员工名单。(Please import the employee list first.)")
            return False
        return True

    @staticmethod
    def _print_employee_rows(rows):
        for i, e in enumerate(rows, 1):
            dept = e["employee_id"][:2]
            print(
                f"{i}. 姓名={e['name']} | 工号={e['employee_id']} | 部门={dept} | "
                f"积分={e['score']} | 任职月数={e['tenure']}"
            )

    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview_or_query,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.view_fairness,
            "7": self.save_results,
        }
        while True:
            print(MENU)
            try:
                choice = input("请选择 (Select): ").strip()
            except EOFError:
                print()
                break
            if choice == "0":
                print("再见！(Goodbye!)")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选择，请重试。")
                continue
            try:
                action()
            except KeyboardInterrupt:
                print("\n操作已中断。")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
