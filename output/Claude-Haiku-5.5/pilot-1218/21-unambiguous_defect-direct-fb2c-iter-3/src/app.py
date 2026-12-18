"""Interactive command-line application for the lottery system."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.employee_manager import department_of

MAIN_MENU = """
==================================================
  成都市青羊区一区抽奖系统 (Lottery System)
==================================================
  1. 导入员工名单
  2. 查看名单统计信息
  3. 预览 / 查询员工
  4. 配置抽奖规则
  5. 执行抽奖
  6. 查看抽奖结果
  7. 查看公平性报告
  8. 保存抽奖结果与报告 (TXT)
  0. 退出
--------------------------------------------------"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Drives the interactive menu and connects all modules."""

    def __init__(self):
        self._employees = EmployeeManager()
        self._rules = RuleConfig()
        self._engine = LotteryEngine()
        self._display = ResultDisplay()
        self._results = None
        self._rules_confirmed = False

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview_menu,
            "4": self._rule_menu,
            "5": self._run_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_report,
        }
        while True:
            print(MAIN_MENU)
            try:
                choice = input("请选择功能编号: ").strip()
                if choice == "0":
                    print("已退出系统。")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("无效选择，请重新输入。")
                    continue
                handler()
            except (KeyboardInterrupt, EOFError):
                print("\n已退出系统。")
                break

    # ----- helpers -----

    @staticmethod
    def _ask_int(prompt):
        raw = input(prompt).strip()
        try:
            return int(raw)
        except ValueError:
            return None

    def _require_employees(self):
        if not self._employees.has_employees():
            print("请先导入员工名单。")
            return False
        return True

    @staticmethod
    def _print_table(employees):
        print(f"{'No.':<5}{'Name':<12}{'ID':<12}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}")
        for index, emp in enumerate(employees, start=1):
            print(
                f"{index:<5}{emp['name']:<12}{emp['employee_id']:<12}"
                f"{department_of(emp['employee_id']):<6}{emp['score']:>8}{emp['tenure']:>11}"
            )

    # ----- 1. import -----

    def _import_employees(self):
        path = input("请输入名单文件路径 (CSV/TXT，格式: 姓名,工号,参与积分,工龄月数): ")
        path = path.strip().strip('"').strip("'")
        try:
            count = self._employees.import_from_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        self._results = None
        self._display.set_results({})
        print(f"导入成功，共 {count} 条员工记录。")

    # ----- 2. statistics -----

    def _show_statistics(self):
        if not self._require_employees():
            return
        stats = self._employees.get_statistics()
        print("\n========== 名单统计 ==========")
        print(f"员工总人数: {stats['total']}")
        print("部门人数及占比 (工号前两位):")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept] * 100
            print(f"  部门 {dept}: {count} 人 ({ratio:.2f}%)")
        print("参与积分分布:")
        print(f"  最大值: {stats['score_max']}")
        print(f"  最小值: {stats['score_min']}")
        print(f"  平均值: {stats['score_avg']:.2f}")

    # ----- 3. preview / query -----

    def _preview_menu(self):
        if not self._require_employees():
            return
        print("1. 按工龄升序预览前10条")
        print("2. 按工龄降序预览前10条")
        print("3. 按工号精确查询")
        choice = input("请选择 (1-3): ").strip()
        if choice in ("1", "2"):
            order = "ascending" if choice == "1" else "descending"
            records = self._employees.preview(order=order, limit=10)
            print(f"\n工龄{'升序' if choice == '1' else '降序'}前 {len(records)} 条记录:")
            self._print_table(records)
        elif choice == "3":
            employee_id = input("请输入工号: ").strip()
            emp = self._employees.find_by_id(employee_id)
            if emp is None:
                print("未找到该工号的员工。")
            else:
                print(f"姓名: {emp['name']}")
                print(f"工号: {emp['employee_id']}")
                print(f"部门: {department_of(emp['employee_id'])}")
                print(f"参与积分: {emp['score']}")
                print(f"工龄(月): {emp['tenure']}")
        else:
            print("无效选择。")

    # ----- 4. rule configuration -----

    def _rule_menu(self):
        while True:
            print("\n---------- 抽奖规则配置 ----------")
            print("1. 添加奖项")
            print("2. 删除奖项")
            print("3. 调整奖项顺序")
            print("4. 查看规则摘要并确认")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._confirm_rules()
            else:
                print("无效选择。")

    def _show_prize_list(self):
        prizes = self._rules.get_prizes()
        if not prizes:
            print("当前没有奖项。")
            return False
        for index, prize in enumerate(prizes, start=1):
            print(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"加权: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        return True

    def _add_prize(self):
        if len(self._rules) >= MAX_PRIZES:
            print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return
        name = input("奖项名称（须唯一）: ").strip()
        quantity = self._ask_int("奖项数量（正整数）: ")
        print("加权方式说明:")
        print("  1) 均匀加权: 每位员工中奖概率相同")
        print("  2) 积分加权: 中奖概率与参与积分成正比 (individual weight = points / total points)")
        print("  3) 工龄加权: 中奖概率与工龄成正比 (individual weight = tenure / total tenure)")
        rule = WEIGHT_CHOICES.get(input("请选择加权方式 (1-3): ").strip())
        answer = input("是否允许重复中奖？(y/n): ").strip().lower()

        if quantity is None:
            print("错误：奖项数量必须为正整数。")
            return
        if rule is None:
            print("错误：无效的加权方式。")
            return
        if answer not in ("y", "n"):
            print("错误：请输入 y 或 n。")
            return
        try:
            self._rules.add_prize(name, quantity, rule, answer == "y")
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._rules_confirmed = False
        print("奖项已添加。")

    def _remove_prize(self):
        if not self._show_prize_list():
            return
        index = self._ask_int("请输入要删除的奖项序号: ")
        if index is None:
            print("错误：序号无效。")
            return
        try:
            removed = self._rules.remove_prize(index - 1)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._rules_confirmed = False
        print(f"已删除奖项“{removed['name']}”。")

    def _reorder_prizes(self):
        if not self._show_prize_list():
            return
        source = self._ask_int("请输入要移动的奖项序号: ")
        target = self._ask_int("请输入移动到的目标序号: ")
        if source is None or target is None:
            print("错误：序号必须为整数。")
            return
        try:
            self._rules.move_prize(source - 1, target - 1)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self._rules_confirmed = False
        print("奖项顺序已调整：")
        self._show_prize_list()

    def _confirm_rules(self):
        if self._rules.is_empty():
            print("请先添加至少一个奖项。")
            return
        for line in self._rules.summary_lines():
            print(line)
        answer = input("确认规则并进入抽奖流程？(y/n): ").strip().lower()
        if answer == "y":
            self._rules_confirmed = True
            print("规则已确认，可以执行抽奖。")
        else:
            self._rules_confirmed = False
            print("规则未确认。")

    # ----- 5. draw -----

    def _run_draw(self):
        if not self._require_employees():
            return
        if self._rules.is_empty():
            print("请先配置抽奖规则。")
            return
        if not self._rules_confirmed:
            print("请先在规则配置中确认抽奖规则。")
            return
        employees = self._employees.employees
        prizes = self._rules.get_prizes()
        try:
            results = self._engine.execute_lottery(employees, prizes)
        except ValueError as exc:
            print(f"抽奖失败：{exc}")
            return
        self._results = results
        self._display.set_results(results)
        print("\n抽奖完成！")
        self._display.display_results()

    # ----- 6-8. results / fairness / save -----

    def _view_results(self):
        if self._results is None:
            print("尚未执行抽奖，暂无结果。")
            return
        self._display.display_results()

    def _view_fairness(self):
        if self._results is None:
            print("尚未执行抽奖，无法生成公平性报告。")
            return
        self._display.display_fairness_report(self._employees.employees)

    def _save_report(self):
        if self._results is None:
            print("尚未执行抽奖，无可保存的结果。")
            return
        path = self._display.save_report(self._employees.employees)
        print(f"结果与公平性报告已保存至: {path}")
