"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU_TEXT = """
========== Cheng Qingdao District 1 Lottery System ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览员工记录 / 按工号查询
4. 配置奖项并开始抽奖
5. 查看抽奖结果
6. 查看公平性报告
7. 保存结果为TXT文件
0. 退出
"""

TABLE_HEADERS = ["序号", "姓名", "工号", "部门", "参与积分", "工龄(月)"]


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.results_ready = False

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _input(prompt):
        return input(prompt).strip()

    def _ensure_employees(self):
        if not self.employee_manager.employees:
            print("尚未导入员工名单，请先执行“导入员工名单”。")
            return False
        return True

    def _print_employee_table(self, employees):
        rows = []
        for index, emp in enumerate(employees, 1):
            rows.append([
                index,
                emp["name"],
                emp["employee_id"],
                EmployeeManager.get_department(emp["employee_id"]),
                emp["score"],
                emp["tenure"],
            ])
        print(FileUtils.format_table(TABLE_HEADERS, rows))

    # ------------------------------------------------------------------ #
    # Menu actions
    # ------------------------------------------------------------------ #
    def import_list(self):
        path = self._input("请输入员工名单文件路径(CSV/TXT): ").strip('"').strip("'")
        if not path:
            print("未输入文件路径。")
            return
        try:
            employees = self.employee_manager.import_from_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            print("导入已终止。")
            return
        print(f"导入成功，共 {len(employees)} 条记录。")
        self.employee_manager.print_summary()

    def show_statistics(self):
        if not self._ensure_employees():
            return
        self.employee_manager.print_summary()

    def preview(self):
        if not self._ensure_employees():
            return
        choice = self._input(
            "1. 按工龄升序预览前10条\n2. 按工龄降序预览前10条\n3. 按工号查询\n请选择: "
        )
        if choice == "1":
            self._print_employee_table(
                self.employee_manager.preview_by_tenure(descending=False))
        elif choice == "2":
            self._print_employee_table(
                self.employee_manager.preview_by_tenure(descending=True))
        elif choice == "3":
            emp_id = self._input("请输入工号: ")
            emp = self.employee_manager.find_by_id(emp_id)
            if emp is None:
                print(f"未找到工号为 {emp_id} 的员工。")
            else:
                self._print_employee_table([emp])
        else:
            print("无效选择。")

    def run_lottery(self):
        if not self._ensure_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not prizes:
            return
        print("\n开始抽奖...")
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.results_ready = True
        print("\n抽奖完成。")
        self.display.display_results()

    def view_results(self):
        if not self.results_ready:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self._ensure_employees():
            return
        if not self.results_ready:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self._ensure_employees():
            return
        if not self.results_ready:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果已保存至: {path}")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.run_lottery,
            "5": self.view_results,
            "6": self.view_fairness,
            "7": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._input("请选择功能编号: ")
            if choice == "0":
                print("感谢使用，再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选择，请重新输入。")
                continue
            action()


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
