"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

# Make the packages under src/ importable when run as "python src/main.py".
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

MENU_TEXT = """
==== 承青道1区抽奖系统 ====
1. 导入员工名单
2. 名单统计信息
3. 名单预览 / 工号查询
4. 配置抽奖规则
5. 开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果与报告
0. 退出
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    """Read a stripped line of user input."""
    return input(prompt).strip()


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ------------------------------------------------------------------ main loop
    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.configure_rules,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能：")
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新输入。")
                continue
            handler()

    # ------------------------------------------------------------ employee list
    def import_employees(self):
        path = ask("请输入名单文件路径（CSV/TXT）：").strip('"').strip("'")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        except (OSError, ValueError) as exc:
            print(f"导入失败：{exc}")
            return
        print(f"成功导入 {count} 条记录。")
        self.display.set_results({})
        self.show_statistics()

    def show_statistics(self):
        if not self.employee_manager.has_data():
            print("尚未导入员工名单。")
            return
        stats = self.employee_manager.statistics()
        print(f"总人数：{stats['total']}")
        print("部门人数占比：")
        for dept, info in stats["departments"].items():
            print(f"  部门 {dept}：{info['count']} 人（{info['ratio'] * 100:.2f}%）")
        score = stats["score"]
        print(
            f"参与积分 最高：{score['max']}  最低：{score['min']}  "
            f"平均：{score['avg']:.2f}"
        )

    def preview_employees(self):
        if not self.employee_manager.has_data():
            print("尚未导入员工名单。")
            return
        order_choice = ask("排序方式：1 工龄升序  2 工龄降序（默认升序）：")
        order = "desc" if order_choice == "2" else "asc"
        rows = self.employee_manager.preview(order)
        print(f"\n工龄排序预览（前 {len(rows)} 条，{'降序' if order == 'desc' else '升序'}）")
        print(f"{'序号':>4}  {'姓名':<10} {'工号':<12} {'部门':<4} {'积分':>6} {'在职(月)':>8}")
        for index, emp in enumerate(rows, start=1):
            print(
                f"{index:>4}  {emp['name']:<10} {emp['employee_id']:<12} "
                f"{emp['employee_id'][:2]:<4} {emp['score']:>6} {emp['tenure']:>8}"
            )
        print()
        query = ask("请输入工号进行精确查询（回车跳过）：")
        if query:
            record = self.employee_manager.query(query)
            if record is None:
                print(f"未找到工号 {query} 的员工。")
            else:
                print(
                    f"查询结果：姓名 {record['name']} | 工号 {record['employee_id']} | "
                    f"部门 {record['employee_id'][:2]} | 积分 {record['score']} | "
                    f"在职 {record['tenure']} 个月"
                )

    # ------------------------------------------------------------ rule config
    def configure_rules(self):
        while True:
            self._print_prizes()
            print("1. 添加奖项  2. 删除奖项  3. 调整奖项顺序  0. 完成配置")
            choice = ask("请选择：")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            elif choice == "0":
                break
            else:
                print("无效选项，请重新输入。")

    def _print_prizes(self):
        prizes = self.rule_config.prizes
        print("\n当前奖项列表：")
        if not prizes:
            print("  （暂无奖项）")
        for index, prize in enumerate(prizes, start=1):
            dup = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            print(
                f"  {index}. {prize['name']} | 数量 {prize['quantity']} | "
                f"权重 {WEIGHT_RULE_LABELS[prize['weight_rule']]} | {dup}"
            )
        print()

    def _add_prize(self):
        name = ask("奖项名称：")
        quantity_text = ask("奖项数量（正整数）：")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("奖项数量必须为正整数。")
            return
        print("权重规则：1 均等权重  2 积分权重  3 工龄权重")
        weight_choice = ask("请选择权重规则：")
        weight_rule = WEIGHT_CHOICES.get(weight_choice)
        if weight_rule is None:
            print("无效的权重规则。")
            return
        allow_text = ask("是否允许重复中奖？(y/n)：").lower()
        allow_duplicate = allow_text in ("y", "yes")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
            print("奖项添加成功。")
        except RuleConfigError as exc:
            print(f"添加失败：{exc}")

    def _remove_prize(self):
        index = self._ask_index("请输入要删除的奖项序号：")
        if index is None:
            return
        try:
            self.rule_config.remove_prize(index)
            print("奖项已删除。")
        except RuleConfigError as exc:
            print(f"删除失败：{exc}")

    def _move_prize(self):
        from_index = self._ask_index("请输入要调整的奖项序号：")
        if from_index is None:
            return
        to_index = self._ask_index("请输入调整到的目标序号：")
        if to_index is None:
            return
        try:
            self.rule_config.move_prize(from_index, to_index)
            print("奖项顺序已调整。")
        except RuleConfigError as exc:
            print(f"调整失败：{exc}")

    def _ask_index(self, prompt):
        text = ask(prompt)
        try:
            return int(text) - 1
        except ValueError:
            print("序号必须为整数。")
            return None

    # ------------------------------------------------------------ draw
    def run_draw(self):
        if not self.employee_manager.has_data():
            print("请先导入员工名单。")
            return
        if not self.rule_config.has_prizes():
            print("请先配置抽奖规则。")
            return
        print(self.rule_config.summary_text(len(self.employee_manager.employees)))
        if ask("确认开始抽奖？(y/n)：").lower() not in ("y", "yes"):
            print("已取消抽奖。")
            return
        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rule_config.prizes,
        )
        self.display.set_results(results)
        print("抽奖完成。")
        self.display.display_results()

    def view_results(self):
        if not self.display.has_results():
            print("暂无抽奖结果，请先开始抽奖。")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self.employee_manager.has_data():
            print("尚未导入员工名单。")
            return
        if not self.display.has_results():
            print("暂无抽奖结果，请先开始抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.employee_manager.has_data():
            print("尚未导入员工名单。")
            return
        if not self.display.has_results():
            print("暂无抽奖结果，请先开始抽奖。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果与公平性报告已保存至：{path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
