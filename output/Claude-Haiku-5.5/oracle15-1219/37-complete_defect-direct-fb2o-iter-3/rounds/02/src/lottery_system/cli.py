"""Command-line interface for the team building lottery system."""
from __future__ import annotations

import time

from lottery_system.config import FALLBACK_DRAWER, LI_BIN
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.8
SEPARATOR = "=" * 60


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, 11th...)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def prompt(message: str) -> str:
    """Read a stripped line of user input."""
    return input(message).strip()


class LotteryCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self) -> None:
        self._list_manager = ListManager()
        self._prize_manager = PrizeManager()
        self._result_manager = ResultManager()
        self._users: list[User] = []
        self._lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ flow
    def run(self) -> int:
        print(SEPARATOR)
        print("Company Team Building - Smart Lottery System")
        print(SEPARATOR)

        if not self._setup_user_list():
            print("Exiting.")
            return 0

        self._setup_prizes()
        self._lottery = LotteryManager(self._users)
        self._run_lottery()
        self._show_summary()
        self._offer_export()
        print("\nLottery finished. Thank you!")
        return 0

    # ------------------------------------------------------------ list setup
    def _setup_user_list(self) -> bool:
        """Choose and verify the participant list. Returns False if the user exits."""
        while True:
            print("\nSelect participant list source:")
            print("  1. Built-in team building list")
            print("  2. Upload custom txt list (each line: Name,Department Group)")
            print("  0. Exit")
            choice = prompt("Your choice: ")

            if choice == "0":
                return False
            if choice == "1":
                users, errors = self._list_manager.load_default_list()
            elif choice == "2":
                path = prompt("Path of txt file: ").strip("\"'")
                users, errors = self._list_manager.load_custom_list(path)
            else:
                print("Invalid choice.")
                continue

            valid = self._verify_list(users, errors)
            if valid is None:
                continue

            self._users = valid
            self._show_groups()
            return True

    def _verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        """Handle format errors and duplicates. Returns valid users or None to retry."""
        if errors:
            print(f"\n{len(errors)} format/file error(s) found:")
            for message in errors:
                print(f"  - {message}")
            choice = prompt("[r] Remove invalid entries and continue / [t] Terminate upload: ")
            if choice.lower() != "r":
                print("Upload terminated.")
                return None

        valid, duplicates = self._list_manager.validate_users(users)
        if duplicates:
            print(f"\n{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  - Duplicate: {user.name} ({user.department})")
            choice = prompt("[r] Remove duplicates and continue / [t] Terminate upload: ")
            if choice.lower() != "r":
                print("Upload terminated.")
                return None

        if not valid:
            print("No valid participants remain.")
            return None

        print(f"Loaded {len(valid)} participant(s).")
        return valid

    def _group_counts(self) -> dict[str, int]:
        return self._list_manager.get_group_info(self._users)

    def _show_groups(self) -> None:
        counts = self._group_counts()
        print("\nDepartment groups:")
        if not counts:
            print("  (none)")
            return
        for group, count in counts.items():
            print(f"  - {group}: {count} people")

    # ----------------------------------------------------------- prize setup
    def _setup_prizes(self) -> None:
        while True:
            print("\nPrize configuration:")
            print("  1. Load preset prizes")
            print("  2. Add custom prize")
            print("  3. View prize list")
            print("  4. Adjust lottery order")
            print("  5. View department groups")
            print("  6. Start lottery")
            choice = prompt("Your choice: ")

            if choice == "1":
                errors = self._prize_manager.load_default_prizes()
                if errors:
                    for message in errors:
                        print(f"  - {message}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_groups()
            elif choice == "6":
                if not self._prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                return
            else:
                print("Invalid choice.")

    def _add_custom_prize(self) -> None:
        name = prompt("Prize name: ")
        quantity = self._ask_quantity()
        avoid_groups = self._ask_avoid_groups()
        drawer = prompt("Associated lottery person (Enter for none): ") or None
        try:
            prize = self._prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print(f"Added prize: {self._format_prize(prize)}")
        except ValueError as exc:
            print(f"Could not add prize: {exc}")

    def _ask_quantity(self) -> int:
        while True:
            raw = prompt("Quantity (number of winners): ")
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    def _ask_avoid_groups(self) -> list[str]:
        groups = list(self._group_counts())
        if not groups:
            return []
        print("Department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        while True:
            raw = prompt("Groups to avoid (numbers or names, comma-separated; Enter for none): ")
            if not raw:
                return []
            selected: list[str] = []
            valid = True
            for token in (part.strip() for part in raw.split(",")):
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    selected.append(groups[int(token) - 1])
                    continue
                match = next((g for g in groups if g.casefold() == token.casefold()), None)
                if match is None:
                    print(f"Unknown group: '{token}'. Please try again.")
                    valid = False
                    break
                selected.append(match)
            if valid:
                return selected

    @staticmethod
    def _format_prize(prize: Prize) -> str:
        drawer = prize.associated_drawer or "None"
        avoid = ", ".join(prize.avoid_groups) or "None"
        return (
            f"{prize.name} | quantity: {prize.quantity} | "
            f"lottery person: {drawer} | avoid groups: {avoid}"
        )

    def _show_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize list (lottery order):")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {self._format_prize(prize)}")

    def _reorder_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Nothing to reorder.")
            return
        self._show_prizes()
        raw = prompt("Enter new order as serial numbers separated by spaces (Enter to keep): ")
        if not raw:
            return
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self._prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._show_prizes()
        else:
            print(f"Invalid order: each number from 1 to {len(prizes)} must appear exactly once.")

    # ------------------------------------------------------------ lottery run
    def _describe_rules(self, prize: Prize) -> str:
        parts = ["Previous winners are excluded."]
        if prize.associated_drawer == LI_BIN:
            parts.append("Special rule (Li Bin): group avoidance is not applied.")
        elif prize.avoid_groups:
            parts.append(f"Avoided groups: {', '.join(prize.avoid_groups)}.")
        if self._lottery is not None and self._lottery.is_fallback_active(prize):
            parts.append(
                f"Fallback active ({FALLBACK_DRAWER}): only Cheng Ru Group members are eligible."
            )
        return " ".join(parts)

    def _run_lottery(self) -> None:
        prizes = self._prize_manager.get_prizes()
        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n{SEPARATOR}")
            print(f"Round {round_no}/{total}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {self._describe_rules(prize)}")
            print(SEPARATOR)
            self._run_round(prize)

    def _run_round(self, prize: Prize) -> list[User]:
        """Draw the winners of one prize, honouring pause/continue/terminate commands."""
        lottery = self._lottery
        if lottery is None:
            raise RuntimeError("lottery is not initialised")

        winners: list[User] = []
        drawn = 0
        while drawn < prize.quantity:
            command = prompt(
                f"[Enter] draw the {ordinal(drawn + 1)} winner | 'pause' | 'terminate': "
            ).lower()

            if command == "terminate":
                print("Round terminated manually; remaining draws are skipped.")
                break
            if command == "pause":
                if self._pause_loop():
                    break
            elif command == "continue":
                print("Lottery is not paused.")
                continue
            elif command:
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)

            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants left for this prize; round ends.")
                break

            self._result_manager.add_winner(winner, prize)
            winners.append(winner)
            drawn += 1
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print(f"\nRound result ({len(winners)}/{prize.quantity} winner(s)):")
        if not winners:
            print("  (no winners)")
        for index, winner in enumerate(winners, start=1):
            print(f"  {index}. {winner.name} ({winner.department})")
        return winners

    def _pause_loop(self) -> bool:
        """Hold the lottery until 'continue' or 'terminate'. Returns True if terminated."""
        print("Lottery paused.")
        while True:
            command = prompt("Type 'continue' to resume or 'terminate' to skip this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return False
            if command == "terminate":
                print("Round terminated manually; remaining draws are skipped.")
                return True
            print("Unknown command.")

    # ---------------------------------------------------------- summary/export
    def _show_summary(self) -> None:
        prizes = self._prize_manager.get_prizes()
        grouped = self._result_manager.get_winners_by_prize(prizes)
        print(f"\n{SEPARATOR}")
        print("Final winner list")
        print(SEPARATOR)
        if not self._result_manager.get_all_winners():
            print("No winners were drawn.")
            return
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            if not winners:
                continue
            print(f"\n{prize.name}:")
            for winner in winners:
                print(f"  - {winner.user.name} ({winner.user.department})")

    def _offer_export(self) -> None:
        choice = prompt("\nExport winner list to txt file (CSV format)? [y/N]: ").lower()
        if choice not in ("y", "yes"):
            return
        _, message = self._result_manager.export_to_csv(self._prize_manager.get_prizes())
        print(message)


def main() -> int:
    """Program entry point."""
    try:
        return LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
        return 1
