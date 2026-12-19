"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

if __package__ in (None, ""):
    # Allow running as `python src/main.py` from any working directory.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import (  # noqa: E402
    EmployeeImportError,
    EmployeeManager,
    format_employee_header,
    format_employee_row,
    print_statistics,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import configure_rules  # noqa: E402

MENU_TEXT = """
========== 成都青岛区1号 抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览员工名单（按工龄排序，前10条）
4. 按员工编号查询
5. 配置奖项并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存抽奖结果与公平性报告（TXT）
0. 退出
============================================
"""


def handle_import(manager):
    path = input("请输入员工名单文件路径（CSV/TXT）：").strip()
    try:
        count = manager.import_file(path)
    except EmployeeImportError as exc:
        print(f"导入失败：{exc}")
        return
    except (OSError, UnicodeDecodeError) as exc:
        print(f"导入失败：无法读取文件（{exc}）")
        return
    print(f"导入成功，共导入 {count} 条记录。")
    print_statistics(manager.statistics())


def handle_statistics(manager):
    if not manager.has_employees():
        print("请先导入员工名单。")
        return
    print_statistics(manager.statistics())


def handle_preview(manager):
    if not manager.has_employees():
        print("请先导入员工名单。")
        return
    order = input("排序方式（1-工龄降序，2-工龄升序）：").strip()
    descending = order != "2"
    rows = manager.preview(descending=descending)
    print(f"\n工龄{'降序' if descending else '升序'}预览（前 {len(rows)} 条）：")
    print(format_employee_header())
    for index, emp in enumerate(rows, start=1):
        print(format_employee_row(index, emp))
    print()


def handle_query(manager):
    if not manager.has_employees():
        print("请先导入员工名单。")
        return
    employee_id = input("请输入员工编号：").strip()
    emp = manager.find_by_id(employee_id)
    if emp is None:
        print("未找到该员工编号。")
        return
    print("查询结果：")
    print(f"  姓名：{emp['name']}")
    print(f"  员工编号：{emp['employee_id']}")
    print(f"  部门（前两位）：{emp['employee_id'][:2]}")
    print(f"  参与积分：{emp['score']}")
    print(f"  入职月数：{emp['tenure']}")


def handle_draw(manager, engine, display):
    if not manager.has_employees():
        print("请先导入员工名单。")
        return
    prizes = configure_rules()
    if not prizes:
        print("已取消抽奖。")
        return
    print("\n开始抽奖...")
    results = engine.execute_lottery(manager.employees, prizes)
    display.set_results(results)
    print("抽奖完成，可通过菜单查看结果、公平性报告或保存文件。")


def handle_view_results(display):
    if not display.has_results():
        print("暂无抽奖结果，请先进行抽奖。")
        return
    display.display_results()


def handle_fairness(manager, display):
    if not display.has_results():
        print("暂无抽奖结果，请先进行抽奖。")
        return
    display.display_fairness_report(manager.employees)


def handle_save(manager, display):
    if not display.has_results():
        print("暂无抽奖结果，请先进行抽奖。")
        return
    try:
        path = display.save_report(manager.employees)
    except OSError as exc:
        print(f"保存失败：{exc}")
        return
    print(f"结果与报告已保存至：{path}")


def main():
    manager = EmployeeManager()
    engine = LotteryEngine()
    display = ResultDisplay()

    while True:
        print(MENU_TEXT)
        choice = input("请选择操作：").strip()
        if choice == "1":
            handle_import(manager)
        elif choice == "2":
            handle_statistics(manager)
        elif choice == "3":
            handle_preview(manager)
        elif choice == "4":
            handle_query(manager)
        elif choice == "5":
            handle_draw(manager, engine, display)
        elif choice == "6":
            handle_view_results(display)
        elif choice == "7":
            handle_fairness(manager, display)
        elif choice == "8":
            handle_save(manager, display)
        elif choice == "0":
            print("感谢使用，再见！")
            break
        else:
            print("无效的选择，请重新输入。")


if __name__ == "__main__":
    main()
