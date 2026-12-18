"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, PREVIEW_SIZE  # noqa: E402
from modules.rule_config import MAX_PRIZES, WEIGHT_RULES, RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.models import Employee  # noqa: E402

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
YES_ANSWERS = ("y", "yes")


class LotterySystem:
    """Interactive menu driving all modules."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ----- Helpers ----------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    @staticmethod
    def _is_yes(answer: str) -> bool:
        return answer.strip().lower() in YES_ANSWERS

    def _engine_employees(self) -> list[dict]:
        return [emp.to_engine_dict() for emp in self.manager.employees]

    @staticmethod
    def _print_employee_table(employees: list[Employee]) -> None:
        print(f"{'No.':<6}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
              f"{'Points':<9}{'Tenure(m)':<10}")
        for index, emp in enumerate(employees, start=1):
            print(f"{index:<6}{emp.name:<16}{emp.employee_id:<14}{emp.department:<6}"
                  f"{emp.participation_points:<9}{emp.length_of_employment:<10}")

    # ----- Menu -------------------------------------------------------------
    def run(self) -> None:
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            print("\n1. Import employee list")
            print("2. Show summary statistics")
            print("3. Preview employees (top 10 by length of employment)")
            print("4. Query employee by ID")
            print("5. Configure prizes and run lottery")
            print("6. View draw results")
            print("7. View fairness report")
            print("8. Save results and report as TXT")
            print("0. Exit")
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                self.import_list()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview()
            elif choice == "4":
                self.query()
            elif choice == "5":
                self.configure_and_draw()
            elif choice == "6":
                self.view_results()
            elif choice == "7":
                self.view_fairness()
            elif choice == "8":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ----- Employee list ----------------------------------------------------
    def import_list(self) -> None:
        path = self._ask("Enter the employee list file path (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except FileNotFoundError:
            print("导入失败：文件不存在。")
        except ValueError as exc:
            print(f"导入失败：{exc}")
        except OSError as exc:
            print(f"导入失败：{exc}")
        else:
            print(f"Imported {count} employees from {path}.")
            print(self.manager.format_statistics())

    def show_statistics(self) -> None:
        print(self.manager.format_statistics())

    def preview(self) -> None:
        if not self.manager.employees:
            print("No employee data loaded. Please import a list first.")
            return
        order = self._ask("Sort by length of employment (asc/desc) [desc]: ").strip().lower()
        if not order:
            order = "desc"
        try:
            rows = self.manager.preview(order)
        except ValueError as exc:
            print(exc)
            return
        print(f"Top {min(PREVIEW_SIZE, len(self.manager.employees))} records "
              f"sorted by length of employment ({order}):")
        self._print_employee_table(rows)

    def query(self) -> None:
        if not self.manager.employees:
            print("No employee data loaded. Please import a list first.")
            return
        employee_id = self._ask("Enter employee ID: ")
        emp = self.manager.find_by_id(employee_id)
        if emp is None:
            print("Employee not found.")
            return
        self._print_employee_table([emp])

    # ----- Lottery ----------------------------------------------------------
    def configure_and_draw(self) -> None:
        if not self.manager.employees:
            print("No employee data loaded. Please import a list first.")
            return
        self.configurator.clear()
        if not self._configure_prizes():
            print("No prizes configured. Lottery cancelled.")
            return
        self._adjust_order()
        print(self.configurator.summary_text())
        if not self._is_yes(self._ask("Confirm and start the draw? (y/n): ")):
            print("Lottery cancelled.")
            return
        self.configurator.confirm()
        results = self.engine.execute_lottery(
            self._engine_employees(), self.configurator.to_engine_prizes()
        )
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.")
        self.display.display_results()

    def _configure_prizes(self) -> bool:
        print(f"You can configure up to {MAX_PRIZES} prizes.")
        while True:
            name = self._ask("Prize name: ")
            quantity_text = self._ask("Number of items (positive integer): ").strip()
            if not quantity_text.isdigit() or int(quantity_text) <= 0:
                print("Invalid quantity, must be a positive integer.")
                continue
            print("Weight rules: 1. Uniform  2. Points-based  3. Tenure-based")
            choice = self._ask("Select weight rule [1-3]: ").strip()
            if choice not in WEIGHT_CHOICES:
                print("Invalid weight rule selection.")
                continue
            allow = self._is_yes(self._ask("Allow repeated wins? (y/n): "))
            try:
                self.configurator.add_prize(
                    name, int(quantity_text), WEIGHT_CHOICES[choice], allow
                )
            except ValueError as exc:
                print(f"Invalid prize configuration: {exc}")
                continue
            print(f"Prize '{name.strip()}' added.")
            if self.configurator.total_prizes() >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._is_yes(self._ask("Add another prize? (y/n): ")):
                break
        return self.configurator.total_prizes() > 0

    def _adjust_order(self) -> None:
        if self.configurator.total_prizes() < 2:
            return
        if not self._is_yes(self._ask("Adjust prize order? (y/n): ")):
            return
        while True:
            print("Current draw order:")
            for index, prize in enumerate(self.configurator.prizes, start=1):
                print(f"  {index}. {prize.name}")
            text = self._ask("Enter 'from to' positions (e.g. 2 1), or press Enter to finish: ")
            text = text.strip()
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                print("Invalid input, please enter two numbers.")
                continue
            try:
                self.configurator.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                print(exc)

    # ----- Results ----------------------------------------------------------
    def view_results(self) -> None:
        if not self.has_results:
            print("No draw results yet. Run a lottery first.")
            return
        self.display.display_results()

    def view_fairness(self) -> None:
        if not self.has_results:
            print("No draw results yet. Run a lottery first.")
            return
        self.display.display_fairness_report(self._engine_employees())

    def save_results(self) -> None:
        if not self.has_results:
            print("No draw results to save. Run a lottery first.")
            return
        path = self.display.save_report(self._engine_employees())
        print(f"Results and fairness report saved to: {path}")


def main() -> None:
    try:
        LotterySystem().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
