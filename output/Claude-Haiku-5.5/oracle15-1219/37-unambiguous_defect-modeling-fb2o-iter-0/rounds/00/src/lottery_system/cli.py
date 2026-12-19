"""Command-line interface: list setup, prize configuration, lottery control and results."""

from __future__ import annotations

from typing import Optional

from lottery_system.models import Prize, User, normalize_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rule
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(n: int) -> str:
    """Return the ordinal form of a positive integer, e.g. 1 -> '1st'."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.groups: dict[str, int] = {}

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        try:
            return input(prompt).strip()
        except EOFError:
            print()
            raise SystemExit(0)

    def _refresh_groups(self) -> None:
        self.groups = self.list_manager.get_group_info(self.users)

    def _show_groups(self) -> None:
        if not self.groups:
            print("No department groups available. Load a participant list first.")
            return
        print("\nDepartment groups:")
        for idx, (group, count) in enumerate(self.groups.items(), start=1):
            print(f"  {idx}. {group}: {count} member(s)")

    # --------------------------------------------------------------- list setup
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        if not self._setup_list():
            print("Goodbye.")
            return
        self._main_menu()

    def _setup_list(self) -> bool:
        while True:
            print("\n--- Participant List ---")
            print("1. Load built-in default list")
            print("2. Upload custom txt list")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path (format: name,department per line): ")
                users, errors = self.list_manager.load_custom_list(path)
            elif choice == "0":
                return False
            else:
                print("Invalid option.")
                continue
            if self._review_list(users, errors):
                self._refresh_groups()
                return True

    def _review_list(self, users: list[User], errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} participant(s).")
            return True

        print("\nValidation found problems:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate Name: {dup.name} ({dup.department}) already exists in the list")
        print(f"Valid participants: {len(valid)}")

        while True:
            print("Options: r = remove invalid/duplicate data and continue | "
                  "m = manually remove names and continue | c = terminate upload")
            choice = self._ask("Select: ").lower()
            if choice == "r":
                if not valid:
                    print("No valid participants remain.")
                    return False
                self.users = valid
                print(f"Loaded {len(valid)} participant(s); invalid data removed.")
                return True
            if choice == "m":
                print("Current valid names: " + ", ".join(u.name for u in valid))
                raw = self._ask("Enter names to remove (comma-separated): ")
                to_remove = {normalize_text(t) for t in raw.split(",") if t.strip()}
                remaining = [u for u in valid if normalize_text(u.name) not in to_remove]
                if not remaining:
                    print("No participants remain.")
                    return False
                self.users = remaining
                print(f"Loaded {len(remaining)} participant(s).")
                return True
            if choice == "c":
                print("Upload terminated.")
                return False
            print("Invalid option.")

    # --------------------------------------------------------------- main menu
    def _main_menu(self) -> None:
        while True:
            print("\n--- Main Menu ---")
            print("1. Show department groups and member counts")
            print("2. Load preset prizes")
            print("3. Add custom prize")
            print("4. Set avoidance groups for a prize")
            print("5. Show prizes")
            print("6. Reorder prizes")
            print("7. Start lottery")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._show_groups()
            elif choice == "2":
                self._load_presets()
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._show_prizes()
            elif choice == "6":
                self._reorder_prizes()
            elif choice == "7":
                self._start_lottery()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option.")

    def _load_presets(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Preset prizes loaded." if not errors else "Preset prizes loaded with warnings.")

    def _parse_group_selection(self, text: str) -> tuple[Optional[list[str]], str]:
        """Parse comma-separated group names or serial numbers. Returns (groups, error)."""
        if not text.strip():
            return [], ""
        group_names = list(self.groups.keys())
        selected: list[str] = []
        for token in text.split(","):
            item = token.strip()
            if not item:
                continue
            if item.isdigit() and 1 <= int(item) <= len(group_names):
                match = group_names[int(item) - 1]
            else:
                match = next(
                    (g for g in group_names if normalize_text(g) == normalize_text(item)),
                    None,
                )
                if match is None:
                    return None, f"Unknown group: {item}"
            if match not in selected:
                selected.append(match)
        return selected, ""

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._ask("Associated lottery person (optional, Enter to skip): ")
        self._show_groups()
        groups_text = self._ask("Avoidance groups (names or numbers, comma-separated, Enter for none): ")
        groups, error = self._parse_group_selection(groups_text)
        if groups is None:
            print(error)
            return
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {name}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for idx, prize in enumerate(prizes, start=1):
            print(
                f"  {idx}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {prize.associated_drawer or '-'} | "
                f"avoid groups: {', '.join(prize.avoid_groups) or '-'}"
            )

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        choice = self._ask("Select prize serial number: ")
        if not choice.isdigit() or not (1 <= int(choice) <= len(prizes)):
            print("Invalid prize number.")
            return
        prize = prizes[int(choice) - 1]
        self._show_groups()
        text = self._ask("Avoidance groups (names or numbers, comma-separated, Enter for none): ")
        groups, error = self._parse_group_selection(text)
        if groups is None:
            print(error)
            return
        prize.avoid_groups = groups
        print(f"Avoidance groups for '{prize.name}': {', '.join(groups) or 'none'}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every prize serial number must appear exactly once.")

    # ----------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.users:
            print("No participants loaded. Load a participant list first.")
            return
        if not prizes:
            print("No prizes configured. Add prizes first.")
            return
        if self._ask(f"Start lottery with {len(prizes)} round(s)? (y/n): ").lower() != "y":
            return

        lottery = LotteryManager(self.users)
        results = ResultManager()
        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total, prize, lottery, results)

        self._show_final(prizes, results)
        if self._ask("Export winner list to txt file? (y/n): ").lower() == "y":
            _, message = results.export_to_csv(prizes)
            print(message)

    def _run_round(
        self,
        round_no: int,
        total: int,
        prize: Prize,
        lottery: LotteryManager,
        results: ResultManager,
    ) -> None:
        print(f"\n=== Round {round_no}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rule(prize)}")
        print("Commands: Enter = draw next winner | pause | terminate")

        round_winners: list[Winner] = []
        while len(round_winners) < prize.quantity:
            next_no = len(round_winners) + 1
            command = self._ask(f"[{ordinal(next_no)} winner] > ").lower()
            if command == "terminate":
                print("Current round terminated; skipping remaining winners.")
                break
            if command == "pause":
                print("Lottery paused.")
                if not self._wait_for_resume():
                    print("Current round terminated; skipping remaining winners.")
                    break
            elif command not in ("", "continue"):
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            print(f"Currently drawing the {ordinal(next_no)} winner...")
            user = lottery.draw_winner(prize)
            if user is None:
                print("No eligible candidates remain for this prize.")
                break
            winner = results.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"\n--- Round {round_no} results: {prize.name} ---")
        if not round_winners:
            print("No winners in this round.")
        for winner in round_winners:
            print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    def _wait_for_resume(self) -> bool:
        """Return True to continue the lottery, False to terminate the current round."""
        while True:
            command = self._ask("Paused. Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command. Type 'continue' or 'terminate'.")

    def _show_final(self, prizes: list[Prize], results: ResultManager) -> None:
        print("\n=== Final Winner List ===")
        winners = results.get_sorted_winners(prizes)
        if not winners:
            print("No winners were drawn.")
            return
        current: Optional[str] = None
        for winner in winners:
            if winner.prize_name != current:
                current = winner.prize_name
                print(f"\n[{current}]")
            print(
                f"  {winner.winning_order}. {winner.user.name} "
                f"({winner.user.department}) - {winner.prize_name}"
            )


def main() -> None:
    """Entry point for the command-line application."""
    try:
        LotteryCLI().run()
    except KeyboardInterrupt:
        print("\nExited.")


if __name__ == "__main__":
    main()
