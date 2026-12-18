"""Interactive command-line interface for the lottery system."""
from __future__ import annotations

import re

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner, sort_prizes_by_level


def ordinal(n: int) -> str:
    """Return the English ordinal for a positive integer."""
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rules(prize: Prize) -> list[str]:
    """Build human-readable rule descriptions for a prize round."""
    drawer = prize.associated_drawer
    rules = ["Previous winners are excluded from this round."]
    if drawer:
        rules.append(f"Lottery person: {drawer}.")
    if normalize(drawer) == normalize(LI_BIN):
        rules.append("Relaxed filtering: group avoidance rules are not applied.")
    elif prize.avoid_groups:
        rules.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
    else:
        rules.append("No avoided groups.")
    if normalize(drawer) == normalize(MA_JIAQI):
        rules.append(
            f"Fallback protection: if the last two draws by {CHEN_QIXIAN} and {JIN_DUO} "
            f"had no {CHENG_RU_GROUP} winners, only {CHENG_RU_GROUP} members are eligible."
        )
    return rules


class LotteryCLI:
    """Drives the full lottery process through the terminal."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ---------------------------------------------------------------- main flow
    def run(self) -> None:
        try:
            print("=" * 60)
            print("  Company Team Building Smart Lottery System")
            print("=" * 60)
            self._setup_participants()
            self._setup_prizes()
            self._run_lottery()
            self._show_summary()
            self._export_prompt()
        except (EOFError, KeyboardInterrupt):
            print("\nProgram exited.")

    # --------------------------------------------------------- participant step
    def _setup_participants(self) -> None:
        while True:
            print("\n=== Step 1: Participant list ===")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list")
            choice = self._ask("Select an option (1/2): ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter the txt file path (one 'name,department' per line): ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            resolved = self._resolve_users(users, errors)
            if resolved is None:
                print("Upload terminated. Please choose the list again.")
                continue
            if not resolved:
                print("No valid participants found. Please choose the list again.")
                continue
            self.users = resolved
            break

        print(f"\nParticipants loaded: {len(self.users)}")
        self._show_groups()

    def _resolve_users(self, users: list[User], errors: list[str]) -> list[User] | None:
        """Handle format errors and duplicates interactively. Returns None to terminate."""
        if errors:
            print(f"\nFound {len(errors)} format error(s):")
            for error in errors:
                print("  " + error)
            choice = self._ask("[1] Skip invalid lines and continue  [2] Terminate upload: ")
            if choice != "1":
                return None

        working = list(users)
        while True:
            valid, duplicates = self.list_manager.validate_users(working)
            if not duplicates:
                return valid
            print(f"\nFound {len(duplicates)} duplicate entr(y/ies):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            choice = self._ask(
                "[1] Remove duplicates (keep first occurrence)  "
                "[2] Terminate upload  [3] Manually remove names: "
            )
            if choice == "1":
                return valid
            if choice == "2":
                return None
            if choice == "3":
                raw = self._ask("Enter names to remove (comma separated): ")
                names = {normalize(part) for part in raw.split(",") if part.strip()}
                working = [user for user in working if normalize(user.name) not in names]
            else:
                print("Invalid option.")

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("Valid department groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} people")

    # ------------------------------------------------------------- prize step
    def _setup_prizes(self) -> None:
        while True:
            print("\n=== Step 2: Prize configuration ===")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Reorder lottery rounds")
            print("4. Show current prizes")
            print("5. Finish configuration and start lottery")
            choice = self._ask("Select an option (1-5): ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print("Skipped: " + error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups = self._select_groups()
        drawer = self._ask("Associated lottery person (leave empty for none): ") or None
        if drawer and not any(normalize(user.name) == normalize(drawer) for user in self.users):
            print(f"Warning: '{drawer}' is not in the participant list.")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self._ask("Avoidance groups (numbers or names, comma separated, empty for none): ")
        selected: list[str] = []
        for token in [part.strip() for part in raw.split(",") if part.strip()]:
            group_name = None
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group_name = groups[int(token) - 1]
            else:
                for group in groups:
                    if normalize(group) == normalize(token):
                        group_name = group
                        break
            if group_name is None:
                print(f"Unknown group ignored: {token}")
            elif group_name not in selected:
                selected.append(group_name)
        return selected

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces or commas (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in re.split(r"[\s,]+", raw) if token]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
        else:
            print("Invalid order: each serial number must be used exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid: {groups} | lottery person: {drawer}"
            )

    # ---------------------------------------------------------- lottery step
    def _run_lottery(self) -> None:
        self.lottery_manager = LotteryManager(self.users)
        print("\n=== Step 3: Lottery ===")
        for round_no, prize in enumerate(self.prize_manager.get_prizes(), start=1):
            self._run_round(round_no, prize)
        print("\nAll lottery rounds finished.")

    def _run_round(self, round_no: int, prize: Prize) -> None:
        manager = self.lottery_manager
        assert manager is not None
        print(f"\n--- Round {round_no}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for rule in describe_rules(prize):
            print("  * " + rule)

        round_winners: list[Winner] = []
        drawn = 0
        while drawn < prize.quantity:
            command = self._ask(
                f"[Next: {ordinal(drawn + 1)} winner] Press Enter to draw, "
                "'pause' to pause, 'terminate' to end this round: "
            ).lower()
            if command == "terminate":
                print("Current round terminated.")
                break
            if command == "pause":
                if not self._paused():
                    print("Current round terminated.")
                    break
                continue
            if command != "":
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            user = manager.draw_winner(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            print("Current round results:")
            for item in round_winners:
                print(f"  {item.winning_order}. {item.user.name} ({item.user.department})")

        if round_winners:
            print(f"Round {round_no} finished with {len(round_winners)} winner(s).")
        else:
            print(f"Round {round_no} finished with no winners.")

    def _paused(self) -> bool:
        """Pause until 'continue' (True) or 'terminate' (False) is entered."""
        print("Lottery paused.")
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command.")

    # ------------------------------------------------------------ result step
    def _show_summary(self) -> None:
        print("\n=== Final winner list (by prize level, then winning order) ===")
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            print(f"\n{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize.name}"
                )

    def _export_prompt(self) -> None:
        choice = self._ask("\nExport the winner list to a file? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)
        print("Thank you for using the lottery system.")
