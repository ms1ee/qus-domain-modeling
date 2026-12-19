"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import (
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    LotteryRuleConfigurator,
    RuleConfigError,
)
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n输入结束，程序退出。")


def ask_yes_no(prompt):
    return ask(f"{prompt} (y/n): ").lower() in ("y", "yes", "是")


class LotteryApp:
    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule = LotteryRuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.results = None

    # ------------------------------------------------------------- menu
    def run(self):
        actions = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_rules,
            "6": self._run_draw,
            "7": self._view_results,
            "8": self._fairness_report,
            "9": self._save_report,
        }
        while True:
            print("\n========== 成都市青白江区 第一抽奖系统 ==========")
            print("1. 导入员工名单")
            print("2. 查看名单统计摘要")
            print("3. 预览员工（按工龄排序前10条）")
            print("4. 按工号查询员工")
            print("5. 配置抽奖规则")
            print("6. 执行抽奖")
            print("7. 查看抽奖结果")
            print("8. 查看公平性报告")
            print("9. 保存结果与报告（TXT）")
            print("0. 退出")
            choice = ask("请选择操作: ")
            if choice == "0":
                print("再见！")
                return
            action = actions.get(choice)
            if action is None:
                print("无效选择，请重新输入。")
                continue
            action()

    # ----------------------------------------------------------- actions
    def _import_list(self):
        path = ask("请输入员工名单文件路径（CSV/文本）: ")
        try:
            self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败: {exc}")
            return
        print(f"导入成功，共 {len(self.employee_manager.employees)} 条记录。")
        self._show_summary()

    def _show_summary(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        try:
            summary = self.employee_manager.build_summary()
        except EmployeeImportError as exc:
            print(str(exc))
            return
        print(f"总人数: {summary['total']}")
        print("部门人数占比:")
        for dept, count in summary["department_counts"].items():
            ratio = summary["department_ratios"][dept] * 100
            print(f"  部门 {dept}: {count} 人 ({ratio:.2f}%)")
        print(f"参与积分 - 最大值: {summary['max_points']}, "
              f"最小值: {summary['min_points']}, 平均值: {summary['average_points']:.2f}")

    def _preview(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        order = ask("排序方式 (1=工龄升序, 2=工龄降序) [默认1]: ")
        descending = order == "2"
        rows = self.employee_manager.preview(descending=descending, limit=10)
        print("工号 | 姓名 | 参与积分 | 工龄(月)")
        for emp in rows:
            print(f"{emp['employee_id']} | {emp['name']} | {emp['score']} | {emp['tenure']}")

    def _query(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        employee_id = ask("请输入工号: ")
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print("未找到该工号对应的员工。")
            return
        print(f"姓名: {emp['name']}, 工号: {emp['employee_id']}, 部门: {emp['department']}, "
              f"参与积分: {emp['score']}, 工龄(月): {emp['tenure']}")

    def _configure_rules(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        self.rule = LotteryRuleConfigurator()

        while self.rule.total_prizes < MAX_PRIZES:
            if not ask_yes_no(f"是否添加奖项 (当前 {self.rule.total_prizes}/{MAX_PRIZES})?"):
                break
            name = ask("奖项名称（唯一）: ")
            quantity = ask("奖项数量（正整数）: ")
            print("权重规则:")
            for key, rule in WEIGHT_CHOICES.items():
                print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
            print("  说明: 统一权重—每人等概率；积分权重—概率与参与积分成正比；"
                  "工龄权重—概率与工龄成正比（个人权重=个人指标/总指标）")
            weight_choice = ask("请选择权重规则 [1/2/3]: ")
            allow_repeat = ask_yes_no("是否允许重复中奖（中奖者可参与后续奖项）?")
            if weight_choice not in WEIGHT_CHOICES:
                print("权重规则选择无效，本奖项未添加。")
                continue
            try:
                self.rule.add_prize(name, quantity, WEIGHT_CHOICES[weight_choice], allow_repeat)
            except RuleConfigError as exc:
                print(f"添加失败: {exc}")

        if self.rule.total_prizes == 0:
            print("未配置任何奖项。")
            return

        if ask_yes_no("是否调整奖项顺序?"):
            try:
                from_pos = int(ask("请输入要移动的奖项序号: "))
                to_pos = int(ask("请输入移动到的目标序号: "))
                self.rule.move_prize(from_pos - 1, to_pos - 1)
            except (ValueError, RuleConfigError) as exc:
                print(f"调整失败: {exc}")

        print(self.rule.build_summary())
        if self.rule.total_quantity() > len(self.employee_manager.employees):
            print("警告: 中奖名额总数超过员工人数，部分奖项可能无法完成抽取。")
        if self.rule.has_repeat_winner_risk():
            print("提醒: 存在重复中奖风险，请确认是否继续。")

        if ask_yes_no("确认以上规则并进入抽奖流程?"):
            self.rule.confirm()
            print("规则已确认，可以执行抽奖。")
        else:
            print("规则未确认，请重新配置。")

    def _run_draw(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        if not self.rule.confirmed:
            print("请先配置并确认抽奖规则。")
            return
        try:
            self.results = self.engine.execute_lottery(
                self.employee_manager.employees,
                self.rule.to_engine_prizes(),
            )
        except ValueError as exc:
            print(f"抽奖失败: {exc}")
            return
        self.display.set_results(self.results)
        print("抽奖完成。")

    def _view_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def _fairness_report(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_report(self):
        if self.results is None:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果与报告已保存至: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
