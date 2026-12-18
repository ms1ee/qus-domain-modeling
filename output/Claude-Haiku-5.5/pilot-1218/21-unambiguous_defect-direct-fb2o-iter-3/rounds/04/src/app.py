"""Interactive command-line application that ties all modules together."""
from modules.employee_manager import EmployeeManager, EmployeeImportError, format_rows
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULES, MAX_PRIZES
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MAIN_MENU = """
==================== MAIN MENU ====================
1. Import employee list
2. View employee statistics
3. Preview / query employees
4. Configure rules and run lottery
5. View draw results
6. View fairness report
7. Save results and fairness report (TXT)
0. Exit
==================================================="""

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class App:
    """Command-line controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        print("=== Cheng Qingdao District 1 Lottery System ===")
        try:
            while True:
                print(MAIN_MENU)
                choice = self._input("Select an option: ").strip()
                if choice == "1":
                    self._import_list()
                elif choice == "2":
                    self._statistics()
                elif choice == "3":
                    self._preview_menu()
                elif choice == "4":
                    self._draw()
                elif choice == "5":
                    self._view_results()
                elif choice == "6":
                    self._fairness()
                elif choice == "7":
                    self._save()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Invalid option, please try again.")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")

    @staticmethod
    def _input(prompt):
        return input(prompt)

    # ------------------------------------------------------------------ #
    # 1. Import
    # ------------------------------------------------------------------ #
    def _import_list(self):
        path = self._input("Enter the employee list file path: ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(str(exc))
            return
        print(f"Imported {count} employee record(s) successfully.")
        print(self.manager.format_summary())

    # ------------------------------------------------------------------ #
    # 2. Statistics
    # ------------------------------------------------------------------ #
    def _statistics(self):
        if not self.manager.has_data():
            print("No employee data loaded. Please import an employee list first.")
            return
        print(self.manager.format_summary())

    # ------------------------------------------------------------------ #
    # 3. Preview / query
    # ------------------------------------------------------------------ #
    def _preview_menu(self):
        if not self.manager.has_data():
            print("No employee data loaded. Please import an employee list first.")
            return
        print("1. Top 10 by length of employment (ascending)")
        print("2. Top 10 by length of employment (descending)")
        print("3. Query by employee ID")
        choice = self._input("Select: ").strip()
        if choice == "1":
            print(format_rows(self.manager.preview(order="asc", limit=10)))
        elif choice == "2":
            print(format_rows(self.manager.preview(order="desc", limit=10)))
        elif choice == "3":
            employee_id = self._input("Enter employee ID: ").strip()
            record = self.manager.find_by_id(employee_id)
            if record is None:
                print(f"No employee found with ID {employee_id}.")
            else:
                print(format_rows([record]))
        else:
            print("Invalid option.")

    # ------------------------------------------------------------------ #
    # 4. Rule configuration and draw
    # ------------------------------------------------------------------ #
    def _draw(self):
        if not self.manager.has_data():
            print("No employee data loaded. Please import an employee list first.")
            return

        config = RuleConfig()
        while True:
            print("\n--- Current prize configuration ---")
            print(config.summary_text())
            print("\n1. Add prize")
            print("2. Change prize order")
            print("3. Remove prize")
            print("4. Finish configuration")
            print("0. Cancel draw")
            choice = self._input("Select: ").strip()
            if choice == "1":
                self._add_prize(config)
            elif choice == "2":
                self._reorder_prize(config)
            elif choice == "3":
                self._remove_prize(config)
            elif choice == "4":
                if not config.prizes:
                    print("Please add at least one prize.")
                    continue
                break
            elif choice == "0":
                print("Draw cancelled.")
                return
            else:
                print("Invalid option.")

        print("\n--- Rule summary ---")
        print(config.summary_text())
        if config.has_duplicate_risk():
            print("WARNING: Risk of repeated winners - some prizes allow the same "
                  "employee to win more than one prize.")
        confirm = self._input("Confirm and start the draw? (y/n): ").strip().lower()
        if confirm != "y":
            print("Draw cancelled.")
            return

        try:
            results = self.engine.execute_lottery(self.manager.employees, config.to_list())
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return

        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed. Use option 5 to view results.")

    def _add_prize(self, config):
        if len(config.prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return
        name = self._input("Prize name (must be unique): ").strip()
        quantity_raw = self._input("Number of items (positive integer): ").strip()
        if not quantity_raw.isdigit() or int(quantity_raw) <= 0:
            print("Number of items must be a positive integer.")
            return
        print("Weight rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        rule_choice = self._input("Select weight rule (1/2/3): ").strip()
        if rule_choice not in WEIGHT_CHOICES:
            print("Invalid weight rule.")
            return
        dup_raw = self._input("Allow repeated wins for this prize? (y/n): ").strip().lower()
        try:
            config.add_prize(
                name=name,
                quantity=int(quantity_raw),
                weight_rule=WEIGHT_CHOICES[rule_choice],
                allow_duplicate=(dup_raw == "y"),
            )
            print(f"Prize '{name}' added ({WEIGHT_RULES[WEIGHT_CHOICES[rule_choice]]}).")
        except RuleConfigError as exc:
            print(str(exc))

    def _reorder_prize(self, config):
        if len(config.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        src_raw = self._input("Prize number to move: ").strip()
        dst_raw = self._input("New position: ").strip()
        if not (src_raw.isdigit() and dst_raw.isdigit()):
            print("Please enter valid numbers.")
            return
        try:
            config.move_prize(int(src_raw) - 1, int(dst_raw) - 1)
            print("Prize order updated.")
        except RuleConfigError as exc:
            print(str(exc))

    def _remove_prize(self, config):
        if not config.prizes:
            print("No prizes to remove.")
            return
        idx_raw = self._input("Prize number to remove: ").strip()
        if not idx_raw.isdigit():
            print("Please enter a valid number.")
            return
        try:
            removed = config.remove_prize(int(idx_raw) - 1)
            print(f"Prize '{removed['name']}' removed.")
        except RuleConfigError as exc:
            print(str(exc))

    # ------------------------------------------------------------------ #
    # 5-7. Results, fairness, saving
    # ------------------------------------------------------------------ #
    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def _fairness(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")
