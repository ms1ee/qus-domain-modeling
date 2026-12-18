"""Interactive command-line application."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_rule import (
    LotteryRuleConfigurator,
    LotteryRuleError,
    WEIGHT_RULE_NAMES,
    MAX_PRIZES,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Drives the menu-based interaction with the user."""

    MENU_LINES = (
        "1. 导入员工名单",
        "2. 查看名单统计信息",
        "3. 预览名单（按工龄排序前10条）",
        "4. 按工号查询员工",
        "5. 配置抽奖规则",
        "6. 开始抽奖",
        "7. 查看抽奖结果",
        "8. 生成公平性报告",
        "9. 保存结果与报告为TXT",
        "0. 退出",
    )

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule = LotteryRuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._print_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_rules,
            "6": self._start_draw,
            "7": self._view_results,
            "8": self._show_fairness,
            "9": self._save_results,
        }
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            print()
            for line in self.MENU_LINES:
                print(line)
            try:
                choice = input("请选择操作: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n已退出")
                break
            if choice == "0":
                print("已退出")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择")
                continue
            try:
                handler()
            except (EmployeeImportError, LotteryRuleError, ValueError) as exc:
                print(f"错误：{exc}")
            except OSError as exc:
                print(f"文件操作失败：{exc}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n")

    @staticmethod
    def _read_positive_int(prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("请输入正整数")
                continue
            if value <= 0:
                print("请输入正整数")
                continue
            return value

    def _require_employees(self):
        if not self.employee_manager.is_loaded():
            raise ValueError("请先导入员工名单")

    # ------------------------------------------------------------------
    # 1. Import
    # ------------------------------------------------------------------
    def _import_list(self):
        path = input("请输入名单文件路径（CSV/TXT）: ").strip().strip('"')
        count = self.employee_manager.import_file(path)
        print(f"导入成功，共 {count} 人")
        self._print_statistics()

    # ------------------------------------------------------------------
    # 2. Statistics
    # ------------------------------------------------------------------
    def _print_statistics(self):
        self._require_employees()
        stats = self.employee_manager.statistics()
        print("=== 名单统计 ===")
        print(f"总人数: {stats['total']}")
        print("部门人数占比（部门=工号前两位）:")
        for dept in stats["departments"]:
            print(f"  部门 {dept['code']}: {dept['headcount']} 人 ({dept['ratio']:.2%})")
        print("参与积分分布:")
        print(f"  最大值: {stats['points_max']}")
        print(f"  最小值: {stats['points_min']}")
        print(f"  平均值: {stats['points_avg']:.2f}")

    # ------------------------------------------------------------------
    # 3. Preview
    # ------------------------------------------------------------------
    def _preview(self):
        self._require_employees()
        order = input("排序方式 (asc=工龄升序, desc=工龄降序) [desc]: ").strip().lower() or "desc"
        rows = self.employee_manager.preview(order)
        print(f"=== 名单预览（按工龄{'升序' if order == 'asc' else '降序'}，前 {len(rows)} 条）===")
        for idx, emp in enumerate(rows, start=1):
            print(
                f"{idx}. {emp['name']} | 工号: {emp['employee_id']} | "
                f"部门: {emp['employee_id'][:2]} | 积分: {emp['score']} | 工龄: {emp['tenure']} 个月"
            )

    # ------------------------------------------------------------------
    # 4. Query
    # ------------------------------------------------------------------
    def _query(self):
        self._require_employees()
        employee_id = input("请输入工号: ").strip()
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print(f"未找到工号为 {employee_id} 的员工")
            return
        print(f"姓名: {emp['name']}")
        print(f"工号: {emp['employee_id']}")
        print(f"部门: {emp['employee_id'][:2]}")
        print(f"参与积分: {emp['score']}")
        print(f"在职月数: {emp['tenure']}")

    # ------------------------------------------------------------------
    # 5. Rule configuration
    # ------------------------------------------------------------------
    def _print_prizes(self):
        prizes = self.rule.prizes
        if not prizes:
            print("当前尚未配置任何奖项")
            return
        print("=== 当前奖项顺序 ===")
        for prize in prizes:
            repeat = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            print(
                f"{prize['display_order']}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_NAMES[prize['weight_rule']]} | {repeat}"
            )

    def _configure_rules(self):
        self._require_employees()
        while True:
            print()
            self._print_prizes()
            print("1. 添加奖项  2. 调整奖项顺序  3. 清空奖项  4. 完成配置并确认")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._add_prize_flow()
            elif choice == "2":
                self._reorder_flow()
            elif choice == "3":
                self.rule.clear()
                print("已清空所有奖项")
            elif choice == "4":
                if not self.rule.prizes:
                    print("请至少添加一个奖项")
                    continue
                print(self.rule.summary())
                if self.rule.has_repeat_risk():
                    print("警告：存在重复中奖风险，同一员工可能获得多个奖项。")
                if self._ask_yes_no("确认以上抽奖规则并进入抽奖流程? (y/n): "):
                    self.rule.confirm()
                    print("抽奖规则已确认，请选择菜单 6 开始抽奖")
                    return
            else:
                print("无效选项")

    def _add_prize_flow(self):
        if len(self.rule.prizes) >= MAX_PRIZES:
            print(f"最多只能配置 {MAX_PRIZES} 个奖项")
            return
        name = input("奖项名称（需唯一）: ").strip()
        quantity = self._read_positive_int("奖项数量（正整数）: ")
        print("权重计算规则:")
        print("  1. 均匀加权（每人机会相等）")
        print("  2. 积分加权（概率与参与积分成正比）")
        print("  3. 工龄加权（概率与在职月数成正比）")
        weight_rule = None
        while weight_rule is None:
            weight_choice = input("请选择 (1/2/3): ").strip()
            weight_rule = WEIGHT_CHOICES.get(weight_choice)
            if weight_rule is None:
                print("请输入 1、2 或 3")
        allow_duplicate = self._ask_yes_no("是否允许重复中奖? (y/n): ")
        prize = self.rule.add_prize(name, quantity, weight_rule, allow_duplicate)
        print(f"已添加奖项: {prize['name']}")

    def _reorder_flow(self):
        count = len(self.rule.prizes)
        if count < 2:
            print("奖项数量不足，无法调整顺序")
            return
        src = self._read_positive_int(f"请输入要移动的奖项序号 (1-{count}): ")
        dst = self._read_positive_int(f"请输入目标位置 (1-{count}): ")
        self.rule.move_prize(src, dst)
        print("奖项顺序已调整")

    # ------------------------------------------------------------------
    # 6. Draw
    # ------------------------------------------------------------------
    def _start_draw(self):
        self._require_employees()
        if not self.rule.is_confirmed():
            raise ValueError("请先通过菜单 5 配置并确认抽奖规则")
        print(self.rule.summary())
        if self.rule.has_repeat_risk():
            print("警告：存在重复中奖风险，同一员工可能获得多个奖项。")
        if not self._ask_yes_no("确认开始抽奖? (y/n): "):
            print("已取消抽奖")
            return
        self.results = self.engine.execute_lottery(
            self.employee_manager.employees, self.rule.prizes
        )
        self.display.set_results(self.results)
        print("抽奖完成")
        self.display.display_results()

    # ------------------------------------------------------------------
    # 7-9. Results, fairness, saving
    # ------------------------------------------------------------------
    def _require_results(self):
        if not self.results:
            raise ValueError("尚无抽奖结果，请先完成抽奖")

    def _view_results(self):
        self._require_results()
        self.display.set_results(self.results)
        self.display.display_results()

    def _show_fairness(self):
        self._require_results()
        self.display.set_results(self.results)
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        self._require_results()
        self.display.set_results(self.results)
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果与公平性报告已保存至: {path}")
