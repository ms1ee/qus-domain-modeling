"""Interactive command-line interface for the lottery system."""

from modules.employee_manager import EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import LotteryRules
from modules.result_display import ResultDisplay


class LotteryCLI:
    """Top-level interactive menu controller."""

    MENU = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
 1. Import employee list
 2. Employee preview
 3. Query employee by ID
 4. Configure prizes and run lottery
 5. View draw results
 6. View fairness report
 7. Save results to TXT file
 0. Exit
"""

    def __init__(self):
        self._manager = EmployeeManager()
        self._rules = LotteryRules()
        self._engine = LotteryEngine()
        self._display = ResultDisplay()

    def run(self) -> None:
        while True:
            print(self.MENU)
            try:
                choice = input("Select an option: ").strip()
                if choice == "1":
                    self._import_employees()
                elif choice == "2":
                    self._preview()
                elif choice == "3":
                    self._query()
                elif choice == "4":
                    self._configure_and_draw()
                elif choice == "5":
                    self._view_results()
                elif choice == "6":
                    self._fairness_report()
                elif choice == "7":
                    self._save_results()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Invalid option, please try again.")
            except (KeyboardInterrupt, EOFError):
                print("\nGoodbye.")
                break

    # ----- helpers --------------------------------------------------------

    @staticmethod
    def _ask_yes_no(prompt: str) -> bool:
        return input(f"{prompt} (y/n): ").strip().lower() in ("y", "yes")

    def _require_employees(self) -> bool:
        if not self._manager.has_employees():
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self) -> bool:
        if not self._display.has_results():
            print("No draw results yet. Please run the lottery first (option 4).")
            return False
        return True

    # ----- employee management -------------------------------------------

    def _import_employees(self) -> None:
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self._manager.load_from_file(path)
        except (OSError, ValueError) as exc:
            print(f"导入失败：{exc}")
            print("导入已终止。")
            return
        print(f"Import successful: {count} employee(s) loaded.")
        self._show_statistics()

    def _show_statistics(self) -> None:
        stats = self._manager.statistics()
        print("\n--- Employee Statistics ---")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios:")
        for dept, info in stats["departments"].items():
            print(f"  Department {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        score = stats["score"]
        print("Participation points distribution:")
        print(f"  Maximum: {score['max']}")
        print(f"  Minimum: {score['min']}")
        print(f"  Average: {score['avg']:.2f}")
        print("---------------------------")

    def _preview(self) -> None:
        if not self._require_employees():
            return
        ascending = self._ask_yes_no("Sort by length of employment ascending? (n = descending)")
        records = self._manager.preview(ascending=ascending)
        order = "ascending" if ascending else "descending"
        print(f"\nTop {len(records)} records by length of employment ({order}):")
        self._print_employee_table(records)

    def _query(self) -> None:
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self._manager.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID: {employee_id}")
            return
        self._print_employee_table([emp])

    @staticmethod
    def _print_employee_table(records: list[dict]) -> None:
        print(
            f"{'Name':<16}{'Employee ID':<14}{'Department':<12}"
            f"{'Points':<10}{'Tenure(m)':<10}"
        )
        for emp in records:
            print(
                f"{str(emp['name']):<16}{str(emp['employee_id']):<14}"
                f"{emp['department']:<12}{str(emp['score']):<10}{str(emp['tenure']):<10}"
            )

    # ----- lottery configuration and execution ----------------------------

    def _configure_and_draw(self) -> None:
        if not self._require_employees():
            return

        self._rules = LotteryRules()
        while True:
            self._add_prize_interactive()
            if self._rules.count() >= LotteryRules.MAX_PRIZES:
                print(f"Maximum of {LotteryRules.MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        if self._rules.count() == 0:
            print("No prizes configured. Draw cancelled.")
            return

        self._reorder_prizes_interactive()

        print("\n--- Rule Summary ---")
        for line in self._rules.summary_lines():
            print(line)
        if self._rules.has_repeat_risk():
            print(
                "WARNING: Repeated winners are possible under this configuration "
                "(a prize after the first one allows previous winners to win again)."
            )
        print("--------------------")

        if not self._ask_yes_no("Confirm and start the draw?"):
            print("Draw cancelled.")
            return

        results = self._engine.execute_lottery(
            self._manager.employees, self._rules.get_prizes()
        )
        self._display.set_results(results)
        print("\nDraw completed.")
        self._display.display_results()

    def _add_prize_interactive(self) -> None:
        index = self._rules.count() + 1
        print(f"\n--- Configure prize {index} ---")
        while True:
            name = input("Prize name (must be unique): ").strip()
            quantity_text = input("Number of items (positive integer): ").strip()
            print("Weight rule:")
            print("  1. Uniform weighting (equal chance)")
            print("  2. Points-based weighting (inversely proportional to points)")
            print("  3. Tenure-based weighting (proportional to length of employment)")
            rule_choice = input("Select weight rule (1-3): ").strip()
            allow = self._ask_yes_no(
                "Allow previous winners to win this prize again?"
            )
            rule_map = {"1": "equal", "2": "score", "3": "tenure"}
            try:
                if not quantity_text.isdigit():
                    raise ValueError("奖项数量必须为正整数")
                if rule_choice not in rule_map:
                    raise ValueError("请选择有效的权重规则（1-3）")
                self._rules.add_prize(
                    name, int(quantity_text), rule_map[rule_choice], allow
                )
                print(f"Prize '{name}' added.")
                return
            except ValueError as exc:
                print(f"配置错误：{exc}")
                print("请重新输入该奖项。")

    def _reorder_prizes_interactive(self) -> None:
        while True:
            print("\nCurrent prize order:")
            for line in self._rules.summary_lines()[:-1]:
                print(line)
            if self._rules.count() < 2:
                return
            text = input(
                "Move a prize? Enter 'from to' (e.g. '2 1'), or press Enter to finish: "
            ).strip()
            if not text:
                return
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Invalid input. Please enter two positive numbers.")
                continue
            try:
                self._rules.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                print(f"调整失败：{exc}")

    # ----- results --------------------------------------------------------

    def _view_results(self) -> None:
        if not self._require_results():
            return
        self._display.display_results()

    def _fairness_report(self) -> None:
        if not self._require_results():
            return
        self._display.display_fairness_report(self._manager.employees)

    def _save_results(self) -> None:
        if not self._require_results():
            return
        path = self._display.save_report(self._manager.employees)
        print(f"Results saved to: {path}")
