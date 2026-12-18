from modules.employee_manager import EmployeeManager, get_department
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RULE_LABELS, WEIGHT_RULES, RuleConfig

MENU = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
1. 导入员工名单
2. 查看名单统计信息
3. 预览 / 查询员工
4. 配置抽奖规则并开始抽奖
5. 查看抽奖结果
6. 查看公平性报告
7. 保存结果为TXT文件
0. 退出
"""


class ConsoleApp:
    """Interactive command-line interface."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.results = None

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_menu,
            "4": self.configure_and_draw,
            "5": self.view_results,
            "6": self.show_fairness,
            "7": self.save_results,
        }
        try:
            while True:
                print(MENU)
                choice = input("请选择功能编号: ").strip()
                if choice == "0":
                    print("再见！")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("无效选项，请重新输入。")
                    continue
                handler()
        except (KeyboardInterrupt, EOFError):
            print("\n已退出。")

    def import_employees(self):
        path = input("请输入名单文件路径 (CSV/TXT，每行: 姓名,工号,参与积分,工龄月数): ").strip().strip('"')
        try:
            self.employees = self.manager.import_file(path)
        except ValueError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {len(self.employees)} 人。")
        self.manager.print_statistics(self.employees)

    def show_statistics(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        self.manager.print_statistics(self.employees)

    def preview_menu(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        print("1. 工龄升序预览前10名  2. 工龄降序预览前10名  3. 按工号查询")
        choice = input("请选择: ").strip()
        if choice in ("1", "2"):
            rows = self.manager.preview(self.employees, descending=(choice == "2"))
            self._print_employee_rows(rows)
        elif choice == "3":
            employee_id = input("请输入工号: ").strip()
            employee = self.manager.query(self.employees, employee_id)
            if employee is None:
                print("未找到该工号的员工。")
            else:
                self._print_employee_rows([employee])
        else:
            print("无效选项。")

    @staticmethod
    def _print_employee_rows(rows):
        print(f"{'Name':<12} {'Employee ID':<12} {'Dept':<6} {'Points':>8} {'Tenure(m)':>10}")
        for emp in rows:
            print(
                f"{str(emp['name']):<12} {str(emp['employee_id']):<12} "
                f"{get_department(emp['employee_id']):<6} {emp['score']:>8} {emp['tenure']:>10}"
            )

    def configure_and_draw(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        rules = RuleConfig()
        while True:
            print("\n--- 抽奖规则配置 ---")
            if rules.prizes:
                print(rules.summary_text())
            else:
                print("（尚未添加奖项）")
            print("1. 添加奖项  2. 调整奖项顺序  3. 完成配置  0. 取消")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._add_prize(rules)
            elif choice == "2":
                self._reorder_prizes(rules)
            elif choice == "3":
                if not rules.prizes:
                    print("至少需要添加一个奖项。")
                    continue
                if self._confirm_rules(rules):
                    break
            elif choice == "0":
                print("已取消抽奖。")
                return
            else:
                print("无效选项。")

        print("\n开始抽奖...")
        self.results = self.engine.execute_lottery(self.employees, rules.to_engine_prizes())
        self.display.set_results(self.results)
        print("抽奖完成！可通过菜单查看结果和公平性报告。")

    def _add_prize(self, rules):
        if len(rules.prizes) >= RuleConfig.MAX_PRIZES:
            print(f"最多只能设置 {RuleConfig.MAX_PRIZES} 个奖项。")
            return
        name = input("奖项名称（必须唯一）: ").strip()
        quantity_text = input("奖项数量（正整数）: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("数量必须为正整数。")
            return
        print("权重规则：")
        for key, (_, label) in WEIGHT_RULES.items():
            print(f"  {key}. {label}")
        rule_choice = input("请选择权重规则: ").strip()
        if rule_choice not in WEIGHT_RULES:
            print("无效的权重规则。")
            return
        allow_text = input("是否允许已中过其他奖项的员工再次中奖 (y/n): ").strip().lower()
        allow_duplicate = allow_text in ("y", "yes", "是")
        try:
            rules.add_prize(name, quantity, WEIGHT_RULES[rule_choice][0], allow_duplicate)
            print("奖项添加成功。")
        except ValueError as exc:
            print(f"添加失败：{exc}")

    def _reorder_prizes(self, rules):
        if len(rules.prizes) < 2:
            print("奖项少于两个，无需调整顺序。")
            return
        for index, prize in enumerate(rules.prizes, start=1):
            print(f"{index}. {prize['name']} ({RULE_LABELS[prize['weight_rule']]})")
        try:
            source = int(input("请输入要移动的奖项序号: ").strip())
            target = int(input("请输入移动到的目标序号: ").strip())
            rules.move_prize(source, target)
            print("顺序已调整。")
        except ValueError as exc:
            print(f"调整失败：{exc}")

    def _confirm_rules(self, rules):
        print(rules.summary_text())
        if rules.has_repeat_risk():
            print("警告：存在重复中奖风险（部分奖项允许已中奖员工再次中奖）。")
        answer = input("确认开始抽奖？(y/n): ").strip().lower()
        return answer in ("y", "yes", "是")

    def view_results(self):
        if self.results is None:
            print("尚未进行抽奖。")
            return
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("尚未进行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if self.results is None:
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果已保存至：{path}")
