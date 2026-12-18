"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeList, EmployeeImportError
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import LotteryRule
from modules.result_display import ResultDisplay


MENU_TEXT = """
========== 抽奖系统菜单 ==========
1. 导入员工名单
2. 查看名单统计
3. 预览名单（按在职月数排序）
4. 按工号查询员工
5. 配置抽奖规则
6. 调整奖项顺序
7. 执行抽奖
8. 查看抽奖结果
9. 查看公平性报告
10. 保存结果为TXT文件
0. 退出
=================================="""


class LotteryApp:
    def __init__(self):
        self.employee_list = EmployeeList()
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        print("Cheng Qingdao District 1 Lottery System")
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview_list,
            "4": self._query_employee,
            "5": self._configure_rule,
            "6": self._adjust_prize_order,
            "7": self._run_draw,
            "8": self._view_results,
            "9": self._view_fairness,
            "10": self._save_results,
        }
        try:
            while True:
                print(MENU_TEXT)
                choice = self._ask("请输入操作编号: ")
                if choice == "0":
                    print("已退出。")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("无效选择，请重新输入。")
                    continue
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\n程序已中止。")

    # ----- input helpers -----

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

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

    def _ask_int_in_range(self, prompt, low, high):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print(f"请输入 {low} 到 {high} 之间的整数。")
                continue
            if low <= value <= high:
                return value
            print(f"请输入 {low} 到 {high} 之间的整数。")

    def _ask_yes_no(self, prompt):
        while True:
            text = self._ask(prompt).lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("请输入 y 或 n。")

    # ----- handlers -----

    def _import_list(self):
        path = self._ask("请输入名单文件路径 (CSV/TXT): ").strip('"').strip("'")
        if not path:
            print("未输入文件路径。")
            return
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"导入成功，共 {count} 人。")
        print(self.employee_list.format_statistics())

    def _show_statistics(self):
        if not self._require_list():
            return
        print(self.employee_list.format_statistics())

    def _preview_list(self):
        if not self._require_list():
            return
        choice = self._ask("请选择排序方式 (1: 升序 / 2: 降序): ")
        order = "desc" if choice == "2" else "asc"
        print(f"按在职月数{'降序' if order == 'desc' else '升序'}预览前10条记录:")
        print(EmployeeList.format_records(self.employee_list.preview(order)))

    def _query_employee(self):
        if not self._require_list():
            return
        employee_id = self._ask("请输入要查询的工号: ")
        record = self.employee_list.find_by_id(employee_id)
        if record is None:
            print(f"未找到工号为 '{employee_id}' 的员工。")
            return
        print(EmployeeList.format_records([record]))

    def _configure_rule(self):
        if self.rule.prizes and self._ask_yes_no("已存在奖项配置，是否清空并重新配置? (y/n): "):
            self.rule.clear()

        while len(self.rule.prizes) < LotteryRule.MAX_PRIZES:
            name = self._ask("请输入奖项名称（直接回车结束添加）: ")
            if not name:
                break
            quantity = self._ask_positive_int("请输入奖项数量（正整数）: ")

            print("请选择权重规则:")
            print("  1. 均等权重 (uniform)")
            print("  2. 积分权重 (points)")
            print("  3. 工龄权重 (tenure)")
            weight_rule = None
            while weight_rule is None:
                weight_rule = LotteryRule.WEIGHT_RULE_OPTIONS.get(self._ask("请输入 1/2/3: "))
                if weight_rule is None:
                    print("无效选择，请输入 1、2 或 3。")

            allow_duplicate = self._ask_yes_no("是否允许重复中奖（该奖项中奖者可参与后续奖项）? (y/n): ")
            try:
                self.rule.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ValueError as exc:
                print(f"添加失败：{exc}")
                continue
            print("奖项已添加。")

        if not self.rule.prizes:
            print("未配置任何奖项。")
            return
        if len(self.rule.prizes) >= LotteryRule.MAX_PRIZES:
            print(f"已达到最大奖项数量 {LotteryRule.MAX_PRIZES}。")
        self._review_and_confirm_rule()

    def _adjust_prize_order(self):
        prizes = self.rule.prizes
        if not prizes:
            print("尚未配置任何奖项，请先配置抽奖规则。")
            return
        for position, prize in enumerate(prizes, start=1):
            print(f"  {position}. {prize['name']} (数量: {prize['quantity']})")
        source = self._ask_int_in_range("请输入要移动的奖项序号: ", 1, len(prizes))
        target = self._ask_int_in_range("请输入移动到的目标序号: ", 1, len(prizes))
        self.rule.move_prize(source, target)
        print("奖项顺序已调整。")
        self._review_and_confirm_rule()

    def _review_and_confirm_rule(self):
        print(self.rule.summary_text())
        if self.rule.has_repeat_winner_risk():
            print("警告：存在重复中奖风险——允许重复中奖的奖项中奖者可能再次中奖。")
        if self._ask_yes_no("确认以上规则并进入抽奖流程? (y/n): "):
            self.rule.confirm()
            print("规则已确认，可以执行抽奖。")
        else:
            self.rule.confirmed = False
            print("规则未确认，请重新配置。")

    def _run_draw(self):
        if not self._require_list():
            return
        if not self.rule.confirmed:
            print("请先配置并确认抽奖规则。")
            return
        results = self.engine.execute_lottery(self.employee_list.employees(), self.rule.prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("抽奖已完成。")
        self.display.display_results()

    def _view_results(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def _view_fairness(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_list.employees())

    def _save_results(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employee_list.employees())
        print(f"结果已保存至: {path}")

    def _require_list(self):
        if not self.employee_list.is_loaded():
            print("请先导入员工名单。")
            return False
        return True


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
