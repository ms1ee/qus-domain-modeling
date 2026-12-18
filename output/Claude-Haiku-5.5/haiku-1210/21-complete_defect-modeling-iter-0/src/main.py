"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_manager import (
    EmployeeImportError,
    EmployeeManager,
    get_department_code,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import MAX_PRIZES, RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS
from utils.table_formatter import format_table


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotterySystemApp:
    """Interactive console application wiring all modules together."""

    def __init__(self) -> None:
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def ask(prompt: str) -> str:
        return input(prompt).strip()

    def ask_int(self, prompt: str, minimum: int = 1) -> int:
        while True:
            text = self.ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print(f"请输入不小于 {minimum} 的整数。")
                continue
            if value < minimum:
                print(f"请输入不小于 {minimum} 的整数。")
                continue
            return value

    def ask_yes_no(self, prompt: str) -> bool:
        while True:
            text = self.ask(prompt).lower()
            if text in ("y", "yes", "是"):
                return True
            if text in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    # ------------------------------------------------------------------
    # Menus
    # ------------------------------------------------------------------
    @staticmethod
    def print_main_menu() -> None:
        print()
        print("==== 程阳区第一届抽奖系统 ====")
        print("1. 导入员工名单")
        print("2. 查看统计信息")
        print("3. 预览员工记录（按在职月数排序）")
        print("4. 按工号查询员工")
        print("5. 配置奖项并开始抽奖")
        print("6. 查看抽奖结果")
        print("7. 查看公平性报告")
        print("8. 保存抽奖结果与公平性报告（TXT）")
        print("0. 退出")

    def run(self) -> None:
        actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }
        while True:
            self.print_main_menu()
            choice = self.ask("请选择功能: ")
            if choice == "0":
                print("再见！")
                return
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新选择。")
                continue
            action()

    # ------------------------------------------------------------------
    # Employee list management
    # ------------------------------------------------------------------
    def import_list(self) -> None:
        path = self.ask("请输入员工名单文件路径（CSV/TXT）: ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {count} 人。")
        print(self.employee_manager.format_statistics())

    def require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("尚未导入员工名单，请先执行“导入员工名单”。")
            return False
        return True

    def show_statistics(self) -> None:
        if not self.require_employees():
            return
        print(self.employee_manager.format_statistics())

    def preview_records(self) -> None:
        if not self.require_employees():
            return
        print("1. 按在职月数升序")
        print("2. 按在职月数降序")
        descending = self.ask("请选择排序方式: ") == "2"
        records = self.employee_manager.preview_by_tenure(descending)
        rows = [
            [i, e["name"], e["employee_id"], get_department_code(e["employee_id"]),
             e["score"], e["tenure"]]
            for i, e in enumerate(records, start=1)
        ]
        for line in format_table(
            ["No.", "Name", "Employee ID", "Dept", "Points", "Tenure(months)"], rows
        ):
            print(line)

    def query_employee(self) -> None:
        if not self.require_employees():
            return
        employee_id = self.ask("请输入工号: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号对应的员工。")
            return
        print(f"姓名：{employee['name']}")
        print(f"工号：{employee['employee_id']}")
        print(f"部门代码：{get_department_code(employee['employee_id'])}")
        print(f"参与积分：{employee['score']}")
        print(f"在职月数：{employee['tenure']}")

    # ------------------------------------------------------------------
    # Lottery configuration and execution
    # ------------------------------------------------------------------
    @staticmethod
    def print_config_menu() -> None:
        print()
        print("---- 奖项配置 ----")
        print("1. 添加奖项")
        print("2. 查看当前奖项")
        print("3. 调整奖项顺序")
        print("4. 删除奖项")
        print("5. 完成配置并查看规则摘要")
        print("0. 返回主菜单")

    def configure_and_draw(self) -> None:
        if not self.require_employees():
            return
        self.rule_config = RuleConfig()

        while True:
            self.print_config_menu()
            choice = self.ask("请选择: ")
            if choice == "1":
                self.add_prize_interactive()
            elif choice == "2":
                self.show_prizes()
            elif choice == "3":
                self.move_prize_interactive()
            elif choice == "4":
                self.remove_prize_interactive()
            elif choice == "5":
                if self.rule_config.total_prizes == 0:
                    print("请至少添加一个奖项。")
                    continue
                break
            elif choice == "0":
                return
            else:
                print("无效选项，请重新选择。")

        print()
        print(self.rule_config.summary())
        if not self.ask_yes_no("确认规则并开始抽奖？(y/n): "):
            print("已取消抽奖。")
            return

        self.rule_config.confirm()
        print()
        print("开始抽奖...")
        results = self.engine.execute_lottery(
            self.employee_manager.employees, self.rule_config.prizes
        )
        self.display.set_results(results)
        print("抽奖完成。可通过菜单查看结果、公平性报告并保存。")

    def add_prize_interactive(self) -> None:
        if self.rule_config.total_prizes >= MAX_PRIZES:
            print(f"最多只能设置 {MAX_PRIZES} 个奖项。")
            return
        name = self.ask("请输入奖项名称: ")
        quantity = self.ask_int("请输入奖项数量（正整数）: ", minimum=1)
        print("权重规则：")
        for key, rule in WEIGHT_CHOICES.items():
            print(f"{key}. {WEIGHT_RULE_LABELS[rule]}")
        weight_choice = ""
        while weight_choice not in WEIGHT_CHOICES:
            weight_choice = self.ask("请选择权重规则 (1/2/3): ")
        allow_duplicate = self.ask_yes_no("是否允许重复中奖？(y/n): ")
        try:
            self.rule_config.add_prize(
                name, quantity, WEIGHT_CHOICES[weight_choice], allow_duplicate
            )
        except RuleConfigError as exc:
            print(f"添加失败：{exc}")
            return
        print("奖项添加成功。")

    def show_prizes(self) -> None:
        prizes = self.rule_config.prizes
        if not prizes:
            print("当前没有奖项。")
            return
        rows = [
            [i, p["name"], p["quantity"], WEIGHT_RULE_LABELS[p["weight_rule"]],
             "是" if p["allow_duplicate"] else "否"]
            for i, p in enumerate(prizes, start=1)
        ]
        for line in format_table(
            ["Order", "Prize", "Quantity", "Weight Rule", "Repeat Win"], rows
        ):
            print(line)

    def move_prize_interactive(self) -> None:
        if self.rule_config.total_prizes < 2:
            print("奖项数量不足，无法调整顺序。")
            return
        self.show_prizes()
        index = self.ask_int("请输入要调整的奖项序号: ", minimum=1) - 1
        direction = self.ask("向上移动请输入 u，向下移动请输入 d: ").lower()
        step = -1 if direction == "u" else 1 if direction == "d" else 0
        if step == 0:
            print("无效的方向。")
            return
        try:
            moved = self.rule_config.move_prize(index, step)
        except RuleConfigError as exc:
            print(f"调整失败：{exc}")
            return
        print("顺序已调整。" if moved else "该奖项已在边界位置，无法继续移动。")

    def remove_prize_interactive(self) -> None:
        if self.rule_config.total_prizes == 0:
            print("当前没有奖项。")
            return
        self.show_prizes()
        index = self.ask_int("请输入要删除的奖项序号: ", minimum=1) - 1
        try:
            self.rule_config.remove_prize(index)
        except RuleConfigError as exc:
            print(f"删除失败：{exc}")
            return
        print("奖项已删除。")

    # ------------------------------------------------------------------
    # Results, verification and saving
    # ------------------------------------------------------------------
    def view_results(self) -> None:
        self.display.display_results()

    def view_fairness_report(self) -> None:
        if not self.display.has_results():
            print("尚无抽奖结果，请先完成抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self.display.has_results():
            print("尚无抽奖结果，请先完成抽奖。")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"结果已保存至：{path}")


def main() -> int:
    app = LotterySystemApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
