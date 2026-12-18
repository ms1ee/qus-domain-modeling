"""Entry point: Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402

MENU = """
========== 承青岛一区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览员工名单（按工龄排序前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存抽奖结果与公平性报告（TXT）
0. 退出
========================================"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.prizes = None

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def run(self) -> None:
        while True:
            print(MENU)
            choice = self._ask("请选择功能：")
            if choice == "1":
                self.import_list()
            elif choice == "2":
                self.manager.print_summary() if self.manager.has_employees() \
                    else print("请先导入员工名单。")
            elif choice == "3":
                if self._require_employees():
                    order = self._ask("排序方式（1=升序，2=降序）：")
                    if order in ("1", "2"):
                        self.manager.preview(descending=(order == "2"))
                    else:
                        print("无效的排序方式。")
            elif choice == "4":
                if self._require_employees():
                    self.manager.query_by_id(self._ask("请输入工号："))
            elif choice == "5":
                self.configure_and_draw()
            elif choice == "6":
                self.display.display_results()
            elif choice == "7":
                self.show_fairness_report()
            elif choice == "8":
                self.save_outputs()
            elif choice == "0":
                print("感谢使用，再见！")
                return
            else:
                print("无效选择，请重新输入。")

    def _require_employees(self) -> bool:
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return False
        return True

    def import_list(self) -> None:
        path = self._ask("请输入员工名单文件路径（CSV/TXT）：")
        if not path:
            print("文件路径不能为空。")
            return
        self.manager.import_file(path)

    def configure_and_draw(self) -> None:
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("已取消抽奖。")
            return
        self.prizes = prizes
        print("\n开始抽奖...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\n抽奖完成。可通过菜单查看结果、公平性报告或保存文件。")

    def show_fairness_report(self) -> None:
        if not self.display.has_results():
            print("尚未进行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_outputs(self) -> None:
        if not self.display.has_results():
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"结果与公平性报告已保存至：{path}")


def main() -> None:
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
