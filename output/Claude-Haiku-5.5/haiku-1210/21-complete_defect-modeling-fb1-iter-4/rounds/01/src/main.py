"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import LotteryRuleConfig, MAX_PRIZES, WEIGHT_LABELS
from modules.result_display import ResultDisplay
from utils.console import ask, ask_int, ask_yes_no
from utils.file_utils import FileUtils

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive menu controller tying all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule = LotteryRuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_drawn = False

    def run(self) -> None:
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.view_fairness_report,
            "9": self.save_results,
        }
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            self.print_menu()
            choice = ask("请选择操作: ")
            if choice == "0":
                print("再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新输入。")
                continue
            handler()

    @staticmethod
    def print_menu() -> None:
        print("\n==================== 主菜单 ====================")
        print("1. 导入员工名单")
        print("2. 名单统计信息")
        print("3. 名单预览（前10条，按在职月数排序）")
        print("4. 按工号查询员工")
        print("5. 配置抽奖规则")
        print("6. 执行抽奖")
        print("7. 查看抽奖结果")
        print("8. 查看公平性报告")
        print("9. 保存抽奖结果与报告")
        print("0. 退出")
        print("================================================")

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("错误：尚未导入员工名单，请先执行“导入员工名单”。")
            return False
        return True

    def _require_drawn(self) -> bool:
        if not self.has_drawn:
            print("提示：尚未执行抽奖。")
            return False
        return True

    # ---------------------------------------------------------- menu handlers
    def import_employees(self) -> None:
        path = ask("请输入名单文件路径 (CSV/TXT): ")
        if not path:
            print("错误：文件路径不能为空。")
            return
        try:
            employees = self.employee_manager.import_file(path)
        except ImportFormatError as exc:
            print(str(exc))
            return
        except (FileNotFoundError, ValueError) as exc:
            print(f"错误：{exc}")
            return
        print(f"名单导入成功，共 {len(employees)} 人。")
        self.employee_manager.print_summary()

    def show_statistics(self) -> None:
        if self._require_employees():
            self.employee_manager.print_summary()

    def preview_employees(self) -> None:
        if not self._require_employees():
            return
        descending = ask_yes_no("按在职月数降序显示? (y=降序 / n=升序)")
        self.employee_manager.print_preview(descending=descending)

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = ask("请输入要查询的工号: ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号对应的员工。")
            return
        print("\n===== 员工信息 =====")
        print(f"姓名: {employee['name']}")
        print(f"工号: {employee['employee_id']}")
        print(f"部门: {employee['employee_id'][:2]}")
        print(f"参与积分: {employee['score']}")
        print(f"在职月数: {employee['tenure']}")

    def configure_rules(self) -> None:
        while True:
            print("\n" + self.rule.summary_text())
            print("\n1. 添加奖项")
            print("2. 删除奖项")
            print("3. 调整奖项顺序")
            print("4. 完成配置并确认规则")
            print("0. 返回主菜单")
            choice = ask("请选择: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                if not self.rule.prizes:
                    print("错误：请至少添加一个奖项。")
                    continue
                if ask_yes_no("确认以上规则并进入抽奖流程?"):
                    self.rule.confirm()
                    print("抽奖规则已确认。请选择“执行抽奖”开始抽奖。")
                    return
            elif choice == "0":
                return
            else:
                print("无效选项，请重新输入。")

    def _add_prize(self) -> None:
        if len(self.rule.prizes) >= MAX_PRIZES:
            print(f"错误：最多只能设置 {MAX_PRIZES} 个奖项。")
            return
        name = ask("奖项名称: ")
        quantity = ask_int("奖项数量 (正整数): ", minimum=1)
        print("权重规则: 1. 均等权重  2. 积分权重(按参与积分)  3. 工龄权重(按在职月数)")
        weight_choice = ""
        while weight_choice not in WEIGHT_CHOICES:
            weight_choice = ask("请选择权重规则 (1/2/3): ")
        allow_duplicate = ask_yes_no("是否允许重复中奖?")
        try:
            self.rule.add_prize(name, quantity, WEIGHT_CHOICES[weight_choice], allow_duplicate)
            print("奖项添加成功。")
        except ValueError as exc:
            print(f"错误：{exc}")

    def _remove_prize(self) -> None:
        if not self.rule.prizes:
            print("当前没有可删除的奖项。")
            return
        index = ask_int("请输入要删除的奖项序号: ", minimum=1)
        try:
            removed = self.rule.remove_prize(index - 1)
            print(f"已删除奖项: {removed['name']}")
        except ValueError as exc:
            print(f"错误：{exc}")

    def _move_prize(self) -> None:
        if len(self.rule.prizes) < 2:
            print("奖项数量不足，无法调整顺序。")
            return
        source = ask_int("请输入要移动的奖项序号: ", minimum=1)
        target = ask_int("请输入移动到的目标序号: ", minimum=1)
        try:
            self.rule.move_prize(source - 1, target - 1)
            print("奖项顺序已调整。")
        except ValueError as exc:
            print(f"错误：{exc}")

    def run_draw(self) -> None:
        if not self._require_employees():
            return
        if not self.rule.user_confirmed:
            print("错误：请先配置并确认抽奖规则（菜单 5）。")
            return
        try:
            results = self.engine.execute_lottery(
                self.employee_manager.employees, self.rule.to_engine_prizes()
            )
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        self.display.set_results(results)
        self.has_drawn = True
        print("\n抽奖完成。")
        self.display.display_results()

    def view_results(self) -> None:
        if self._require_drawn():
            self.display.display_results()

    def view_fairness_report(self) -> None:
        if not self._require_employees() or not self._require_drawn():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self._require_employees() or not self._require_drawn():
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果与公平性报告已保存至: {path}")


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
