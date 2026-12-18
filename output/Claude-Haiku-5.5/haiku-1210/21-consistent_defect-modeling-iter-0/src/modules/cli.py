"""Command-line interface for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import (
    RuleConfigurator,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_EXPLANATION,
    MAX_PRIZES,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. 导入员工名单
2. 名单统计与预览
3. 配置抽奖规则并开始抽奖
4. 查看抽奖结果
5. 查看公平性报告
6. 保存结果为TXT文件
0. 退出
==============================================================="""


class LotteryCLI:
    """Interactive menu-driven application."""

    def __init__(self):
        self._manager = EmployeeManager()
        self._employee_list = None
        self._engine = LotteryEngine()
        self._display = ResultDisplay()
        self._has_results = False

    def run(self):
        print("Cheng Qingdao District 1 Lottery System")
        handlers = {
            "1": self._import_list,
            "2": self._show_statistics_and_preview,
            "3": self._configure_and_draw,
            "4": self._view_results,
            "5": self._view_fairness,
            "6": self._save_results,
        }
        while True:
            print(MENU)
            try:
                choice = input("请选择功能: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n已退出。")
                break
            if choice == "0":
                print("已退出。")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选择，请重新输入。")
                continue
            try:
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\n操作已取消。")

    # ----- employee list -----

    def _import_list(self):
        path = input("请输入员工名单文件路径(CSV/TXT): ").strip().strip('"')
        try:
            employee_list = self._manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        self._employee_list = employee_list
        self._has_results = False
        self._display.set_results({})
        print(f"导入成功，共 {employee_list.total_count()} 人。")
        for line in employee_list.format_statistics():
            print(line)

    def _show_statistics_and_preview(self):
        if not self._require_list():
            return
        for line in self._employee_list.format_statistics():
            print(line)
        print("\n工龄排序预览（前10条）:")
        print("1. 工龄升序")
        print("2. 工龄降序")
        descending = input("请选择排序方式(1/2，回车默认升序): ").strip() == "2"
        self._print_table(self._employee_list.preview(descending=descending))

        query = input("\n请输入工号进行精确查询（回车跳过）: ").strip()
        if query:
            emp = self._employee_list.find_by_id(query)
            if emp is None:
                print(f"未找到工号 {query} 对应的员工。")
            else:
                self._print_table([emp])

    @staticmethod
    def _print_table(employees):
        print(f"{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>12}")
        for emp in employees:
            print(f"{emp.name:<16}{emp.employee_id:<14}{emp.department:<6}"
                  f"{emp.participation_points:>8}{emp.length_of_employment:>12}")

    # ----- lottery configuration and draw -----

    def _configure_and_draw(self):
        if not self._require_list():
            return
        configurator = RuleConfigurator()
        print(f"\n--- 奖项配置（最多 {MAX_PRIZES} 个） ---")
        print(WEIGHT_RULE_EXPLANATION)
        while True:
            print(f"当前已配置 {configurator.total_prizes()} 个奖项")
            self._add_prize_interactive(configurator)
            if configurator.total_prizes() >= MAX_PRIZES:
                print(f"已达到最多 {MAX_PRIZES} 个奖项。")
                break
            if not self._ask_yes_no("是否继续添加奖项?"):
                break

        print("\n--- 规则摘要 ---")
        for line in configurator.summary_lines():
            print(line)
        if configurator.has_repeat_risk():
            print("警告：存在重复中奖风险，部分奖项允许同一员工多次中奖。")

        if self._ask_yes_no("是否调整奖项顺序?"):
            self._reorder_prizes(configurator)
            print("\n调整后的奖项顺序:")
            for line in configurator.summary_lines():
                print(line)

        if not self._ask_yes_no("确认规则并进入抽奖流程?"):
            print("已取消抽奖。")
            return

        prizes = configurator.get_prizes()
        records = self._employee_list.to_records()
        print("\n开始抽奖...")
        results = self._engine.execute_lottery(records, prizes)
        self._display.set_results(results)
        self._has_results = True
        print("抽奖完成！\n")
        self._display.display_results()

    def _add_prize_interactive(self, configurator):
        while True:
            name = input("奖项名称(需唯一): ").strip()
            qty_text = input("奖项数量(正整数): ").strip()
            print("加权规则: 1. 均匀加权  2. 积分加权  3. 工龄加权")
            rule_text = input("请选择加权规则(1/2/3): ").strip()
            allow_duplicate = self._ask_yes_no("是否允许重复中奖?")
            try:
                quantity = int(qty_text)
            except ValueError:
                print("奖项数量必须为正整数，请重新输入本奖项。")
                continue
            try:
                configurator.add_prize(name, quantity,
                                       WEIGHT_RULE_CHOICES.get(rule_text),
                                       allow_duplicate)
                print("奖项添加成功。")
                return
            except ValueError as exc:
                print(f"添加失败：{exc}，请重新输入本奖项。")

    def _reorder_prizes(self, configurator):
        n = configurator.total_prizes()
        while True:
            text = input(f"请输入新顺序(1~{n}，逗号分隔，如 2,1,3；回车保持不变): ").strip()
            if not text:
                return
            try:
                order = [int(x) for x in text.replace(" ", "").split(",") if x]
                configurator.reorder(order)
                return
            except ValueError as exc:
                print(f"顺序无效：{exc}")

    # ----- results -----

    def _view_results(self):
        if not self._has_results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        self._display.display_results()

    def _view_fairness(self):
        if not self._require_list():
            return
        if not self._has_results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        self._display.display_fairness_report(self._employee_list.to_records())

    def _save_results(self):
        if not self._require_list():
            return
        if not self._has_results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        path = self._display.save_report(self._employee_list.to_records())
        print(f"结果已保存至：{path}")

    # ----- helpers -----

    def _require_list(self) -> bool:
        if self._employee_list is None or self._employee_list.total_count() == 0:
            print("请先导入员工名单。")
            return False
        return True

    @staticmethod
    def _ask_yes_no(prompt: str) -> bool:
        while True:
            answer = input(f"{prompt} (y/n): ").strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")
