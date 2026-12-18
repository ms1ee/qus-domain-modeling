"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

if __package__ in (None, ""):
    # Allow running as "python src/main.py" by making the src directory importable.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


class LotterySystem:
    """Interactive console application coordinating all modules."""

    MENU_TEXT = (
        "\n========== 承庆道区一抽奖系统 ==========\n"
        "1. 导入员工名单\n"
        "2. 查看名单统计信息\n"
        "3. 预览名单 / 按工号查询\n"
        "4. 配置抽奖规则并开始抽奖\n"
        "5. 查看抽奖结果\n"
        "6. 查看公平性报告\n"
        "7. 保存抽奖结果与公平性报告（TXT）\n"
        "0. 退出\n"
        "========================================"
    )

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.has_draw = False

    # ------------------------------------------------------------------ main loop
    def run(self):
        while True:
            print(self.MENU_TEXT)
            try:
                choice = input("请选择操作: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                break

            if choice == "0":
                print("程序已退出。")
                break

            try:
                self._dispatch(choice)
            except EmployeeImportError as error:
                print(f"错误：{error}")
            except (EOFError, KeyboardInterrupt):
                print("\n操作已取消。")
            except ValueError as error:
                print(f"错误：{error}")
            except OSError as error:
                print(f"文件操作失败：{error}")

    def _dispatch(self, choice):
        actions = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview_or_query,
            "4": self._run_draw,
            "5": self._show_results,
            "6": self._show_fairness,
            "7": self._save_outputs,
        }
        action = actions.get(choice)
        if action is None:
            print("无效的选项，请重新输入。")
            return
        action()

    # ------------------------------------------------------------------ actions
    def _import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT）: ").strip().strip('"')
        if not path:
            print("未输入文件路径。")
            return
        employees = self.employee_manager.import_from_file(path)
        self.employees = employees
        self.has_draw = False
        self.display.set_results({})
        print(f"导入成功，共 {len(employees)} 条记录。")
        self.employee_manager.print_statistics(self.employees)

    def _show_statistics(self):
        if not self._ensure_employees():
            return
        self.employee_manager.print_statistics(self.employees)

    def _preview_or_query(self):
        if not self._ensure_employees():
            return
        print("1. 预览（按在职月数排序，前10条）")
        print("2. 按工号精确查询")
        choice = input("请选择: ").strip()
        if choice == "1":
            order = input("排序方式 (1=升序, 2=降序): ").strip()
            if order not in ("1", "2"):
                print("无效的排序方式。")
                return
            self.employee_manager.print_preview(self.employees, descending=(order == "2"))
        elif choice == "2":
            employee_id = input("请输入工号: ").strip()
            found = self.employee_manager.find_by_id(self.employees, employee_id)
            if found is None:
                print(f"未找到工号为 {employee_id} 的员工。")
            else:
                self.employee_manager.print_employee(found)
        else:
            print("无效的选项。")

    def _run_draw(self):
        if not self._ensure_employees():
            return
        prizes = self.rule_configurator.configure(self.employees)
        if prizes is None:
            print("已取消抽奖，返回主菜单。")
            return
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("\n抽奖完成，结果如下：")
        self.display.display_results()

    def _show_results(self):
        if not self.has_draw:
            print("尚未进行抽奖，暂无结果可查看。")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self._ensure_employees():
            return
        if not self.has_draw:
            print("尚未进行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employees)

    def _save_outputs(self):
        if not self._ensure_employees():
            return
        if not self.has_draw:
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employees)
        print(f"抽奖结果与公平性报告已保存至：{path}")

    # ------------------------------------------------------------------ helpers
    def _ensure_employees(self):
        if not self.employees:
            print("请先导入员工名单（选项 1）。")
            return False
        return True


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
