"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


MENU_TEXT = """
==== 成庆道区1号抽奖系统 ====
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单（按工龄排序，前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存抽奖结果与公平性报告
0. 退出
"""


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self) -> None:
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = input("请选择操作: ").strip()
            if choice == "0":
                print("已退出系统。")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新选择。")
                continue
            handler()

    def _require_employees(self) -> bool:
        if not self.manager.employees:
            print("尚未导入员工名单，请先执行“导入员工名单”。")
            return False
        return True

    def import_employees(self) -> None:
        path = input("请输入名单文件路径（CSV/文本）: ").strip()
        try:
            count = self.manager.import_file(path)
        except (ValueError, OSError) as exc:
            print(f"错误：{exc}，导入已终止。")
            return
        print(f"导入成功，共 {count} 人。")
        print(self.manager.format_statistics())

    def show_statistics(self) -> None:
        if self._require_employees():
            print(self.manager.format_statistics())

    def preview(self) -> None:
        if not self._require_employees():
            return
        order = input("排序方式：1-工龄升序  2-工龄降序（默认1）: ").strip()
        descending = order == "2"
        print(EmployeeManager.format_employee_rows(self.manager.preview(descending)))

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = input("请输入工号: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号的员工。")
        else:
            print(EmployeeManager.format_employee_rows([employee]))

    def run_draw(self) -> None:
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            return
        self.results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(self.results)
        print("抽奖完成，可通过菜单查看结果、公平性报告或保存文件。")

    def view_results(self) -> None:
        if self.results is None:
            print("暂无抽奖结果。")
            return
        self.display.display_results()

    def view_fairness(self) -> None:
        if not self._require_employees():
            return
        if self.results is None:
            print("暂无抽奖结果。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self) -> None:
        if not self._require_employees():
            return
        if self.results is None:
            print("暂无抽奖结果，无法保存。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"结果已保存至：{path}")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
