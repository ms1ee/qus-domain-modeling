"""Entry point of the Cheng Qingdao District 1 Lottery System (command-line interface)."""

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU_TEXT = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单（按在职月数排序，前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果为TXT文件
0. 退出
"""


def import_employees(manager):
    path = input("请输入员工名单文件路径: ").strip().strip('"').strip("'")
    try:
        count = manager.import_file(path)
        print(f"导入成功，共导入 {count} 名员工。")
    except EmployeeImportError as error:
        print(f"导入失败，已终止导入：{error}")


def preview_employees(manager):
    choice = input("排序方式 [1]升序 [2]降序（默认升序）: ").strip()
    order = "desc" if choice == "2" else "asc"
    manager.print_preview(order)


def query_employee(manager):
    if not manager.employees:
        print("暂无员工数据，请先导入名单。")
        return
    employee_id = input("请输入工号: ").strip()
    emp = manager.query_by_id(employee_id)
    if emp is None:
        print("未找到该工号对应的员工。")
        return
    print(
        f"姓名: {emp['name']} | 工号: {emp['employee_id']} | 部门: {emp['employee_id'][:2]} | "
        f"积分: {emp['score']} | 在职月数: {emp['tenure']}"
    )


def run_draw(manager, configurator, engine, display):
    if not manager.employees:
        print("请先导入员工名单，再进行抽奖。")
        return
    prizes = configurator.configure()
    if prizes is None:
        return
    results = engine.execute_lottery(manager.employees, prizes)
    display.set_results(results)
    print("抽奖完成。可通过菜单查看结果、公平性报告或保存为TXT文件。")


def main():
    manager = EmployeeManager()
    configurator = RuleConfigurator()
    engine = LotteryEngine()
    display = ResultDisplay()

    while True:
        print(MENU_TEXT)
        choice = input("请输入选项: ").strip()
        if choice == "1":
            import_employees(manager)
        elif choice == "2":
            manager.print_summary()
        elif choice == "3":
            preview_employees(manager)
        elif choice == "4":
            query_employee(manager)
        elif choice == "5":
            run_draw(manager, configurator, engine, display)
        elif choice == "6":
            display.display_results()
        elif choice == "7":
            display.display_fairness_report(manager.employees)
        elif choice == "8":
            if not manager.employees:
                print("暂无员工数据，请先导入名单。")
            else:
                path = display.save_report(manager.employees)
                print(f"结果已保存至：{path}")
        elif choice == "0":
            print("感谢使用，再见！")
            break
        else:
            print("无效选项，请重新输入。")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
