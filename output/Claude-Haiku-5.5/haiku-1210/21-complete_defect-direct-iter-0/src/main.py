import os
import sys

# Allow running this file directly from any working directory.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, ImportFormatError  # noqa: E402
from modules.rule_config import MAX_PRIZES, WEIGHT_RULE_OPTIONS, RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.colors import enable_ansi  # noqa: E402
from utils.stats import department_of  # noqa: E402


MENU = """
========= 城关区一区抽奖系统 =========
1. 导入员工名单
2. 查看名单统计信息
3. 预览 / 查询员工
4. 配置抽奖规则
5. 开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存抽奖结果与公平性报告(TXT)
0. 退出
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n输入结束，程序退出。")


def ask_int(prompt, minimum=1, maximum=None):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数。")
            continue
        if value < minimum or (maximum is not None and value > maximum):
            if maximum is None:
                print(f"请输入不小于 {minimum} 的整数。")
            else:
                print(f"请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def print_table(rows):
    if not rows:
        print("没有可显示的记录。")
        return
    header = f"{'No.':<5}{'Name':<12}{'ID':<10}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
    print(header)
    print("-" * len(header))
    for index, emp in enumerate(rows, start=1):
        print(
            f"{index:<5}{emp['name']:<12}{emp['employee_id']:<10}"
            f"{department_of(emp['employee_id']):<6}{emp['score']:>8}{emp['tenure']:>11}"
        )


class LotteryApp:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------ main loop
    def run(self):
        enable_ansi()
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_menu,
            "4": self.configure_rules,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_outputs,
        }
        while True:
            print(MENU)
            choice = ask("请选择功能: ")
            if choice == "0":
                print("再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            handler()

    # ------------------------------------------------------------------ employees
    def import_employees(self):
        path = ask("请输入员工名单文件路径(CSV/TXT): ")
        try:
            count = self.employee_manager.import_file(path)
        except ImportFormatError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {count} 条记录。")
        self.show_summary()

    def show_summary(self):
        summary = self.employee_manager.summary()
        if summary is None:
            print("尚未导入员工名单。")
            return
        print("\n--- 名单统计 ---")
        print(f"员工总人数: {summary['total']}")
        print("部门人数占比(部门取工号前两位):")
        for dept, count, ratio in summary["departments"]:
            print(f"  部门 {dept}: {count} 人, 占比 {ratio * 100:.2f}%")
        print("参与积分分布:")
        print(f"  最大值: {summary['score_max']}")
        print(f"  最小值: {summary['score_min']}")
        print(f"  平均值: {summary['score_avg']:.2f}")

    def preview_menu(self):
        if not self.employee_manager.employees:
            print("尚未导入员工名单。")
            return
        choice = ask("1-按工龄升序预览前10条  2-按工龄降序预览前10条  3-按工号查询: ")
        if choice in ("1", "2"):
            print_table(self.employee_manager.preview(descending=(choice == "2")))
        elif choice == "3":
            emp_id = ask("请输入员工工号: ")
            emp = self.employee_manager.find_by_id(emp_id)
            if emp is None:
                print("未找到该工号对应的员工。")
            else:
                print_table([emp])
        else:
            print("无效选项。")

    # ------------------------------------------------------------------ rules
    def configure_rules(self):
        while True:
            print("\n--- 抽奖规则配置 ---")
            print("1. 添加奖项  2. 删除奖项  3. 调整奖项顺序  4. 查看规则  0. 完成配置")
            choice = ask("请选择: ")
            if choice == "0":
                break
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.remove_prize()
            elif choice == "3":
                self.move_prize()
            elif choice == "4":
                self.show_rules()
            else:
                print("无效选项。")

    def add_prize(self):
        if len(self.rule_config.prizes) >= MAX_PRIZES:
            print(f"最多只能设置 {MAX_PRIZES} 个奖项。")
            return
        name = ask("奖项名称: ")
        quantity = ask_int("奖品数量(正整数): ")
        print("权重规则: 1-统一权重  2-积分权重  3-工龄权重")
        rule_choice = ask_int("请选择权重规则 [1/2/3]: ", 1, 3)
        allow_duplicate = ask_yes_no("是否允许重复中奖? (y/n): ")
        try:
            self.rule_config.add_prize(
                name, quantity, WEIGHT_CHOICES[str(rule_choice)], allow_duplicate
            )
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        print("奖项添加成功。")

    def remove_prize(self):
        prizes = self.rule_config.prizes
        if not prizes:
            print("当前没有奖项。")
            return
        self.show_rules()
        index = ask_int("请输入要删除的奖项序号: ", 1, len(prizes))
        self.rule_config.remove_prize(index - 1)
        print("奖项已删除。")

    def move_prize(self):
        prizes = self.rule_config.prizes
        if len(prizes) < 2:
            print("至少需要两个奖项才能调整顺序。")
            return
        self.show_rules()
        source = ask_int("请输入要移动的奖项序号: ", 1, len(prizes))
        target = ask_int("请输入移动到的目标序号: ", 1, len(prizes))
        self.rule_config.move_prize(source - 1, target - 1)
        print("奖项顺序已调整。")
        self.show_rules()

    def show_rules(self):
        if not self.rule_config.prizes:
            print("当前没有奖项。")
            return
        for line in self.rule_config.summary_lines():
            print(line)

    # ------------------------------------------------------------------ draw
    def run_lottery(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        if not self.rule_config.prizes:
            print("请先配置抽奖规则。")
            return
        print("\n--- 抽奖规则确认 ---")
        for line in self.rule_config.summary_lines():
            print(line)
        if not ask_yes_no("确认开始抽奖? (y/n): "):
            print("已取消抽奖。")
            return
        self.results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rule_config.to_engine_prizes(),
        )
        self.display.set_results(self.results)
        print("\n抽奖完成。")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先开始抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if self.results is None:
            print("尚无抽奖结果，请先开始抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self):
        if self.results is None:
            print("尚无抽奖结果，请先开始抽奖。")
            return
        try:
            results_path = self.display.save_results()
            report_path = self.display.save_report(self.employee_manager.employees)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"抽奖结果已保存至: {results_path}")
        print(f"公平性报告已保存至: {report_path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n程序已中断。")


if __name__ == "__main__":
    main()
