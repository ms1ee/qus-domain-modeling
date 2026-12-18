"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU = """
===== 程庆道一区抽奖系统 =====
1. 导入员工名单
2. 查看名单统计
3. 预览记录 (入职月数排序前10条)
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 生成公平性报告
8. 保存结果为 TXT 文件
0. 退出
"""


def import_employees(manager: EmployeeManager) -> None:
    path = input("请输入员工名单文件路径 (CSV/文本): ").strip().strip('"')
    try:
        count = manager.load(path)
    except (ValueError, FileNotFoundError) as exc:
        print(f"导入失败，已终止导入: {exc}")
        return
    print(f"导入成功，共 {count} 条记录。")
    manager.print_summary()


def preview(manager: EmployeeManager) -> None:
    if not manager.has_data():
        print("请先导入员工名单。")
        return
    order = input("排序方式 (a=升序, d=降序): ").strip().lower()
    manager.print_preview(descending=(order == "d"))


def query(manager: EmployeeManager) -> None:
    if not manager.has_data():
        print("请先导入员工名单。")
        return
    employee_id = input("请输入工号: ").strip()
    emp = manager.query(employee_id)
    if emp is None:
        print("未找到该工号的员工。")
        return
    print(
        f"姓名: {emp['name']} | 工号: {emp['employee_id']} | "
        f"积分: {emp['score']} | 入职月数: {emp['tenure']}"
    )


def run_draw(manager: EmployeeManager, configurator: RuleConfigurator, display: ResultDisplay):
    if not manager.has_data():
        print("请先导入员工名单。")
        return False
    prizes = configurator.configure(len(manager.employees))
    if prizes is None:
        return False
    engine = LotteryEngine()
    results = engine.execute_lottery(manager.employees, prizes)
    display.set_results(results)
    print("抽奖完成。")
    return True


def main() -> None:
    manager = EmployeeManager()
    configurator = RuleConfigurator()
    display = ResultDisplay()
    has_results = False

    while True:
        print(MENU)
        choice = input("请选择: ").strip()
        try:
            if choice == "1":
                import_employees(manager)
            elif choice == "2":
                if manager.has_data():
                    manager.print_summary()
                else:
                    print("请先导入员工名单。")
            elif choice == "3":
                preview(manager)
            elif choice == "4":
                query(manager)
            elif choice == "5":
                has_results = run_draw(manager, configurator, display) or has_results
            elif choice == "6":
                display.display_results()
            elif choice == "7":
                if has_results:
                    display.display_fairness_report(manager.employees)
                else:
                    print("尚无抽奖结果，请先进行抽奖。")
            elif choice == "8":
                if has_results:
                    path = display.save_report(manager.employees)
                    print(f"结果已保存至: {path}")
                else:
                    print("尚无抽奖结果，请先进行抽奖。")
            elif choice == "0":
                print("感谢使用，再见！")
                break
            else:
                print("无效选择，请重新输入。")
        except (KeyboardInterrupt, EOFError):
            print("\n已退出。")
            break
        except OSError as exc:
            print(f"文件操作失败: {exc}")


if __name__ == "__main__":
    main()
