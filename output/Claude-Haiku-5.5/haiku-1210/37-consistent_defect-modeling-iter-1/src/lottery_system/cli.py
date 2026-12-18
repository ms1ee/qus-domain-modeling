"""Command-line interface controlling the lottery process."""

from __future__ import annotations

import re

from lottery_system.models import CHENG_RU_GROUP, LI_BIN, MA_JIAQI, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner

_SPLIT_PATTERN = re.compile(r"[,\s]+")


class ExitRequested(Exception):
    """Raised when the input stream is closed or interrupted."""


def _ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        raise ExitRequested from None


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller for the whole lottery workflow."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None

    # ----- top level -----------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            if not self._setup_participants():
                print("No participant list loaded. Exiting.")
                return
            self._setup_prizes()
            self._run_lottery()
            self._show_summary()
        except ExitRequested:
            print("\nExiting lottery system.")

    # ----- participants --------------------------------------------------
    def _setup_participants(self) -> bool:
        while True:
            print("\n[Participant List]")
            print("1. Load built-in default list")
            print("2. Upload custom txt list (format: Name;Department Group per line)")
            print("0. Exit")
            choice = _ask("Select: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = _ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            elif choice == "0":
                return False
            else:
                print("Invalid option.")
                continue
            if self._verify_list(users, errors):
                self._show_groups()
                return True

    def _verify_list(self, users: list[User], errors: list[str]) -> bool:
        if errors:
            print("\nFormat errors found:")
            for error in errors:
                print(f"  - {error}")
        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("\nDuplicate names found (later occurrences):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if not errors and not duplicates:
            if not valid:
                print("The list contains no valid participants.")
                return False
            self.users = valid
            print(f"Loaded {len(valid)} valid participant(s).")
            return True

        print(
            "\nEnter 'remove' to delete invalid/duplicate data and continue, "
            "or 'terminate' to abort this upload."
        )
        while True:
            command = _ask("> ").lower()
            if command == "remove":
                if not valid:
                    print("No valid participants remain. Upload aborted.")
                    return False
                self.users = valid
                print(
                    f"Removed {len(errors)} format error(s) and "
                    f"{len(duplicates)} duplicate(s). "
                    f"{len(valid)} valid participant(s) loaded."
                )
                return True
            if command == "terminate":
                print("Upload terminated.")
                return False
            print("Unknown command. Use 'remove' or 'terminate'.")

    def _groups(self) -> list[tuple[str, int]]:
        return list(self.list_manager.get_group_info(self.users).items())

    def _show_groups(self) -> None:
        groups = self._groups()
        print(f"\nValid department groups ({len(self.users)} participants):")
        if not groups:
            print("  (none)")
        for index, (department, count) in enumerate(groups, start=1):
            print(f"  {index}. {department}: {count} people")

    # ----- prize configuration -------------------------------------------
    def _setup_prizes(self) -> None:
        while True:
            print("\n[Prize Configuration]")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Reorder lottery sequence")
            print("5. View prizes")
            print("6. View department groups")
            print("7. Start lottery")
            choice = _ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._view_prizes()
            elif choice == "6":
                self._show_groups()
            elif choice == "7":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting.")
                    continue
                return
            else:
                print("Invalid option.")

    def _select_groups(self) -> list[str]:
        groups = [department for department, _ in self._groups()]
        if not groups:
            return []
        print("Available department groups:")
        for index, department in enumerate(groups, start=1):
            print(f"  {index}. {department}")
        while True:
            raw = _ask("Select avoidance groups by number, comma-separated (blank for none): ")
            if not raw:
                return []
            parts = [p for p in _SPLIT_PATTERN.split(raw) if p]
            try:
                indexes = [int(p) for p in parts]
            except ValueError:
                print("Invalid input. Please enter numbers only.")
                continue
            if any(i < 1 or i > len(groups) for i in indexes):
                print("Number out of range.")
                continue
            return list(dict.fromkeys(groups[i - 1] for i in indexes))

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_raw = _ask("Quantity: ")
        if not quantity_raw.isdigit() or int(quantity_raw) < 1:
            print("Quantity must be a positive integer.")
            return
        drawer = _ask("Associated lottery person (blank for none): ") or None
        avoid_groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, int(quantity_raw), avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = _ask("Prize number: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        prize.avoid_groups = self._select_groups()
        print(f"Avoidance groups for '{prize.name}' updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = _ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(p) for p in _SPLIT_PATTERN.split(raw) if p]
        except ValueError:
            print("Invalid input. Please enter serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: each serial number must appear exactly once.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoidance groups: {avoid}"
            )

    # ----- lottery process -----------------------------------------------
    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery_manager = LotteryManager(self.users)
        print("\nThe lottery starts!")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)
        print("\nAll lottery rounds are finished.")

    def _describe_rules(self, prize) -> str:
        parts = ["previous winners are excluded"]
        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            parts.append("special rule for Li Bin: avoidance groups NOT applied")
        else:
            if prize.avoid_groups:
                parts.append(
                    "members of avoidance groups "
                    f"({', '.join(prize.avoid_groups)}) are drawn after others"
                )
            if self.lottery_manager is not None and self.lottery_manager.is_fallback_active(drawer):
                parts.append(
                    f"Cheng Ru group protection ACTIVE (pool limited to {CHENG_RU_GROUP})"
                )
        parts.append(f"lottery person: {drawer or 'None'}")
        return "; ".join(parts)

    def _run_round(self, index: int, total: int, prize) -> None:
        assert self.lottery_manager is not None
        print("\n" + "-" * 60)
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self._describe_rules(prize)}")
        print("-" * 60)

        round_winners: list[Winner] = []
        while True:
            command = _ask("Press Enter to start this round, or type 'terminate' to skip: ").lower()
            if command in ("", "terminate"):
                break
            print("Unknown command. Press Enter to start or type 'terminate'.")

        if command == "terminate":
            print("Round skipped.")
            self.lottery_manager.record_round_result(prize, round_winners)
            return

        while len(round_winners) < prize.quantity:
            position = len(round_winners) + 1
            command = _ask(
                f"[Enter] draw / 'pause' / 'terminate' ({position}/{prize.quantity}) > "
            ).lower()
            if command == "pause":
                if self._wait_while_paused() == "terminate":
                    print("Round terminated.")
                    break
                continue
            if command == "terminate":
                print("Round terminated.")
                break
            if command != "":
                print("Unknown command.")
                continue

            print(f"Currently drawing the {_ordinal(position)} winner...")
            winner = self.lottery_manager.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            round_winners.append(winner)
            print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}!"
            )

        self.lottery_manager.record_round_result(prize, round_winners)
        print(f"Round result: {len(round_winners)}/{prize.quantity} winner(s).")

    def _wait_while_paused(self) -> str:
        print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
        while True:
            command = _ask("(paused) > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return "continue"
            if command == "terminate":
                return "terminate"
            print("Unknown command. Use 'continue' or 'terminate'.")

    # ----- results -------------------------------------------------------
    def _show_summary(self) -> None:
        if self.lottery_manager is None:
            return
        prizes = self.prize_manager.get_prizes()
        result_manager = self.lottery_manager.result_manager
        grouped = result_manager.get_winners_by_prize(prizes)

        print("\n" + "=" * 60)
        print("Winner List (by prize level, then winning order)")
        print("=" * 60)
        if not any(grouped.values()):
            print("No winners.")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
            for w in winners:
                print(
                    f"  {w.winning_order:>3}. {w.user.name} ({w.user.department}) "
                    f"- {w.winning_time:%H:%M:%S}"
                )

        choice = _ask("\nExport results to txt file (CSV format)? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    """Start the interactive lottery system."""
    LotterySystemCLI().run()
