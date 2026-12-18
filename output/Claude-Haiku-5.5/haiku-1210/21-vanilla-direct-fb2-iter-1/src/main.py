"""Entry point: interactive command-line interface for the lottery system."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig, WEIGHT_CHOICES, WEIGHT_RULE_LABELS, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========== 程庆道1区抽奖系统 ==========
1. 导入员工名单
2. 名单统计信息
3. 名单预览（按在职月数）
4. 按工号查询员工
5. 配置抽奖规则
6. 调整奖项顺序
7. 执行抽奖
8. 查看抽奖结果
9. 查看公平性报告
10. 保存结果到文件
0. 退出
"""


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return "0"


def ask_yes_no(prompt: str) -> bool:
    return ask(prompt + " (y/n): ").lower() in ("y", "yes")


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.drawn = False

    def run(self) -> None:
        handlers = {
            "1": self.import_list,
            "2": self.manager.print_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_rules,
            "6": self.reorder_prizes,
            "7": self.draw,
            "8": self.display.display_results,
            "9": self.show_fairness,
            "10": self.save,
        }
        while True:
            print(MENU)
            choice = ask("请选择操作：")
            if choice in ("0", ""):
                print("已退出。")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            try:
                handler()
            except (ValueError, OSError) as exc:
                print(f"操作失败：{exc}")

    def import_list(self) -> None:
        path = ask("请输入员工名单文件路径（CSV/TXT）：")
        try:
            count = self.manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(f"导入终止：{exc}")
            return
        self.drawn = False
        self.display.set_results({})
        print(f"导入成功，共 {count} 人。")
        self.manager.print_summary()

    def preview(self) -> None:
        order = ask("排序方式 1-升序 2-降序（默认2）：")
        self.manager.print_preview(descending=(order != "1"))

    def query(self) -> None:
        employee_id = ask("请输入工号：")
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号的员工。")
            return
        print(
            f"姓名：{employee['name']}，工号：{employee['employee_id']}，"
            f"参与积分：{employee['score']}，在职月数：{employee['tenure']}"
        )

    def configure_rules(self) -> None:
        while True:
            print("\n当前抽奖规则：")
            print(self.rules.summary_text() if len(self.rules) else "（暂无奖项）")
            print("1. 添加奖项  2. 删除奖项  3. 完成配置")
            choice = ask("请选择：")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                if not len(self.rules):
                    print("请至少配置一个奖项。")
                    continue
                break
            else:
                print("无效选项。")
        print("\n规则配置完成：")
        print(self.rules.summary_text())

    def _add_prize(self) -> None:
        if len(self.rules) >= MAX_PRIZES:
            print(f"最多只能设置{MAX_PRIZES}个奖项。")
            return
        name = ask("奖项名称：")
        quantity_text = ask("奖项数量（正整数）：")
        if not quantity_text.isdigit():
            print("奖项数量必须为正整数。")
            return
        print("权重规则：1-均匀加权  2-积分加权  3-在职月数加权")
        weight_rule = WEIGHT_CHOICES.get(ask("请选择权重规则（1/2/3）："))
        if weight_rule is None:
            print("权重规则无效。")
            return
        allow_duplicate = ask_yes_no("是否允许重复中奖")
        try:
            self.rules.add_prize(name, int(quantity_text), weight_rule, allow_duplicate)
            print("奖项添加成功。")
        except ValueError as exc:
            print(f"添加失败：{exc}")

    def _remove_prize(self) -> None:
        if not len(self.rules):
            print("暂无奖项可删除。")
            return
        text = ask("请输入要删除的奖项序号：")
        if not text.isdigit():
            print("序号无效。")
            return
        try:
            self.rules.remove_prize(int(text) - 1)
            print("奖项已删除。")
        except ValueError as exc:
            print(f"删除失败：{exc}")

    def reorder_prizes(self) -> None:
        if len(self.rules) < 2:
            print("奖项数量不足，无需调整顺序。")
            return
        print(self.rules.summary_text())
        text = ask("请输入新的奖项顺序（如 2,1,3）：")
        try:
            order = [int(x.strip()) - 1 for x in text.split(",")]
            self.rules.reorder(order)
            print("奖项顺序已更新。")
        except ValueError as exc:
            print(f"调整失败：{exc}")

    def draw(self) -> None:
        if not self.manager.is_loaded():
            print("请先导入员工名单。")
            return
        if not len(self.rules):
            print("请先配置抽奖规则。")
            return
        print("\n抽奖规则确认：")
        print(self.rules.summary_text())
        if not ask_yes_no("确认规则并开始抽奖"):
            print("已取消抽奖。")
            return
        results = self.engine.execute_lottery(self.manager.employees, self.rules.get_prizes())
        self.display.set_results(results)
        self.drawn = True
        print("抽奖全部完成。")

    def show_fairness(self) -> None:
        if not self.drawn:
            print("尚未执行抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save(self) -> None:
        if not self.drawn:
            print("尚未执行抽奖，无结果可保存。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"结果已保存至：{path}")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
