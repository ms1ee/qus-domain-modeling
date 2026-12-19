"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

# Ensure the src directory is importable when run as a script from any location.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import EmployeeFileError, FileUtils  # noqa: E402


MENU_TEXT = """
==========================================
  城关区一区抽奖系统 / Lottery System
==========================================
  1. 导入员工名单
  2. 查看名单统计
  3. 预览名单 / 按工号查询
  4. 配置抽奖规则并开始抽奖
  5. 查看抽奖结果
  6. 查看公平性报告
  7. 保存结果为TXT文件
  0. 退出
==========================================
"""


def ask(prompt: str) -> str:
    return input(prompt).strip()


class LotterySystem:
    """Coordinates the menu-driven workflow across all modules."""

    def __init__(self) -> None:
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    # ------------------------------------------------------------------
    # Menu actions
    # ------------------------------------------------------------------
    def menu_import(self) -> None:
        path = ask("请输入名单文件路径（CSV/TXT）：")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeFileError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {count} 人。")
        self.employee_manager.print_summary()

    def menu_statistics(self) -> None:
        if not self._require_employees():
            return
        self.employee_manager.print_summary()

    def menu_preview(self) -> None:
        if not self._require_employees():
            return
        print("1. 按工龄降序预览前10条")
        print("2. 按工龄升序预览前10条")
        print("3. 按工号精确查询")
        choice = ask("请选择：")
        if choice == "1":
            self.employee_manager.preview(descending=True)
        elif choice == "2":
            self.employee_manager.preview(descending=False)
        elif choice == "3":
            eid = ask("请输入工号：")
            record = self.employee_manager.query_by_id(eid)
            if record is None:
                print("未找到该工号的员工。")
            else:
                print(
                    f"姓名：{record['name']}  工号：{record['employee_id']}  "
                    f"部门：{record['employee_id'][:2]}  积分：{record['score']}  "
                    f"工龄(月)：{record['tenure']}"
                )
        else:
            print("无效选择。")

    def menu_configure_and_draw(self) -> None:
        if not self._require_employees():
            return
        confirmed = self.rule_configurator.configure()
        if not confirmed:
            print("已取消抽奖。")
            return
        self.run_draw()

    def run_draw(self) -> None:
        employees = self.employee_manager.employees
        prizes = self.rule_configurator.get_prizes()
        if not employees:
            print("名单为空，无法抽奖。")
            return
        if not prizes:
            print("尚未配置奖项。")
            return
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("抽奖完成。")
        self.display.show_results()

    def menu_view_results(self) -> None:
        if not self.has_results:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        self.display.show_results()

    def menu_fairness(self) -> None:
        if not self.has_results:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def menu_save(self) -> None:
        if not self.has_results:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果已保存至：{path}")

    # ------------------------------------------------------------------
    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return False
        return True

    def run(self) -> None:
        actions = {
            "1": self.menu_import,
            "2": self.menu_statistics,
            "3": self.menu_preview,
            "4": self.menu_configure_and_draw,
            "5": self.menu_view_results,
            "6": self.menu_fairness,
            "7": self.menu_save,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能：")
            if choice == "0":
                print("再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选择，请重新输入。")
                continue
            action()


def main() -> None:
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
