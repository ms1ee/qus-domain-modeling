"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import (
    RuleConfigurator,
    WEIGHT_RULE_OPTIONS,
    WEIGHT_RULE_LABELS,
    MAX_PRIZES,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU_TEXT = """
========== 程乾道区1号抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览 / 查询员工
4. 配置抽奖规则并开始抽奖
5. 查看抽奖结果
6. 查看公平性报告
7. 保存抽奖结果与报告
0. 退出
=========================================="""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_int(prompt: str) -> int:
    while True:
        text = ask(prompt)
        try:
            return int(text)
        except ValueError:
            print("请输入有效的整数。")


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self) -> None:
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview_employees,
            "4": self._configure_and_draw,
            "5": self._show_results,
            "6": self._show_fairness,
            "7": self._save_report,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能: ")
            if choice == "0":
                print("感谢使用，再见！")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新选择。")
                continue
            try:
                handler()
            except (EmployeeImportError, ValueError) as error:
                print(f"错误：{error}")

    # ----------------------------------------------------- employee functions
    def _import_employees(self) -> None:
        path = ask("请输入员工名单文件路径（CSV/TXT）: ")
        employees = self.employee_manager.import_file(path)
        print(f"导入成功，共 {len(employees)} 条记录。")
        self._print_statistics()

    def _show_statistics(self) -> None:
        self._print_statistics()

    def _print_statistics(self) -> None:
        stats = self.employee_manager.get_statistics()
        print("\n---------- 名单统计 ----------")
        print(f"员工总人数: {stats['total']}")
        print("部门人数占比:")
        for dept, info in stats["departments"].items():
            print(f"  部门 {dept}: {info['count']} 人 ({info['ratio'] * 100:.2f}%)")
        print("参与积分分布:")
        print(f"  最大值: {stats['score_max']}")
        print(f"  最小值: {stats['score_min']}")
        print(f"  平均值: {stats['score_avg']:.2f}")
        print("-" * 30)

    def _preview_employees(self) -> None:
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        order = ask("工龄排序方式 (a=升序 / d=降序): ").lower()
        if order not in ("a", "d"):
            print("无效的排序方式。")
            return
        rows = self.employee_manager.preview_by_tenure(descending=(order == "d"))
        print(f"\n{'工号':<12}{'姓名':<12}{'积分':>8}{'工龄(月)':>10}")
        for row in rows:
            print(f"{row['employee_id']:<12}{row['name']:<12}{row['score']:>8}{row['tenure']:>10}")

        employee_id = ask("输入工号进行精确查询（直接回车跳过）: ")
        if employee_id:
            found = self.employee_manager.find_by_id(employee_id)
            if found:
                print(f"查询结果: 姓名={found['name']}, 工号={found['employee_id']}, "
                      f"部门={found['employee_id'][:2]}, 积分={found['score']}, "
                      f"工龄={found['tenure']}个月")
            else:
                print("未找到该工号的员工。")

    # ------------------------------------------------------------ draw flow
    def _configure_and_draw(self) -> None:
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        prizes = self._configure_rules()
        if not prizes:
            print("未配置任何奖项，已返回主菜单。")
            return
        print(self.rules.build_summary())
        if not ask_yes_no("确认开始抽奖"):
            print("已取消抽奖。")
            return
        self.results = self.engine.execute_lottery(
            self.employee_manager.employees, self.rules.get_prizes())
        self.display.set_results(self.results)
        print("\n抽奖完成，结果如下：")
        self.display.display_results()

    def _configure_rules(self):
        while True:
            print("\n---------- 奖项配置 ----------")
            print("1. 添加奖项")
            print("2. 查看当前奖项")
            print("3. 调整奖项顺序")
            print("4. 删除奖项")
            print("5. 完成配置")
            choice = ask("请选择: ")

            if choice == "1":
                self._add_prize()
            elif choice == "2":
                print(self.rules.build_summary())
            elif choice == "3":
                self._reorder_prize()
            elif choice == "4":
                self._remove_prize()
            elif choice == "5":
                if not self.rules.get_prizes():
                    print("请至少添加一个奖项。")
                    continue
                return self.rules.get_prizes()
            else:
                print("无效的选项。")

    def _add_prize(self) -> None:
        if len(self.rules.get_prizes()) >= MAX_PRIZES:
            print(f"最多只能设置{MAX_PRIZES}个奖项。")
            return
        name = ask("奖项名称: ")
        quantity = ask_int("奖项数量（正整数）: ")
        print("权重规则: 1=均匀加权  2=积分加权  3=工龄加权")
        choice = ask("请选择权重规则 (1/2/3): ")
        if choice not in WEIGHT_RULE_OPTIONS:
            print("无效的权重规则。")
            return
        allow_duplicate = ask_yes_no("是否允许重复中奖")
        prize = self.rules.add_prize(name, quantity,
                                     WEIGHT_RULE_OPTIONS[choice], allow_duplicate)
        print(f"已添加奖项：{prize['name']}（{WEIGHT_RULE_LABELS[prize['weight_rule']]}）")

    def _reorder_prize(self) -> None:
        prizes = self.rules.get_prizes()
        if len(prizes) < 2:
            print("奖项数量不足，无需调整顺序。")
            return
        index = ask_int("请输入要调整的奖项序号: ")
        direction = ask("上移(u) / 下移(d): ").lower()
        if direction not in ("u", "d"):
            print("无效的方向。")
            return
        moved = self.rules.move_prize(index - 1, -1 if direction == "u" else 1)
        print("调整成功。" if moved else "该奖项已在边界位置，无法继续移动。")

    def _remove_prize(self) -> None:
        if not self.rules.get_prizes():
            print("当前没有可删除的奖项。")
            return
        index = ask_int("请输入要删除的奖项序号: ")
        removed = self.rules.remove_prize(index - 1)
        print(f"已删除奖项：{removed['name']}")

    # ------------------------------------------------------- result functions
    def _show_results(self) -> None:
        if not self.display.has_results():
            print("尚未进行抽奖。")
            return
        self.display.display_results()

    def _show_fairness(self) -> None:
        if not self.display.has_results():
            print("尚未进行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_report(self) -> None:
        if not self.display.has_results():
            print("尚未进行抽奖，没有可保存的结果。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"抽奖结果与公平性报告已保存至：{path}")


def main() -> None:
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
