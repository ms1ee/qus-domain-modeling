"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from lottery_system.constants import DRAWER_OPTIONS
from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery: LotteryManager | None = None

    # ----- entry point --------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        if not self._setup_participants():
            print("Exiting.")
            return
        self._show_group_info()
        if not self._configure_prizes():
            print("Exiting.")
            return
        self._run_lottery()

    # ----- participants -------------------------------------------------
    def _setup_participants(self) -> bool:
        while True:
            print("\n[Participant List]")
            print("1. Load built-in default list")
            print("2. Upload custom txt list (each line: Name,Department Group)")
            print("0. Exit")
            choice = _ask("Select an option: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = _ask("Enter the txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            if errors or duplicates:
                for error in errors:
                    print(f"  [Error] {error}")
                for dup in duplicates:
                    print(
                        f"  [Duplicate] {dup.name} ({dup.department}) appears more "
                        "than once; later entries are ignored."
                    )
                print(f"  Valid participants: {len(valid)}")
                decision = ""
                while decision not in ("r", "t"):
                    decision = _ask(
                        "Remove invalid/duplicate data and continue? "
                        "[r] remove and continue / [t] terminate upload: "
                    ).lower()
                if decision == "t":
                    print("Upload terminated.")
                    continue

            if not valid:
                print("No valid participants found.")
                continue
            self.users = valid
            print(f"Loaded {len(valid)} participants.")
            return True

    def _show_group_info(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\n[Department Groups]")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"{index}. {department}: {count} people")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ----- prize configuration ------------------------------------------
    def _configure_prizes(self) -> bool:
        """Return True to start the lottery, False to exit."""
        while True:
            print("\n[Prize Configuration]")
            self._print_prizes()
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Reorder prizes")
            print("4. Start lottery")
            print("0. Exit")
            choice = _ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  [Error] {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting.")
                else:
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("(No prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"{index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        while True:
            quantity_text = _ask("Quantity: ")
            if quantity_text.isdigit() and int(quantity_text) > 0:
                quantity = int(quantity_text)
                break
            print("Quantity must be a positive integer.")
        groups = self._choose_avoid_groups()
        drawer = self._choose_drawer()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _choose_avoid_groups(self) -> list[str]:
        names = self._group_names()
        print("Department groups:")
        for index, group in enumerate(names, start=1):
            print(f"  {index}. {group}")
        raw = _ask("Avoid groups (numbers or names, comma-separated; blank for none): ")
        selected: list[str] = []
        for token in [item.strip() for item in raw.split(",") if item.strip()]:
            if token.isdigit() and 1 <= int(token) <= len(names):
                group = names[int(token) - 1]
            elif token in names:
                group = token
            else:
                print(f"Unknown group '{token}', ignored.")
                continue
            if group not in selected:
                selected.append(group)
        return selected

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        print("  0. None")
        for index, drawer in enumerate(DRAWER_OPTIONS, start=1):
            print(f"  {index}. {drawer}")
        raw = _ask("Choose a number, type a custom name, or leave blank for none: ")
        if not raw or raw == "0":
            return None
        if raw.isdigit():
            if 1 <= int(raw) <= len(DRAWER_OPTIONS):
                return DRAWER_OPTIONS[int(raw) - 1]
            print("Invalid choice, no lottery person set.")
            return None
        return raw

    def _reorder_prizes(self) -> None:
        if len(self.prize_manager.get_prizes()) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self._print_prizes()
        raw = _ask("Enter new order as serial numbers, e.g. 2,1,3: ")
        try:
            order = [int(token) for token in raw.split(",") if token.strip()]
        except ValueError:
            print("Invalid input. Use comma-separated numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: every serial number must be used exactly once.")

    # ----- lottery process ----------------------------------------------
    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery = LotteryManager(self.users)
        print("\n[Lottery Start]")
        print(
            "Commands: Enter = draw next | pause = interrupt | "
            "continue = resume (while paused) | terminate = end current round"
        )
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)
        self._show_final_results(prizes)
        self._maybe_export(prizes)

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.get_rule_description(prize)}")

        round_winners = []
        attempted = False
        drawn = 0
        while drawn < prize.quantity:
            action = self._await_action()
            if action == "terminate":
                print("Round terminated; remaining winners for this prize are skipped.")
                break
            attempted = True
            print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize.")
                break
            drawn += 1
            round_winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        if attempted:
            self.lottery.finish_round(prize, round_winners)

        print(f"Round {index} results:")
        if round_winners:
            for position, user in enumerate(round_winners, start=1):
                print(f"  {position}. {user.name} ({user.department})")
        else:
            print("  (no winners)")

    def _await_action(self) -> str:
        """Wait for operator input. Returns 'draw' or 'terminate'."""
        while True:
            command = _ask("[Enter] draw / pause / terminate: ").lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    paused_command = _ask("(paused) ").lower()
                    if paused_command == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if paused_command == "terminate":
                        return "terminate"
                    print("While paused, type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _show_final_results(self, prizes: list[Prize]) -> None:
        print("\n[Final Winner List]")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  - {winner.user.name} | {winner.user.department} | {prize.name}")

    def _maybe_export(self, prizes: list[Prize]) -> None:
        choice = _ask("Export winner list to txt (CSV format)? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nLottery cancelled.")


if __name__ == "__main__":
    main()
