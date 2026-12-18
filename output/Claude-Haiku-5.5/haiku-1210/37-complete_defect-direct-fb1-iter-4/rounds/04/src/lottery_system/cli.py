"""Command-line interface controlling the lottery process."""
from __future__ import annotations

import time

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

SEPARATOR = "=" * 64


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive command-line application."""

    def __init__(self, draw_delay: float = 0.5) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.draw_delay = draw_delay

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _choose(self, prompt: str, options: set[str]) -> str:
        while True:
            choice = self._ask(prompt)
            if choice in options:
                return choice
            print(f"Invalid option. Please choose one of: {', '.join(sorted(options))}")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nValid department groups:")
        if not info:
            print("  (none)")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    def _parse_group_selection(self, text: str, groups: list[str]) -> list[str]:
        selected: list[str] = []
        lookup = {group.lower(): group for group in groups}
        for token in [part.strip() for part in text.split(",")]:
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
            elif token.lower() in lookup:
                group = lookup[token.lower()]
            else:
                print(f"  Unknown group '{token}' ignored.")
                continue
            if group not in selected:
                selected.append(group)
        return selected

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            return []
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = self._ask(
            "Select avoidance groups (numbers or names, comma-separated; blank for none): "
        )
        return self._parse_group_selection(text, groups)

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        print("\nCurrent prize sequence:")
        if not prizes:
            print("  (no prizes configured)")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            avoid = ", ".join(prize.avoid_groups) or "-"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"drawer: {drawer} | avoid groups: {avoid}"
            )

    # ----- main flow -----------------------------------------------------
    def run(self) -> None:
        print(SEPARATOR)
        print("  Company Team Building Smart Lottery System")
        print(SEPARATOR)
        if not self._setup_user_list():
            print("Exiting the lottery system.")
            return
        self._setup_prizes()
        self._run_all_rounds()
        prizes = self.prize_manager.get_prizes()
        self._show_final_results(prizes)
        self._export_results(prizes)
        print("\nThank you for using the Smart Lottery System.")

    def _setup_user_list(self) -> bool:
        print("\n[Step 1] Load participant list")
        print("  1. Built-in default team building list")
        print("  2. Upload custom txt list (each line: Name,Department Group)")
        choice = self._choose("Select an option (1/2): ", {"1", "2"})

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        else:
            path = self._ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)

        if errors:
            print(f"\nFound {len(errors)} invalid entr{'y' if len(errors) == 1 else 'ies'}:")
            for error in errors:
                print(f"  {error}")
            print("  1. Remove invalid data and continue")
            print("  2. Terminate upload")
            if self._choose("Select an option (1/2): ", {"1", "2"}) != "1":
                print("Upload terminated.")
                return False

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\nFound {len(duplicates)} duplicate name entr"
                  f"{'y' if len(duplicates) == 1 else 'ies'}:")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")
            print("  1. Remove duplicate entries and continue")
            print("  2. Terminate upload")
            if self._choose("Select an option (1/2): ", {"1", "2"}) != "1":
                print("Upload terminated.")
                return False

        if not valid:
            print("No valid participants available.")
            return False

        self.users = valid
        print(f"\nLoaded {len(self.users)} participants.")
        self._show_groups()
        return True

    def _setup_prizes(self) -> None:
        while True:
            print("\n[Step 2] Prize configuration")
            print("  1. Load preset prizes")
            print("  2. Add custom prize")
            print("  3. Set avoidance groups for a prize")
            print("  4. Reorder prizes")
            print("  5. View department groups")
            print("  6. View prizes")
            print("  7. Start lottery")
            choice = self._choose("Select an option (1-7): ", {str(i) for i in range(1, 8)})

            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_groups()
            elif choice == "6":
                self._show_prizes()
            elif choice == "7":
                if not self.prize_manager.get_prizes():
                    print("Please configure at least one prize before starting.")
                    continue
                self._show_prizes()
                return

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        if quantity <= 0:
            print("Quantity must be a positive integer.")
            return
        drawer = self._ask("Associated lottery person (leave blank for none): ") or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self._show_prizes()
        text = self._ask("Select prize serial number: ")
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize serial number.")
            return
        groups = self._select_groups()
        if self.prize_manager.set_avoid_groups(int(text) - 1, groups):
            print("Avoidance groups updated.")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            print("No prizes configured yet.")
            return
        self._show_prizes()
        text = self._ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        tokens = text.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    def _run_all_rounds(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery = LotteryManager(self.users)
        print(f"\n[Step 3] Lottery starts ({len(prizes)} round(s))")
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n{SEPARATOR}")
            print(f"Round {round_no}/{len(prizes)}: {prize.name}")
            print(SEPARATOR)
            self._run_round(prize)

    def _run_round(self, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.describe_rules(prize)}")

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            pool = self.lottery.eligible_pool(prize)
            if not pool:
                print("No eligible participants remain for this prize. Round ends early.")
                break
            print(
                f"Currently drawing the {ordinal(position)} winner... "
                f"(eligible candidates: {len(pool)})"
            )
            time.sleep(self.draw_delay)
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends early.")
                break
            round_winners.append(winner)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}"
            )

            if position == prize.quantity:
                break
            if self._wait_for_command() == "terminate":
                print("Round terminated by operator. Remaining quantity is skipped.")
                break

        print(f"\nRound results for '{prize.name}' "
              f"({len(round_winners)}/{prize.quantity} drawn):")
        if not round_winners:
            print("  (no winners)")
        for index, winner in enumerate(round_winners, start=1):
            print(f"  {index}. {winner.name} ({winner.department})")

    def _wait_for_command(self) -> str:
        """Between draws, accept 'pause', 'terminate' or Enter to continue."""
        while True:
            command = self._ask(
                "Press Enter to continue, or type 'pause' / 'terminate': "
            ).lower()
            if command == "":
                return "next"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("> ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "next"
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _show_final_results(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        print(f"\n{SEPARATOR}")
        print("Final winner list")
        print(SEPARATOR)
        print(f"{'Name':<20} {'Department':<28} Prize")
        print("-" * 64)
        total = 0
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                total += 1
                print(f"{winner.user.name:<20} {winner.user.department:<28} {prize.name}")
        if total == 0:
            print("(no winners)")
        print(f"\nTotal winners: {total}")

    def _export_results(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        choice = self._ask("\nExport winner list to txt (CSV format)? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = self.lottery.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    """Entry point of the command-line application."""
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nLottery interrupted. Exiting.")


if __name__ == "__main__":
    main()
