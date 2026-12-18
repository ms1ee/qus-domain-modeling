"""Interactive command-line application for the lottery system."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


class LotteryApp:
    """Main menu controller that wires all modules together."""

    MENU_ITEMS = [
        ("1", "Import employee list"),
        ("2", "Show employee statistics"),
        ("3", "Preview employees (top 10 by length of employment)"),
        ("4", "Query employee by ID"),
        ("5", "Configure prizes and run lottery"),
        ("6", "View draw results"),
        ("7", "Show fairness report"),
        ("8", "Save draw results and fairness report (TXT)"),
        ("0", "Exit"),
    ]

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self._handlers = {
            "1": self._import_list,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._show_fairness_report,
            "8": self._save_outputs,
        }

    def run(self):
        print("=" * 60)
        print("Cheng Qingdao District 1 Lottery System")
        print("=" * 60)
        while True:
            self._print_menu()
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = self._handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- helpers -----

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _print_menu(self):
        print()
        print("-" * 60)
        for key, label in self.MENU_ITEMS:
            print(f"  {key}. {label}")
        print("-" * 60)

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee data loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ----- menu actions -----

    def _import_list(self):
        path = self._ask("Enter the path of the employee list (CSV/TXT): ")
        if not path:
            print("No file path provided.")
            return
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            print("导入已终止，请修正文件后重试。")
            return
        except (OSError, ValueError) as exc:
            print(f"导入失败：{exc}")
            print("导入已终止，请修正文件后重试。")
            return
        print(f"Import successful: {count} employee record(s) loaded from {path}.")
        self.manager.print_statistics()

    def _show_statistics(self):
        if not self._require_employees():
            return
        self.manager.print_statistics()

    def _preview(self):
        if not self._require_employees():
            return
        order = self._ask("Sort by length of employment: 'asc' or 'desc' [desc]: ").lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        self.manager.print_preview(order)

    def _query(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        if not employee_id:
            print("No employee ID provided.")
            return
        self.manager.print_query(employee_id)

    def _run_lottery(self):
        if not self._require_employees():
            return
        if not self.configurator.configure():
            return
        prizes = self.configurator.get_prizes()
        self.engine.confirmed = True
        print("\nStarting lottery draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\n=== Draw Results ===")
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def _view_results(self):
        self.display.display_results()

    def _show_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_outputs(self):
        if not self._require_employees():
            return
        results_path = self.display.save_results()
        print(f"Draw results saved to: {results_path}")
        report_path = self.display.save_report(self.manager.employees)
        print(f"Fairness report saved to: {report_path}")
