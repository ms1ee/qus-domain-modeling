import sys

from modules.employee_list import EmployeeImportError, EmployeeListManager
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


class LotteryApp:
    """Command-line application for the Cheng Qingdao District 1 Lottery System."""

    MENU = (
        "\n========== 城阳区一号 抽奖系统 ==========\n"
        "1. 导入员工名单\n"
        "2. 名单统计 / 预览 / 查询\n"
        "3. 配置抽奖规则\n"
        "4. 执行抽奖\n"
        "5. 查看抽奖结果\n"
        "6. 查看公平性报告\n"
        "7. 保存结果为 TXT 文件\n"
        "0. 退出\n"
        "========================================"
    )

    def __init__(self):
        self.list_manager = EmployeeListManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        while True:
            print(self.MENU)
            choice = input("请选择功能：").strip()
            if choice == "1":
                self._import_list()
            elif choice == "2":
                self._list_menu()
            elif choice == "3":
                self._configure_rules()
            elif choice == "4":
                self._draw()
            elif choice == "5":
                self._view_results()
            elif choice == "6":
                self._view_fairness()
            elif choice == "7":
                self._save_results()
            elif choice == "0":
                print("感谢使用，再见！")
                return
            else:
                print("无效选择，请重新输入。")

    def _import_list(self):
        path = input("请输入员工名单文件路径（CSV/TXT）：").strip().strip('"')
        try:
            self.list_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print("导入成功。")
        print(self.list_manager.summary_text())

    def _list_menu(self):
        if not self.list_manager.employees:
            print("请先导入员工名单。")
            return
        print("\n1. 名单统计  2. 预览（工龄升序前10）  3. 预览（工龄降序前10）  4. 按工号查询")
        choice = input("请选择：").strip()
        if choice == "1":
            print(self.list_manager.summary_text())
        elif choice in ("2", "3"):
            descending = choice == "3"
            label = "降序" if descending else "升序"
            print(f"\n工龄{label}前 10 条记录：")
            self._print_employees(self.list_manager.preview(descending=descending))
        elif choice == "4":
            employee_id = input("请输入工号：").strip()
            employee = self.list_manager.find_by_id(employee_id)
            if employee is None:
                print("未找到该工号的员工。")
            else:
                self._print_employees([employee])
        else:
            print("无效选择。")

    @staticmethod
    def _print_employees(employees):
        for index, emp in enumerate(employees, start=1):
            print(
                f"{index}. 姓名：{emp['name']} | 工号：{emp['employee_id']} | "
                f"参与积分：{emp['score']} | 工龄：{emp['tenure']} 个月"
            )

    def _configure_rules(self):
        if not self.list_manager.employees:
            print("请先导入员工名单。")
            return
        self.configurator.configure_interactively()

    def _draw(self):
        if not self.list_manager.employees:
            print("请先导入员工名单。")
            return
        if not self.configurator.confirmed:
            print("请先配置并确认抽奖规则。")
            return
        print("开始抽奖...")
        try:
            results = self.engine.execute_lottery(
                self.list_manager.employees,
                self.configurator.prizes,
            )
        except ValueError as exc:
            print(f"抽奖失败：{exc}")
            return
        self.display.set_results(results)
        self.has_draw = True
        print(f"抽奖完成。开始时间：{self.engine.started_at:%Y-%m-%d %H:%M:%S}，"
              f"结束时间：{self.engine.completed_at:%Y-%m-%d %H:%M:%S}")

    def _view_results(self):
        if not self.has_draw:
            print("尚未执行抽奖。")
            return
        self.display.display_results(use_color=True)

    def _view_fairness(self):
        if not self.has_draw:
            print("尚未执行抽奖。")
            return
        self.display.display_fairness_report(self.list_manager.employees)

    def _save_results(self):
        if not self.has_draw:
            print("尚未执行抽奖，无法保存结果。")
            return
        path = self.display.save_report(self.list_manager.employees)
        print(f"结果已保存至：{path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
        sys.exit(0)


if __name__ == "__main__":
    main()
