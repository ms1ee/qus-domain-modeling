"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


def print_menu():
    print("\n========== 承庆区一号抽奖系统 ==========")
    print("1. 导入员工名单")
    print("2. 预览员工记录（按工龄排序前10条）")
    print("3. 按工号查询员工")
    print("4. 配置奖项并开始抽奖")
    print("5. 查看抽奖结果")
    print("6. 查看公平性报告")
    print("7. 保存抽奖结果为TXT文件")
    print("0. 退出")


def ask(prompt):
    return input(prompt).strip()


def import_employees(manager):
    path = ask("请输入员工名单文件路径（CSV/TXT）: ")
    try:
        manager.import_file(path)
    except EmployeeImportError as exc:
        print(f"导入失败: {exc}")
        return False
    print(f"导入成功，共 {len(manager.employees)} 人。")
    manager.print_statistics()
    return True


def preview(manager):
    if not manager.employees:
        print("请先导入员工名单。")
        return
    raw = ask("排序方式 (1: 升序, 2: 降序): ")
    order = "asc" if raw == "1" else "desc"
    manager.print_preview(order)


def query(manager):
    if not manager.employees:
        print("请先导入员工名单。")
        return
    employee_id = ask("请输入要查询的工号: ")
    emp = manager.query_by_id(employee_id)
    if emp is None:
        print("未找到该工号的员工。")
        return
    print(f"姓名: {emp['name']}")
    print(f"工号: {emp['employee_id']}")
    print(f"部门: {emp['employee_id'][:2]}")
    print(f"参与积分: {emp['score']}")
    print(f"工龄(月): {emp['tenure']}")


def run_draw(manager, configurator, engine, display):
    if not manager.employees:
        print("请先导入员工名单。")
        return False

    prizes = configurator.interactive_configure()
    if not prizes:
        print("未配置任何奖项，抽奖取消。")
        return False

    if len(prizes) > 1 and ask("是否调整奖项顺序? (y/n): ").lower() in ("y", "yes", "是"):
        configurator.interactive_reorder()

    print(configurator.build_summary())
    if ask("确认开始抽奖? (y/n): ").lower() not in ("y", "yes", "是"):
        print("已取消抽奖。")
        return False

    results = engine.execute_lottery(manager.employees, configurator.prizes)
    display.set_results(results)
    display.display_results()
    display.display_fairness_report(manager.employees)
    return True


def main():
    manager = EmployeeManager()
    configurator = RuleConfigurator()
    engine = LotteryEngine()
    display = ResultDisplay()
    drawn = False

    while True:
        print_menu()
        choice = ask("请选择操作: ")
        if choice == "1":
            import_employees(manager)
        elif choice == "2":
            preview(manager)
        elif choice == "3":
            query(manager)
        elif choice == "4":
            drawn = run_draw(manager, configurator, engine, display) or drawn
        elif choice == "5":
            display.display_results()
        elif choice == "6":
            if not drawn:
                print("尚未进行抽奖，无法生成公平性报告。")
            elif not manager.employees:
                print("请先导入员工名单。")
            else:
                display.display_fairness_report(manager.employees)
        elif choice == "7":
            if not drawn:
                print("尚未进行抽奖，没有可保存的结果。")
            else:
                path = display.save_report(manager.employees)
                print(f"结果已保存至: {path}")
        elif choice == "0":
            print("感谢使用，再见。")
            break
        else:
            print("无效选项，请重新选择。")


if __name__ == "__main__":
    main()
