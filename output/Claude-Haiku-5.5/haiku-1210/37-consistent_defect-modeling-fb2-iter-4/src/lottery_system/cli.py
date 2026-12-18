"""Command-line interface controlling the lottery process."""
from __future__ import annotations

from lottery_system.models import Prize, User, prize_level  # noqa: F401
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    FALLBACK_SOURCE_DRAWERS,
    FALLBACK_TARGET_DRAWER,
    SPECIAL_DRAWER,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rules(prize: Prize) -> list[str]:
    """Human-readable rule description for a prize round."""
    rules = ["Previous winners are excluded."]
    drawer = (prize.associated_drawer or "").strip()
    drawer_key = drawer.casefold()
    if drawer:
        rules.append(f"Lottery person: {drawer}.")
    if drawer_key == SPECIAL_DRAWER.casefold():
        rules.append("Special rule: avoidance groups are NOT applied.")
    elif prize.avoid_groups:
        rules.append(
            f"Avoidance group(s) {', '.join(prize.avoid_groups)} remain eligible "
            "but are drawn after other members."
        )
    if drawer_key == FALLBACK_TARGET_DRAWER.casefold():
        rules.append(
            f"Fallback: if neither {' nor '.join(FALLBACK_SOURCE_DRAWERS)} drew a "
            f"{CHENG_RU_GROUP} member last time, only {CHENG_RU_GROUP} members are eligible."
        )
    return rules


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.results = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print("\nMain Menu")
            print("  1. Load participant list")
            print("  2. View department groups")
            print("  3. Configure prizes")
            print("  4. Start lottery")
            print("  5. Show results")
            print("  6. Export results to txt (CSV format)")
            print("  0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management ----------------------------------------------
    def load_participants(self) -> None:
        if self.lottery_done:
            print("The lottery has already been completed; the participant list is locked.")
            return
        print("1. Built-in team building list")
        print("2. Upload custom txt list (each line: 'Name,Department Group' or 'Name;Department Group')")
        choice = self._ask("Select a source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            if not path:
                print("No path given.")
                return
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid option.")
            return

        if errors:
            print(f"Found {len(errors)} problem(s):")
            for error in errors:
                print(f"  {error}")
            while True:
                decision = self._ask(
                    "Enter 'r' to remove invalid data and continue, or 't' to terminate upload: "
                ).lower()
                if decision == "t":
                    print("Upload terminated. Participant list unchanged.")
                    return
                if decision == "r":
                    break
                print("Please enter 'r' or 't'.")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (only the first occurrence is kept):")
            for dup in duplicates:
                print(f"  {dup.name} ({dup.department})")
        if not valid:
            print("No valid participants loaded.")
            return
        self.users = valid
        print(f"Loaded {len(self.users)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s), {len(info)} group(s).")

    # ----- prize configuration ------------------------------------------
    def configure_prizes(self) -> None:
        if self.lottery_done:
            print("The lottery has already been completed; prizes are locked.")
            return
        while True:
            print("\nPrize Configuration")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Reorder lottery sequence")
            print("  4. Show prizes")
            print("  0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "0":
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
        drawer = self._ask("Associated lottery person (leave blank for none): ")
        groups_text = self._ask("Avoidance groups, comma separated (leave blank for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Invalid input: use integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print(f"Invalid order: please give each serial number from 1 to {len(prizes)} exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "none"
            groups = ", ".join(prize.avoid_groups) or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoidance groups: {groups}"
            )

    # ----- lottery process ----------------------------------------------
    def start_lottery(self) -> None:
        if self.lottery_done:
            print("The lottery has already been completed. Restart the program to run again.")
            return
        if not self.users:
            print("Load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure at least one prize first.")
            return
        total_slots = sum(p.quantity for p in prizes)
        if total_slots > len(self.users):
            print(
                f"Warning: {total_slots} winner slots but only {len(self.users)} participant(s); "
                "some rounds may end early."
            )

        self.lottery = LotteryManager(self.users)
        print("\nLottery started. Commands: [Enter] draw next winner | 'pause' | 'terminate' (end current round)")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)
        self.lottery_done = True
        print("\nAll rounds completed.")
        self.show_results()
        if self.results.get_all_winners():
            if self._ask("Export results to txt now? (y/n): ").lower() == "y":
                self.export_results()

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for rule in describe_rules(prize):
            print(f"  - {rule}")

        round_winners: list[Winner] = []
        drawn = 0
        while drawn < prize.quantity:
            next_no = drawn + 1
            command = self._ask(
                f"[Enter] draw the {ordinal(next_no)} winner | 'pause' | 'terminate': "
            ).lower()
            if command == "pause":
                if self._paused_loop() == "terminate":
                    break
                continue
            if command == "terminate":
                print("Round terminated early.")
                break
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command not in ("", "draw"):
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(next_no)} winner...")
            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            record = self.results.add_winner(winner, prize)
            round_winners.append(record)
            drawn += 1
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        print(f"\nRound finished: {drawn}/{prize.quantity} winner(s) drawn.")
        if round_winners:
            print("Round results (winning order):")
            for record in round_winners:
                print(f"  {record.sequence_number}. {record.user.name} ({record.user.department})")

    def _paused_loop(self) -> str:
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("paused> ").lower()
            if command == "continue":
                print("Resuming lottery.")
                return "continue"
            if command == "terminate":
                print("Round terminated early.")
                return "terminate"
            print("Only 'continue' or 'terminate' is accepted while paused.")

    # ----- results ------------------------------------------------------
    def show_results(self) -> None:
        winners = self.results.get_all_winners()
        if not winners:
            print("No winners yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n=== Winner List (by prize level, then winning order) ===")
        for prize_name, prize_winners in grouped.items():
            if not prize_winners:
                continue
            print(f"{prize_name}:")
            for winner in prize_winners:
                print(f"  #{winner.sequence_number} {winner.user.name} ({winner.user.department})")

    def export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        success, message = self.results.export_to_csv(prizes)
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
