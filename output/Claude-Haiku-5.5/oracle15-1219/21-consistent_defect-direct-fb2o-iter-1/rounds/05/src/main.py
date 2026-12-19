"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_config import LotteryConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
========== 成都青羊区一区抽奖系统 ==========
1. 导入员工名单
2. 名单统计
3. 名单预览（按在司月数排序前10条）
4. 按工号查询
5. 配置抽奖规则
6. 开始抽奖
7. 查看抽奖结果
8. 查看公平性报告
9. 保存结果为TXT文件
0. 退出
============================================
"""

RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def _is_yes(value: str) -> bool:
    return value.strip().lower() in ("y", "yes", "是")


class LotteryApp:
    """Interactive console application."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.config = None
        self.confirmed = False
        self.results = None

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_list,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.view_fairness,
            "9": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("请选择功能编号：").strip()
            if choice == "0":
                print("已退出系统。")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新选择。")
                continue
            try:
                handler()
            except (KeyboardInterrupt, EOFError):
                print("\n操作已取消。")
                break

    # --------------------------------------------------------------- handlers
    def import_list(self) -> None:
        path = input("请输入名单文件路径（CSV/文本，字段：姓名,工号,参与积分,在司月数）：").strip()
        try:
            self.employees = self.manager.import_file(path)
        except FileNotFoundError:
            print("错误：文件不存在。")
            return
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        except OSError as exc:
            print(f"错误：无法读取文件（{exc}）。")
            return
        print(f"导入成功，共 {len(self.employees)} 人。")
        self.manager.print_statistics(self.employees)

    def _require_employees(self) -> bool:
        if not self.employees:
            print("请先导入员工名单。")
            return False
        return True

    def show_statistics(self) -> None:
        if self._require_employees():
            self.manager.print_statistics(self.employees)

    def preview_list(self) -> None:
        if not self._require_employees():
            return
        order = input("排序方式（1=在司月数升序，2=降序）：").strip()
        descending = order == "2"
        rows = self.manager.preview(self.employees, descending=descending)
        print(f"\n--- 名单预览（按在司月数{'降序' if descending else '升序'}，前{len(rows)}条）---")
        for i, e in enumerate(rows, start=1):
            print(f"{i:>2}. {e['name']} | 工号：{e['employee_id']} | 积分：{e['score']} | 在司月数：{e['tenure']}")

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        emp_id = input("请输入要查询的工号：").strip()
        employee = self.manager.find_by_id(self.employees, emp_id)
        if employee is None:
            print("未找到该工号的员工。")
            return
        print(
            f"姓名：{employee['name']} | 工号：{employee['employee_id']} | "
            f"积分：{employee['score']} | 在司月数：{employee['tenure']}"
        )

    def configure_rules(self) -> None:
        if not self._require_employees():
            return
        config = LotteryConfig()
        while len(config.prizes) < LotteryConfig.MAX_PRIZES:
            print(f"\n--- 添加第 {len(config.prizes) + 1} 个奖项（最多 {LotteryConfig.MAX_PRIZES} 个）---")
            name = input("奖项名称（需唯一）：").strip()
            try:
                quantity = int(input("奖项数量（正整数）：").strip())
            except ValueError:
                print("错误：奖项数量必须为正整数。")
                continue
            print("权重规则：1=均匀权重  2=积分权重（积分越低概率越高）  3=在司月数权重（月数越长概率越高）")
            rule_key = input("请选择权重规则（1/2/3）：").strip()
            if rule_key not in RULE_CHOICES:
                print("错误：无效的权重规则。")
                continue
            allow_dup = _is_yes(input("是否允许重复中奖（y/n）：") or "n")
            try:
                config.add_prize(name, quantity, RULE_CHOICES[rule_key], allow_dup)
            except ValueError as exc:
                print(f"错误：{exc}")
                continue
            if len(config.prizes) >= LotteryConfig.MAX_PRIZES:
                break
            if not _is_yes(input("是否继续添加奖项（y/n）：")):
                break

        if not config.prizes:
            print("未配置任何奖项，已取消。")
            return

        print("\n" + config.summary())
        if _is_yes(input("是否调整奖项抽取顺序（y/n）：")):
            while True:
                raw = input("输入 原序号 新序号（例如 2 1），直接回车结束：").strip()
                if not raw:
                    break
                parts = raw.split()
                try:
                    src, dst = int(parts[0]), int(parts[1])
                    config.move_prize(src - 1, dst - 1)
                except (ValueError, IndexError):
                    print("错误：请输入两个有效序号。")
                    continue
                print(config.summary())

        if _is_yes(input("确认规则并进入抽奖流程（y/n）：")):
            self.config = config
            self.confirmed = True
            print("规则已确认。")
        else:
            print("已取消本次规则配置。")

    def run_draw(self) -> None:
        if not self._require_employees():
            return
        if not self.confirmed or self.config is None:
            print("请先配置并确认抽奖规则。")
            return
        print("\n开始抽奖...")
        self.results = self.engine.execute_lottery(self.employees, self.config.to_engine_prizes())
        self.display.set_results(self.results)
        print("抽奖完成。")
        self.display.display_results()

    def view_results(self) -> None:
        if self.results is None:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self) -> None:
        if self.results is None:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self) -> None:
        if self.results is None:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果已保存至：{path}")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
