"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, EmployeeFormatError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfig, RULE_LABELS, MAX_PRIZES

RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    return ask(prompt + " (y/n): ").lower() in ("y", "yes", "是")


class LotteryApp:
    def __init__(self):
        self.emp_mgr = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.confirmed = False
        self.results_ready = False
        self.employees_ready = False

    # ------------------------------------------------------------------ #
    def run(self):
        menu = (
            "\n==== 程阳青岛一区抽奖系统 ====\n"
            "1. 导入员工名单\n"
            "2. 查看统计信息\n"
            "3. 预览 / 查询员工\n"
            "4. 配置奖项规则\n"
            "5. 调整奖项顺序\n"
            "6. 开始抽奖\n"
            "7. 查看抽奖结果\n"
            "8. 查看公平性报告\n"
            "9. 保存结果与报告\n"
            "0. 退出"
        )
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_or_query,
            "4": self.configure_prizes,
            "5": self.adjust_prize_order,
            "6": self.run_draw,
            "7": self.show_results,
            "8": self.show_fairness,
            "9": self.save_outputs,
        }
        while True:
            print(menu)
            choice = ask("请选择功能: ")
            if choice == "0":
                print("已退出系统。")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新选择。")
                continue
            action()

    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = ask("请输入员工名单文件路径(CSV/文本): ")
        try:
            count = self.emp_mgr.load_from_file(path)
        except FileNotFoundError:
            print("错误：文件不存在，导入已终止。")
            return
        except EmployeeFormatError as e:
            print(f"错误：{e}，导入已终止。")
            return
        except OSError as e:
            print(f"错误：无法读取文件（{e}），导入已终止。")
            return
        self.employees_ready = True
        print(f"成功导入 {count} 条员工记录。")
        self.show_statistics()

    def show_statistics(self):
        if not self.employees_ready:
            print("请先导入员工名单。")
            return
        print(self.emp_mgr.format_statistics())

    def preview_or_query(self):
        if not self.employees_ready:
            print("请先导入员工名单。")
            return
        print("1. 按工龄降序预览前10条")
        print("2. 按工龄升序预览前10条")
        print("3. 按员工编号精确查询")
        choice = ask("请选择: ")
        if choice in ("1", "2"):
            rows = self.emp_mgr.preview(descending=(choice == "1"))
            print("--- 预览（按工龄排序，前10条）---")
            for i, emp in enumerate(rows, 1):
                print(EmployeeManager.format_employee(emp, i))
        elif choice == "3":
            emp = self.emp_mgr.query(ask("请输入员工编号: "))
            if emp is None:
                print("未找到该员工。")
            else:
                print(EmployeeManager.format_employee(emp))
        else:
            print("无效选项。")

    # ------------------------------------------------------------------ #
    def configure_prizes(self):
        if self.rules.prizes and ask_yes_no("已有奖项配置，是否清空后重新配置"):
            self.rules.clear()
        self.confirmed = False

        while len(self.rules.prizes) < MAX_PRIZES:
            name = ask("奖项名称(唯一): ")
            qty_text = ask("奖项数量(正整数): ")
            print("权重规则: 1-均等权重  2-积分权重  3-工龄权重")
            rule_choice = ask("请选择权重规则(1/2/3): ")
            if rule_choice not in RULE_CHOICES:
                print("无效的权重规则选择，本次奖项未添加。")
            else:
                allow = ask_yes_no("是否允许重复中奖")
                try:
                    quantity = int(qty_text)
                    self.rules.add_prize(name, quantity, RULE_CHOICES[rule_choice], allow)
                    print("奖项添加成功。")
                except ValueError as e:
                    print(f"错误：{e}")
            if len(self.rules.prizes) >= MAX_PRIZES:
                print(f"已达到最多 {MAX_PRIZES} 个奖项。")
                break
            if not ask_yes_no("是否继续添加奖项"):
                break

        if not self.rules.prizes:
            print("未配置任何奖项。")
            return

        total = len(self.employees_ready and self.emp_mgr.employees or [])
        print(self.rules.summary(total if total else None))
        if ask_yes_no("确认以上规则并进入抽奖流程"):
            self.confirmed = True
            print("规则已确认，可以开始抽奖。")
        else:
            print("规则未确认，请重新配置。")

    def adjust_prize_order(self):
        prizes = self.rules.prizes
        if not prizes:
            print("尚未配置任何奖项。")
            return
        for i, p in enumerate(prizes, 1):
            print(f"{i}. {p['name']} (数量: {p['quantity']}, 规则: {RULE_LABELS[p['weight_rule']]})")
        try:
            src = int(ask("请输入要移动的奖项序号: ")) - 1
            dst = int(ask("请输入移动到的目标序号: ")) - 1
            self.rules.move_prize(src, dst)
            print("奖项顺序已调整。")
            self.confirmed = False
            print("注意：奖项顺序已改变，请重新确认规则后再抽奖。")
        except ValueError as e:
            print(f"错误：{e}")

    # ------------------------------------------------------------------ #
    def run_draw(self):
        if not self.employees_ready:
            print("请先导入员工名单。")
            return
        prizes = self.rules.prizes
        if not prizes:
            print("请先配置奖项规则。")
            return
        if not self.confirmed:
            print("请先配置并确认奖项规则。")
            return
        employees = self.emp_mgr.employees
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.results_ready = True
        self.confirmed = False
        print("抽奖完成。")
        self.display.display_results()

    def show_results(self):
        if not self.results_ready:
            print("暂无抽奖结果，请先开始抽奖。")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.results_ready:
            print("暂无抽奖结果，请先开始抽奖。")
            return
        self.display.display_fairness_report(self.emp_mgr.employees)

    def save_outputs(self):
        if not self.results_ready:
            print("暂无抽奖结果，请先开始抽奖。")
            return
        path = self.display.save_report(self.emp_mgr.employees)
        print(f"结果与公平性报告已保存至: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断。")
        sys.exit(0)


if __name__ == "__main__":
    main()
