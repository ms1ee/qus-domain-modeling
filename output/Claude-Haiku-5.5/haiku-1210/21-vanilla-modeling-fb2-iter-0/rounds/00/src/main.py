"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeList, EmployeeImportError
from modules.lottery_config import (
    MAX_PRIZES,
    WEIGHT_RULE_CHOICES,
    ConfigurationError,
    LotteryConfiguration,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


class LotteryApp:
    """Interactive menu controller."""

    def __init__(self):
        self.employee_list = None
        self.config = None
        self.results = None
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        print("=== 承青道区一抽奖系统 ===")
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_and_query,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.show_fairness_report,
            "7": self.save_results,
        }
        while True:
            self._print_menu()
            choice = ask("请输入功能编号：")
            if choice == "0":
                print("感谢使用，再见！")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新输入。")
                continue
            handler()

    @staticmethod
    def _print_menu():
        print("\n----------- 功能菜单 -----------")
        print("1. 导入员工名单")
        print("2. 查看统计信息")
        print("3. 预览 / 查询员工")
        print("4. 配置抽奖规则并开始抽奖")
        print("5. 查看抽奖结果")
        print("6. 查看公平性报告")
        print("7. 保存结果为TXT文件")
        print("0. 退出")

    def _require_employees(self):
        if self.employee_list is None:
            print("尚未导入员工名单，请先执行功能 1。")
            return False
        return True

    def import_employees(self):
        path = ask("请输入员工名单文件路径（CSV/TXT）：")
        try:
            self.employee_list = EmployeeList.from_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"成功导入 {self.employee_list.total_count} 名员工。")
        print(self.employee_list.format_summary())

    def show_statistics(self):
        if not self._require_employees():
            return
        print(self.employee_list.format_summary())

    def preview_and_query(self):
        if not self._require_employees():
            return
        order = ask("排序方式：1) 工龄升序  2) 工龄降序 [默认 2]：")
        descending = order != "1"
        records = self.employee_list.preview(descending=descending, limit=10)
        print(EmployeeList.format_table(records))
        employee_id = ask("输入工号进行精确查询（直接回车跳过）：")
        if employee_id:
            found = self.employee_list.find_by_id(employee_id)
            if found is None:
                print("未找到该工号的员工。")
            else:
                print(EmployeeList.format_table([found]))

    def _ask_positive_int(self, prompt):
        while True:
            text = ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("请输入正整数。")
                continue
            if value > 0:
                return value
            print("请输入正整数。")

    def _ask_weight_rule(self):
        print("权重规则：1) 均匀加权  2) 积分加权  3) 工龄加权")
        while True:
            choice = ask("请选择权重规则（1/2/3）：")
            if choice in WEIGHT_RULE_CHOICES:
                return WEIGHT_RULE_CHOICES[choice]
            print("无效选择，请重新输入。")

    def _adjust_order(self, config):
        print("当前抽奖顺序：")
        for prize in config.prizes:
            print(f"  {prize['order']}. {prize['name']}")
        while True:
            text = ask("请输入新的顺序（原序号，用逗号分隔，例如 2,1,3）：")
            try:
                new_order = [int(part) for part in text.split(",") if part.strip()]
                config.set_order(new_order)
                print("抽奖顺序已更新。")
                return
            except (ValueError, ConfigurationError) as exc:
                print(f"顺序无效：{exc}")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        config = LotteryConfiguration()
        while config.prize_count < MAX_PRIZES:
            print(f"\n--- 添加奖项 {config.prize_count + 1}/{MAX_PRIZES} ---")
            name = ask("奖项名称（需唯一）：")
            quantity = self._ask_positive_int("奖项数量（正整数）：")
            weight_rule = self._ask_weight_rule()
            allow_duplicate = ask_yes_no("是否允许重复中奖（已中奖者可在其他奖项再次中奖）")
            try:
                config.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ConfigurationError as exc:
                print(f"错误：{exc}")
                continue
            if config.prize_count >= MAX_PRIZES:
                break
            if not ask_yes_no("是否继续添加奖项"):
                break

        if config.prize_count == 0:
            print("未配置任何奖项，已取消。")
            return

        if ask_yes_no("是否调整奖项抽取顺序"):
            self._adjust_order(config)

        print(config.summary_text())
        if ask_yes_no("确认规则并开始抽奖"):
            config.confirmed = True
            self.config = config
            self._draw()
        else:
            print("已取消抽奖。")

    def _draw(self):
        employees = self.employee_list.employees
        print("\n开始抽奖（按奖项顺序进行）...")
        self.results = self.engine.execute_lottery(employees, self.config.to_engine_prizes())
        self.display.set_results(self.results)
        print("抽奖完成。")
        self.display.display_results(use_color=True)

    def view_results(self):
        if self.results is None:
            print("暂无抽奖结果，请先执行功能 4。")
            return
        self.display.display_results(use_color=True)

    def show_fairness_report(self):
        if self.results is None or not self._require_employees():
            print("暂无抽奖结果，请先执行功能 4。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        if self.results is None or not self._require_employees():
            print("暂无抽奖结果，请先执行功能 4。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果已保存至：{path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
