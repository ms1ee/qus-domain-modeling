"""Entry point for the Cheng Qingdao District 1 Lottery System."""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU_TEXT = """
==========================================
   Cheng Qingdao District 1 Lottery System
==========================================
 1. 导入员工名单
 2. 查看名单统计信息
 3. 预览名单（工龄前10条）
 4. 按工号查询员工
 5. 配置奖项并开始抽奖
 6. 查看抽奖结果
 7. 查看公平性报告
 8. 保存抽奖结果为 TXT 文件
 0. 退出
------------------------------------------"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_draw = False

    def run(self):
        while True:
            print(MENU_TEXT)
            choice = input("请选择操作: ").strip()
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview()
            elif choice == "4":
                self.query()
            elif choice == "5":
                self.run_lottery()
            elif choice == "6":
                self.show_results()
            elif choice == "7":
                self.show_fairness()
            elif choice == "8":
                self.save_results()
            elif choice == "0":
                print("感谢使用，再见！")
                break
            else:
                print("无效选择，请重新输入。")

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("尚未导入员工名单，请先执行“1. 导入员工名单”。")
            return False
        return True

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT）: ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败，导入已终止：{exc}")
            return
        print(f"导入成功，共 {count} 名员工。")
        print("\n".join(self.employee_manager.format_statistics()))

    def show_statistics(self):
        if not self._require_employees():
            return
        print("\n".join(self.employee_manager.format_statistics()))

    def preview(self):
        if not self._require_employees():
            return
        order = input("排序方式 [d]工龄降序 / [a]工龄升序（默认降序）: ").strip().lower()
        descending = order != "a"
        records = self.employee_manager.preview(descending=descending)
        print(f"{'Name':<12}{'Employee ID':<14}{'Points':<10}{'Tenure(m)'}")
        for emp in records:
            print(f"{emp['name']:<12}{emp['employee_id']:<14}{emp['score']:<10}{emp['tenure']}")

    def query(self):
        if not self._require_employees():
            return
        employee_id = input("请输入工号: ").strip()
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print("未找到该工号的员工。")
            return
        print(f"姓名: {emp['name']}")
        print(f"工号: {emp['employee_id']}")
        print(f"部门: {self.employee_manager.department_of(emp)}")
        print(f"参与积分: {emp['score']}")
        print(f"工龄（月）: {emp['tenure']}")

    def run_lottery(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure(len(self.employee_manager.employees))
        if not prizes:
            print("已取消抽奖。")
            return
        employees = [dict(e) for e in self.employee_manager.employees]
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("\n抽奖完成！")
        self.display.show_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    def show_results(self):
        if not self.has_draw:
            print("尚未进行抽奖。")
            return
        self.display.show_results()

    def show_fairness(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("尚未进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果已保存至：{path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
