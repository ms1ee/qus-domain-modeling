from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

BANNER = "=== Company Team Building Smart Lottery System ==="


def _ask(prompt: str) -> str:
    return input(prompt)


class LotterySystemCLI:
    """Command-line controller for the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.groups: list[str] = []
        self.lottery_manager: LotteryManager | None = None

    def run(self) -> int:
        try:
            print(BANNER)
            self._load_user_list()
            self._configure_prizes()
            self._run_lottery()
            self._show_summary()
            self._export_prompt()
            print("Lottery finished. Thank you!")
        except (EOFError, KeyboardInterrupt):
            print("\nInput closed. Exiting.")
            return 1
        return 0

    # ----- list loading -----

    def _load_user_list(self) -> None:
        while True:
            print("\n--- List Loading ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format per line: Name,Department Group)")
            choice = _ask("Select option: ").strip()
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                if self._accept_list(users, errors):
                    return
            elif choice == "2":
                path = _ask("Enter txt file path: ").strip().strip('"')
                users, errors = self.list_manager.load_custom_list(path)
                if self._accept_list(users, errors):
                    return
            else:
                print("Invalid option.")

    def _accept_list(self, users: list[User], errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors)
        problems.extend(
            f"Duplicate name: '{user.name}' ({user.department}) - repeated entry"
            for user in duplicates
        )
        if problems:
            print("Problems detected in list:")
            for problem in problems:
                print(f"  - {problem}")
            print("Type 'remove' to remove invalid/duplicate data and continue,")
            print("or 'terminate' to abort this upload.")
            while True:
                command = _ask("> ").strip().lower()
                if command == "remove":
                    break
                if command == "terminate":
                    print("Upload terminated.")
                    return False
                print("Please type 'remove' or 'terminate'.")

        if not valid:
            print("No valid users found.")
            return False

        self.users = valid
        self.lottery_manager = None
        print(f"Loaded {len(valid)} valid users.")
        self._print_groups()
        return True

    def _print_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        self.groups = list(info.keys())
        print("Valid department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ----- prize configuration -----

    def _configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. View prizes")
            print("5. Reorder prizes (lottery sequence)")
            print("6. View department groups")
            print("7. Finish configuration")
            choice = _ask("Select option: ").strip()

            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._print_groups()
            elif choice == "7":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before finishing.")
                    continue
                self._show_prizes()
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Associated: {drawer} | Avoid: {avoid}"
            )

    def _select_groups(self, prompt: str) -> list[str] | None:
        text = _ask(prompt).strip()
        if not text:
            return []
        selected: list[str] = []
        for token in text.replace("\uff0c", ",").split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(self.groups):
                name = self.groups[int(token) - 1]
            else:
                matches = [g for g in self.groups if g.lower() == token.lower()]
                if not matches:
                    print(f"Unknown group: {token}")
                    return None
                name = matches[0]
            if name not in selected:
                selected.append(name)
        return selected

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ").strip()
        quantity_text = _ask("Quantity: ").strip()
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        drawer = _ask("Associated lottery person (Enter to skip): ").strip() or None
        self._show_groups_hint()
        groups = self._select_groups(
            "Avoidance groups (numbers or names, comma-separated, Enter to skip): "
        )
        if groups is None:
            print("Cancelled.")
            return
        try:
            self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Failed: {exc}")

    def _show_groups_hint(self) -> None:
        if self.groups:
            print("Available groups: " + "; ".join(
                f"{i}={g}" for i, g in enumerate(self.groups, start=1)
            ))

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = _ask("Select prize number: ").strip()
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(text) - 1]
        self._show_groups_hint()
        groups = self._select_groups(
            "Avoidance groups (numbers or names, comma-separated, Enter for none): "
        )
        if groups is None:
            print("Cancelled.")
            return
        if self.prize_manager.set_avoid_groups(prize.name, groups):
            print("Avoidance groups updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Nothing to reorder.")
            return
        self._show_prizes()
        text = _ask("Enter new sequence as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid sequence. Each serial number must appear exactly once.")

    # ----- lottery process -----

    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery_manager = LotteryManager(self.users)
        print("\n=== Lottery Starts ===")
        total = len(prizes)
        for round_index, prize in enumerate(prizes, start=1):
            print(f"\n===== Round {round_index}/{total}: {prize.name} | Quantity: {prize.quantity} =====")
            for rule in self.lottery_manager.describe_rules(prize):
                print(f"  Rule: {rule}")
            _ask("Press Enter to start this round...")
            self._run_round(prize)

    def _await_command(self) -> str:
        while True:
            command = _ask(
                "Press Enter to draw next winner (or type 'pause' / 'terminate'): "
            ).strip().lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = _ask("(paused) > ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause', or 'terminate'.")

    def _run_round(self, prize: Prize) -> None:
        drawn: list[User] = []
        for index in range(1, prize.quantity + 1):
            command = self._await_command()
            if command == "terminate":
                print("Round terminated by user.")
                break
            print(f"Currently drawing the {index}th winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize.")
                break
            self.result_manager.add_winner(user, prize)
            drawn.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery_manager.record_round_result(prize, drawn)

        print(f"\nRound results for {prize.name}:")
        if not drawn:
            print("  (no winners)")
        for position, user in enumerate(drawn, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    # ----- summary and export -----

    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List ===")
        for prize_name, winners in grouped.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.sequence}. {winner.user.name} | "
                    f"{winner.user.department} | {winner.prize_name} | {winner.won_at}"
                )

    def _export_prompt(self) -> None:
        answer = _ask("Export winner list to txt (CSV format)? (y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> int:
    return LotterySystemCLI().run()
