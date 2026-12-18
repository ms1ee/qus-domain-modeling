import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportFormatError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

TITLE = "Cheng Qingdao District 1 Lottery System"
PREVIEW_SIZE = 10


class LotterySystem:
    """Command-line controller that ties all modules together."""

    def __init__(self, input_func=input, output=print):
        self._input = input_func
        self._print = output
        self._employee_manager = EmployeeManager()
        self._rule_config = RuleConfigurator()
        self._engine = LotteryEngine()
        self._display = ResultDisplay()
        self._has_results = False

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        self._print("=" * 60)
        self._print(TITLE)
        self._print("=" * 60)
        if not self._import_employees():
            return 1

        while True:
            self._print_menu()
            choice = self._ask("请选择功能: ").strip()
            if choice == "1":
                self._show_summary()
            elif choice == "2":
                self._preview()
            elif choice == "3":
                self._query_employee()
            elif choice == "4":
                self._run_lottery()
            elif choice == "5":
                self._view_results()
            elif choice == "6":
                self._show_fairness()
            elif choice == "7":
                self._save_results()
            elif choice == "0":
                self._print("程序已退出。")
                return 0
            else:
                self._print("无效选项，请重新输入。")

    def _print_menu(self):
        self._print("")
        self._print("---------------- 主菜单 ----------------")
        self._print("1. 查看名单统计摘要")
        self._print("2. 预览名单（司龄排序前10条）")
        self._print("3. 按员工编号查询")
        self._print("4. 配置抽奖规则并开始抽奖")
        self._print("5. 查看抽奖结果")
        self._print("6. 查看公平性报告")
        self._print("7. 保存抽奖结果与报告")
        self._print("0. 退出")
        self._print("----------------------------------------")

    def _ask(self, prompt):
        return self._input(prompt)

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def _import_employees(self):
        path = self._ask("请输入员工名单文件路径（CSV/文本）: ").strip().strip('"')
        if not path:
            self._print("导入失败：未输入文件路径，导入已终止。")
            return False
        try:
            summary = self._employee_manager.import_file(path)
        except FileNotFoundError:
            self._print(f"导入失败：文件不存在：{path}，导入已终止。")
            return False
        except ImportFormatError as exc:
            self._print(f"导入失败：{exc} 导入已终止。")
            return False
        except OSError as exc:
            self._print(f"导入失败：无法读取文件（{exc}），导入已终止。")
            return False

        self._print(f"导入成功，共 {summary['total']} 人。")
        self._print_summary(summary)
        return True

    # ------------------------------------------------------------------ #
    # Summary / preview / query
    # ------------------------------------------------------------------ #
    def _show_summary(self):
        self._print_summary(self._employee_manager.build_summary())

    def _print_summary(self, summary):
        self._print("")
        self._print("========== 名单统计摘要 ==========")
        self._print(f"人员总数: {summary['total']}")
        self._print("部门人数占比（取工号前两位）:")
        for dept in summary["departments"]:
            self._print(
                f"  部门 {dept['code']}: {dept['headcount']} 人 "
                f"({dept['ratio'] * 100:.2f}%)"
            )
        self._print("参与积分分布:")
        self._print(f"  最高: {summary['max_points']}")
        self._print(f"  最低: {summary['min_points']}")
        self._print(f"  平均: {summary['avg_points']:.2f}")
        self._print("==================================")

    def _print_employee_table(self, employees):
        self._print(
            f"{'序号':>4}  {'姓名':<10} {'员工编号':<12} {'部门':<6} "
            f"{'积分':>6} {'司龄(月)':>8}"
        )
        for idx, emp in enumerate(employees, start=1):
            self._print(
                f"{idx:>4}  {emp['name']:<10} {emp['employee_id']:<12} "
                f"{emp['employee_id'][:2]:<6} {emp['score']:>6} {emp['tenure']:>8}"
            )

    def _preview(self):
        order = self._ask("排序方式 (1: 司龄升序, 2: 司龄降序): ").strip()
        if order == "1":
            descending = False
        elif order == "2":
            descending = True
        else:
            self._print("无效选择，默认使用升序。")
            descending = False
        rows = self._employee_manager.preview(descending=descending, size=PREVIEW_SIZE)
        if not rows:
            self._print("名单为空。")
            return
        self._print(f"司龄{'降序' if descending else '升序'}前 {len(rows)} 条记录:")
        self._print_employee_table(rows)

    def _query_employee(self):
        employee_id = self._ask("请输入员工编号: ").strip()
        if not employee_id:
            self._print("员工编号不能为空。")
            return
        emp = self._employee_manager.query(employee_id)
        if emp is None:
            self._print(f"未找到员工编号为 {employee_id} 的记录。")
            return
        self._print("查询结果:")
        self._print_employee_table([emp])

    # ------------------------------------------------------------------ #
    # Lottery
    # ------------------------------------------------------------------ #
    def _run_lottery(self):
        prizes = self._rule_config.configure(self._input, self._print)
        if not prizes:
            self._print("已取消抽奖。")
            return
        employees = self._employee_manager.employees
        try:
            results = self._engine.execute_lottery(employees, prizes)
        except ValueError as exc:
            self._print(f"抽奖失败：{exc}")
            return
        self._display.set_results(results)
        self._has_results = True
        self._print("抽奖已完成，可通过菜单查看结果、公平性报告或保存文件。")

    def _view_results(self):
        if not self._has_results:
            self._print("暂无抽奖结果，请先执行抽奖。")
            return
        self._display.show_results(use_color=True)

    def _show_fairness(self):
        if not self._has_results:
            self._print("暂无抽奖结果，请先执行抽奖。")
            return
        self._display.display_fairness_report(self._employee_manager.employees)

    def _save_results(self):
        if not self._has_results:
            self._print("暂无抽奖结果，请先执行抽奖。")
            return
        try:
            path = self._display.save_report(self._employee_manager.employees)
        except OSError as exc:
            self._print(f"保存失败：{exc}")
            return
        self._print(f"结果已保存至: {path}")


def main():
    system = LotterySystem()
    try:
        return system.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断。")
        return 130


if __name__ == "__main__":
    sys.exit(main())
