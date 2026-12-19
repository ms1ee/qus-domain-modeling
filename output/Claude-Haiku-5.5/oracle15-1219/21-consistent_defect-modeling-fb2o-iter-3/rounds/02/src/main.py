"""Entry point: interactive command-line interface of the lottery system."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


MAX_PRIZES = 5
RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
RULE_LABELS = {
    "equal": "统一权重（等概率）",
    "score": "积分权重（积分越低概率越高）",
    "tenure": "工龄权重（工龄越长概率越高）",
}
MENU_TEXT = """
========== 成青岛地区一号抽奖系统 ==========
1. 导入员工名单
2. 名单统计信息
3. 预览名单（按工龄排序前10条）
4. 按工号查询员工
5. 配置奖项并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果为TXT文件
0. 退出
============================================"""


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.prizes = []

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        print("欢迎使用成青岛地区一号抽奖系统")
        while True:
            print(MENU_TEXT)
            choice = self._ask("请选择功能：")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview_employees()
            elif choice == "4":
                self.query_employee()
            elif choice == "5":
                self.configure_and_draw()
            elif choice == "6":
                self.view_results()
            elif choice == "7":
                self.view_fairness_report()
            elif choice == "8":
                self.save_results()
            elif choice == "0":
                print("感谢使用，再见！")
                break
            else:
                print("无效选项，请重新选择。")

    def _ask(self, prompt):
        return input(prompt).strip()

    def _confirm(self, prompt):
        return self._ask(f"{prompt} (y/n)：").lower() in ("y", "yes", "是")

    # ------------------------------------------------------------------
    # Employee list management
    # ------------------------------------------------------------------
    def import_employees(self):
        path = self._ask("请输入名单文件路径（CSV或TXT）：").strip('"').strip("'")
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        except (OSError, ValueError) as exc:
            print(f"导入失败：无法读取文件（{exc}）")
            return
        print(f"导入成功，共导入 {len(employees)} 人。")
        self.show_statistics()

    def show_statistics(self):
        summary = self.employee_manager.summarize()
        if summary is None:
            print("尚未导入员工名单。")
            return
        print(f"员工总人数：{summary['total']}")
        print("部门人数占比（部门为工号前两位）：")
        for code, count, ratio in summary["departments"]:
            print(f"  部门 {code}：{count} 人（{ratio * 100:.2f}%）")
        print(
            f"参与积分 - 最大值：{summary['points_max']}，最小值：{summary['points_min']}，"
            f"平均值：{summary['points_avg']:.2f}"
        )

    def preview_employees(self):
        if not self.employee_manager.employees:
            print("尚未导入员工名单。")
            return
        order = self._ask("排序方式：1. 工龄升序  2. 工龄降序（默认降序）：")
        descending = order != "1"
        records = self.employee_manager.preview_by_tenure(descending=descending)
        print(f"工龄{'降序' if descending else '升序'}预览（前{len(records)}条）：")
        self._print_employee_table(records)

    def query_employee(self):
        if not self.employee_manager.employees:
            print("尚未导入员工名单。")
            return
        employee_id = self._ask("请输入要查询的工号：")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        self._print_employee_table([employee])

    @staticmethod
    def _print_employee_table(records):
        print(f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'参与积分':<10}{'工龄(月)':<10}")
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:<6}{employee['name']:<12}{employee['employee_id']:<12}"
                f"{EmployeeManager.department_code(employee['employee_id']):<6}"
                f"{employee['score']:<10}{employee['tenure']:<10}"
            )

    # ------------------------------------------------------------------
    # Lottery rule configuration and draw
    # ------------------------------------------------------------------
    def configure_and_draw(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        prizes = list(self.prizes)
        while True:
            self._show_prizes(prizes)
            print("1. 添加奖项  2. 调整奖项顺序  3. 删除奖项  4. 完成配置并确认  0. 返回主菜单")
            operation = self._ask("请选择操作：")
            if operation == "1":
                self._add_prize(prizes)
            elif operation == "2":
                self._reorder_prize(prizes)
            elif operation == "3":
                self._remove_prize(prizes)
            elif operation == "4":
                if not prizes:
                    print("至少需要配置一个奖项。")
                    continue
                if self._review_rules(prizes):
                    self.prizes = list(prizes)
                    self._run_draw(prizes)
                    return
            elif operation == "0":
                return
            else:
                print("无效选项。")

    def _show_prizes(self, prizes):
        print("\n当前奖项列表（抽奖顺序）：")
        if not prizes:
            print("  （暂无奖项）")
            return
        for index, prize in enumerate(prizes, start=1):
            print(
                f"  {index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重规则：{RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )

    def _add_prize(self, prizes):
        if len(prizes) >= MAX_PRIZES:
            print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return
        name = self._ask("奖项名称：")
        if not name:
            print("奖项名称不能为空。")
            return
        if any(prize["name"] == name for prize in prizes):
            print("奖项名称必须唯一。")
            return
        quantity_text = self._ask("奖项数量（正整数）：")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("奖项数量必须为整数。")
            return
        if quantity <= 0:
            print("奖项数量必须为正整数。")
            return
        print("权重规则：1. 统一权重  2. 积分权重  3. 工龄权重")
        rule_choice = self._ask("请选择权重规则：")
        if rule_choice not in RULE_OPTIONS:
            print("无效的权重规则。")
            return
        allow_duplicate = self._confirm("是否允许重复中奖")
        prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": RULE_OPTIONS[rule_choice],
            "allow_duplicate": allow_duplicate,
        })
        print(f"已添加奖项：{name}")

    def _reorder_prize(self, prizes):
        if len(prizes) < 2:
            print("奖项数量不足，无法调整顺序。")
            return
        try:
            source = int(self._ask("请输入要移动的奖项序号：")) - 1
            target = int(self._ask("请输入移动到的目标序号：")) - 1
        except ValueError:
            print("序号必须为整数。")
            return
        if not (0 <= source < len(prizes)) or not (0 <= target < len(prizes)):
            print("序号超出范围。")
            return
        prize = prizes.pop(source)
        prizes.insert(target, prize)
        print("奖项顺序已调整。")

    def _remove_prize(self, prizes):
        if not prizes:
            print("暂无可删除的奖项。")
            return
        try:
            index = int(self._ask("请输入要删除的奖项序号：")) - 1
        except ValueError:
            print("序号必须为整数。")
            return
        if not (0 <= index < len(prizes)):
            print("序号超出范围。")
            return
        removed = prizes.pop(index)
        print(f"已删除奖项：{removed['name']}")

    def _review_rules(self, prizes):
        print("\n========== 抽奖规则摘要 ==========")
        self._show_prizes(prizes)
        print(f"奖项总数：{len(prizes)}")
        risk = any(prize["allow_duplicate"] for prize in prizes)
        if risk:
            print("提醒：存在重复中奖风险，部分奖项允许同一员工重复中奖。")
        else:
            print("未发现重复中奖风险。")
        print("==================================")
        return self._confirm("确认以上规则并开始抽奖")

    def _run_draw(self, prizes):
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"抽奖配置错误：{exc}")
            return
        self.display.set_results(results)
        for warning in self.engine.warnings:
            print(f"提示：{warning}")
        print("抽奖完成。可通过菜单查看结果、公平性报告或保存文件。")

    # ------------------------------------------------------------------
    # Results, fairness and export
    # ------------------------------------------------------------------
    def view_results(self):
        if not self.display.results:
            print("尚未进行抽奖，暂无结果。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.display.results:
            print("尚未进行抽奖，暂无公平性报告。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.display.results:
            print("尚未进行抽奖，无法保存结果。")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"结果已保存至：{path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
