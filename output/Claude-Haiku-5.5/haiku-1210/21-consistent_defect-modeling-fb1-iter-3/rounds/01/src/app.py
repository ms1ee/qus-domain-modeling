"""Interactive command-line application for the lottery system."""
from modules.employee_list import EmployeeList, EmployeeImportError
from modules.lottery_config import (
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
    ConfigError,
    LotteryConfiguration,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========================================
 程青岛区1 抽奖系统 (Cheng Qingdao District 1 Lottery)
========================================
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单（按工龄排序，前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果为TXT文件
0. 退出
"""


class LotteryApp:
    """Menu-driven application tying all modules together."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query_employee,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU)
            choice = self._ask("请选择操作: ")
            if choice == "0":
                print("再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            handler()

    # ----- input helpers -----

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _ask_positive_int(self, prompt):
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

    def _ask_weight_rule(self):
        print("加权规则:")
        for key, rule in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
        while True:
            choice = self._ask("请选择加权规则 (1/2/3): ")
            if choice in WEIGHT_RULE_CHOICES:
                return WEIGHT_RULE_CHOICES[choice]
            print("无效选择，请输入 1、2 或 3。")

    # ----- menu actions -----

    def _import_list(self):
        path = self._ask("请输入员工名单文件路径（CSV/TXT）: ")
        try:
            count = self.employee_list.import_from_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"导入成功，共 {count} 条记录。")
        self._show_statistics()

    def _show_statistics(self):
        if self.employee_list.total_count == 0:
            print("尚未导入员工名单。")
            return
        stats = self.employee_list.get_statistics()
        print("---- 名单统计 ----")
        print(f"总人数: {stats['total']}")
        print("部门人数及占比（工号前2位）:")
        for dept in stats["departments"]:
            print(f"  部门 {dept['code']}: {dept['headcount']} 人 "
                  f"({dept['proportion'] * 100:.2f}%)")
        print("参与积分分布:")
        print(f"  最大值: {stats['points_max']}")
        print(f"  最小值: {stats['points_min']}")
        print(f"  平均值: {stats['points_avg']:.2f}")

    def _preview(self):
        if self.employee_list.total_count == 0:
            print("尚未导入员工名单。")
            return
        order = self._ask("排序方式 (1=工龄降序, 2=工龄升序): ")
        rows = self.employee_list.preview(descending=(order != "2"))
        self._print_table(rows)

    def _query_employee(self):
        if self.employee_list.total_count == 0:
            print("尚未导入员工名单。")
            return
        employee_id = self._ask("请输入工号: ")
        emp = self.employee_list.find_by_id(employee_id)
        if emp is None:
            print("未找到该工号的员工。")
            return
        self._print_table([emp])

    @staticmethod
    def _print_table(rows):
        print(f"{'Name':<16}{'Employee ID':<14}{'Points':<10}{'Tenure(months)':<15}")
        for row in rows:
            print(f"{row['name']:<16}{row['employee_id']:<14}"
                  f"{row['score']:<10}{row['tenure']:<15}")

    def _configure_and_draw(self):
        if self.employee_list.total_count == 0:
            print("请先导入员工名单。")
            return

        config = LotteryConfiguration()
        self._add_prize_interactive(config)
        while config.total_prizes < MAX_PRIZES:
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break
            self._add_prize_interactive(config)

        if config.total_prizes > 1 and self._ask_yes_no("是否调整抽奖顺序？(y/n): "):
            self._print_prize_list(config)
            order_text = self._ask("请输入新的顺序（序号以空格分隔，如 2 1 3）: ")
            try:
                config.reorder(order_text.split())
            except ConfigError as exc:
                print(f"错误：{exc}，保持原顺序。")

        print(config.summary_text())
        if config.has_repeat_winner_risk:
            print("警告：存在重复中奖风险，同一员工可能在多个奖项中中奖。")

        if not self._ask_yes_no("确认以上规则并开始抽奖？(y/n): "):
            print("已取消抽奖。")
            return

        config.confirmed = True
        results = self.engine.execute_lottery(
            self.employee_list.employees,
            config.to_engine_prizes(),
        )
        self.results = results
        self.display.set_results(results)
        print("抽奖完成。可通过菜单查看结果、公平性报告或保存文件。")

    def _add_prize_interactive(self, config):
        print(f"---- 添加奖项（当前 {config.total_prizes}/{MAX_PRIZES}）----")
        while True:
            name = self._ask("奖项名称（需唯一）: ")
            quantity = self._ask_positive_int("奖项数量（正整数）: ")
            rule = self._ask_weight_rule()
            allow = self._ask_yes_no("是否允许重复中奖？(y/n): ")
            try:
                config.add_prize(name, quantity, rule, allow)
                print("奖项已添加。")
                return
            except ConfigError as exc:
                print(f"错误：{exc}，请重新输入该奖项。")

    @staticmethod
    def _print_prize_list(config):
        print("当前奖项顺序:")
        for prize in config.prizes:
            print(f"  {prize['draw_order']}. {prize['name']} (数量: {prize['quantity']})")

    def _view_results(self):
        if self.results is None:
            print("尚未进行抽奖。")
            return
        self.display.display_results()

    def _view_fairness(self):
        if self.results is None:
            print("尚未进行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def _save_results(self):
        if self.results is None:
            print("尚未进行抽奖，无结果可保存。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果已保存至: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
