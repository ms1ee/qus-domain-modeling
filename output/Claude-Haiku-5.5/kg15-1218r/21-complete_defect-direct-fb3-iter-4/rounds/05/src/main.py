"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


class LotterySystem:
    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_draw = False

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        print("===== 程序城区一抽奖系统 =====")
        while True:
            print("\n----- 主菜单 -----")
            print("1. 导入员工名单")
            print("2. 查看名单统计")
            print("3. 预览工龄排序前 10 名")
            print("4. 按工号查询员工")
            print("5. 配置规则并开始抽奖")
            print("6. 查看抽奖结果")
            print("7. 查看公平性报告")
            print("8. 保存抽奖结果与公平性报告（TXT）")
            print("0. 退出")
            try:
                choice = input("请选择：").strip()
                if choice == "1":
                    self.import_list()
                elif choice == "2":
                    self.employee_manager.print_summary()
                elif choice == "3":
                    self.preview()
                elif choice == "4":
                    self.query()
                elif choice == "5":
                    self.run_draw()
                elif choice == "6":
                    self.display.display_results()
                elif choice == "7":
                    self.show_fairness()
                elif choice == "8":
                    self.save_outputs()
                elif choice == "0":
                    print("已退出系统。")
                    break
                else:
                    print("无效选择，请重新输入。")
            except (EOFError, KeyboardInterrupt):
                print("\n已退出系统。")
                break

    def import_list(self):
        path = input("请输入员工名单文件路径（CSV/TXT）：").strip().strip('"')
        if not self.file_utils.file_exists(path):
            print("导入失败：文件不存在。")
            return
        if self.employee_manager.import_file(path):
            self.employee_manager.print_summary()
            self.has_draw = False
            self.display.set_results({})

    def preview(self):
        order = input("排序方式（1=降序，2=升序）：").strip()
        self.employee_manager.preview_top10("asc" if order == "2" else "desc")

    def query(self):
        emp_id = input("请输入员工工号：").strip()
        employee = self.employee_manager.query_by_id(emp_id)
        if employee is None:
            print("未找到该工号对应的员工。")
        else:
            self.employee_manager.print_employee(employee)

    def run_draw(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        prizes = self.rule_config.configure(employee_count=len(self.employees))
        if prizes is None:
            print("已取消抽奖。")
            return
        print("\n开始抽奖...")
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("抽奖完成。")
        self.display.display_results()

    def show_fairness(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        if not self.has_draw:
            print("尚未进行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employees)

    def save_outputs(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        if not self.has_draw:
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果与公平性报告已保存至：{path}")


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
