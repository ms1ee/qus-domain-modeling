"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeList, LotteryDataError
from modules.lottery_config import LotteryConfig, WEIGHT_RULE_HELP, WEIGHT_RULE_LABELS
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    return ask(prompt + " (y/n): ").lower() in ("y", "yes", "是")


class LotteryApp:
    def __init__(self):
        self.employee_list = EmployeeList()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------
    # Main menu
    # ------------------------------------------------------------------
    def run(self) -> None:
        actions = {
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
        while True:
            print()
            print("========== 抽奖系统 ==========")
            print("1. 导入员工名单")
            print("2. 查看名单统计")
            print("3. 预览员工（工龄前10条）")
            print("4. 按工号查询员工")
            print("5. 配置抽奖规则")
            print("6. 执行抽奖")
            print("7. 查看抽奖结果")
            print("8. 查看公平性报告")
            print("9. 保存结果与报告")
            print("0. 退出")
            choice = ask("请选择: ")
            if choice == "0":
                print("再见！")
                return
            action = actions.get(choice)
            if action is None:
                print("无效选择，请重试。")
                continue
            action()

    # ------------------------------------------------------------------
    # Employee list
    # ------------------------------------------------------------------
    def import_employees(self) -> None:
        path = ask("请输入员工名单文件路径 (CSV/TXT): ")
        try:
            count = self.employee_list.import_file(path)
        except (LotteryDataError, ValueError, OSError) as error:
            print(f"导入失败: {error}")
            print("导入已终止。")
            return
        print(f"导入成功，共 {count} 人。")
        print(self.employee_list.summary_text())

    def require_employees(self) -> bool:
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return False
        return True

    def show_statistics(self) -> None:
        if not self.require_employees():
            return
        print(self.employee_list.summary_text())

    def preview_employees(self) -> None:
        if not self.require_employees():
            return
        order = ask("排序方式 (1: 工龄升序, 2: 工龄降序) [默认2]: ")
        descending = order != "1"
        records = self.employee_list.preview(descending=descending)
        print(f"{'序号':<4}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':>8}{'在职月数':>10}")
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:<4}{employee['name']:<12}{employee['employee_id']:<12}"
                f"{EmployeeList.department_code(employee['employee_id']):<6}"
                f"{employee['score']:>8}{employee['tenure']:>10}"
            )

    def query_employee(self) -> None:
        if not self.require_employees():
            return
        employee_id = ask("请输入工号: ")
        employee = self.employee_list.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号的员工。")
            return
        print(f"姓名: {employee['name']}")
        print(f"工号: {employee['employee_id']}")
        print(f"部门: {EmployeeList.department_code(employee['employee_id'])}")
        print(f"参与积分: {employee['score']}")
        print(f"在职月数: {employee['tenure']}")

    # ------------------------------------------------------------------
    # Rule configuration
    # ------------------------------------------------------------------
    def configure_rules(self) -> None:
        while True:
            print()
            print("---------- 抽奖规则配置 ----------")
            print("1. 添加奖项")
            print("2. 调整奖项顺序")
            print("3. 删除奖项")
            print("4. 查看规则摘要并确认")
            print("0. 返回上级菜单")
            choice = ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.reorder_prizes()
            elif choice == "3":
                self.remove_prize()
            elif choice == "4":
                if self.confirm_rules():
                    return
            else:
                print("无效选择，请重试。")

    def show_prize_list(self) -> None:
        if not self.config.prizes:
            print("当前没有奖项。")
            return
        for position, prize in enumerate(self.config.prizes, start=1):
            print(
                f"{position}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )

    def add_prize(self) -> None:
        if self.config.total_prizes >= self.config.MAX_PRIZES:
            print(f"最多只能设置 {self.config.MAX_PRIZES} 个奖项。")
            return
        name = ask("奖项名称: ")
        quantity_text = ask("奖项数量（正整数）: ")
        print("权重规则说明:")
        print(WEIGHT_RULE_HELP)
        print("1. 均匀加权  2. 积分加权  3. 工龄加权")
        rule_choice = ask("请选择权重规则: ")
        if rule_choice not in WEIGHT_CHOICES:
            print("权重规则选择无效。")
            return
        allow_duplicate = ask_yes_no("是否允许重复中奖")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("奖项数量必须为正整数。")
            return
        try:
            self.config.add_prize(name, quantity, WEIGHT_CHOICES[rule_choice], allow_duplicate)
        except ValueError as error:
            print(f"添加失败: {error}")
            return
        print("奖项添加成功。")

    def reorder_prizes(self) -> None:
        if self.config.total_prizes < 2:
            print("至少需要两个奖项才能调整顺序。")
            return
        self.show_prize_list()
        try:
            source = int(ask("请输入要移动的奖项序号: "))
            target = int(ask("请输入目标序号: "))
            self.config.move_prize(source - 1, target - 1)
        except ValueError as error:
            print(f"调整失败: {error}")
            return
        print("奖项顺序已调整。")
        self.show_prize_list()

    def remove_prize(self) -> None:
        self.show_prize_list()
        if not self.config.prizes:
            return
        try:
            index = int(ask("请输入要删除的奖项序号: "))
            self.config.remove_prize(index - 1)
        except ValueError as error:
            print(f"删除失败: {error}")
            return
        print("奖项已删除。")

    def confirm_rules(self) -> bool:
        if not self.config.prizes:
            print("请先添加奖项。")
            return False
        print(self.config.summary_text())
        if self.config.repeat_winner_risk():
            print("警告: 存在重复中奖风险，同一员工可能获得多个奖项。")
        if ask_yes_no("确认以上规则并进入抽奖流程"):
            self.config.confirm()
            print("规则已确认。")
            return True
        return False

    # ------------------------------------------------------------------
    # Draw and results
    # ------------------------------------------------------------------
    def run_draw(self) -> None:
        if not self.require_employees():
            return
        if not self.config.confirmed:
            print("请先在抽奖规则配置中查看并确认规则。")
            if not self.confirm_rules():
                return
        try:
            results = self.engine.execute_lottery(
                self.employee_list.employees, self.config.to_engine_prizes()
            )
        except ValueError as error:
            print(f"抽奖失败: {error}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("抽奖完成。")

    def view_results(self) -> None:
        if not self.has_results:
            print("尚未执行抽奖。")
            return
        self.display.display_results()

    def view_fairness_report(self) -> None:
        if not self.has_results:
            print("尚未执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self) -> None:
        if not self.has_results:
            print("尚未执行抽奖，无可保存的结果。")
            return
        try:
            path = self.display.save_report(self.employee_list.employees)
        except OSError as error:
            print(f"保存失败: {error}")
            return
        print(f"结果与公平性报告已保存至: {path}")


def main() -> None:
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n已退出。")


if __name__ == "__main__":
    main()
