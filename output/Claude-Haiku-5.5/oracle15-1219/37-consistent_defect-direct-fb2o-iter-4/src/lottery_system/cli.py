"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from .models import (
    CHENG_RU_GROUP,
    DRAWERS,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    prize_level_rank,
    sort_prizes_by_level,
)
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager

MENU = """
==============================================
   Team Building Smart Lottery System
==============================================
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View / export results
0. Exit
"""

PRIZE_MENU = """
--- Prize Configuration ---
1. Load preset prize library
2. Add custom prize
3. Set avoidance groups for a prize
4. Set associated lottery person for a prize
5. Reorder prizes
6. List prizes
0. Back to main menu
"""


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _split_items(text: str) -> list[str]:
    return [item.strip() for item in text.replace("，", ",").split(",") if item.strip()]


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------- main loop
    def run(self) -> None:
        print(MENU)
        while True:
            choice = _ask("Select an option: ")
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
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")
            print(MENU)

    # ---------------------------------------------------------- participants
    def load_participants(self) -> None:
        print("1. Use built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group)")
        choice = _ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid option.")
            return

        if errors:
            print(f"{len(errors)} problem(s) found in the list:")
            for error in errors:
                print(f"  {error}")
            decision = _ask("Enter 'r' to remove invalid data and continue, 't' to terminate upload: ")
            if decision.lower() != "r":
                print("Upload terminated. Participant list unchanged.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            decision = _ask("Enter 'r' to remove duplicates and continue, 't' to terminate upload: ")
            if decision.lower() != "r":
                print("Upload terminated. Participant list unchanged.")
                return

        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid
        self.lottery = None
        print(f"Loaded {len(valid)} participants.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Valid department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # --------------------------------------------------------------- prizes
    def configure_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = _ask("Select an option: ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(error)
                print("Preset prizes loaded.")
                self._print_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._set_drawer()
            elif choice == "5":
                self._reorder()
            elif choice == "6":
                self._print_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _select_prize(self) -> Prize | None:
        self._print_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return None
        text = _ask("Enter prize number: ")
        if not text.isdigit() or not (1 <= int(text) <= len(prizes)):
            print("Invalid prize number.")
            return None
        return prizes[int(text) - 1]

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        quantity_text = _ask("Quantity: ")
        if not quantity_text.isdigit():
            print("Quantity must be a positive integer.")
            return
        groups = _split_items(_ask("Avoidance groups (comma-separated, blank for none): "))
        print(f"Lottery persons: {', '.join(DRAWERS)}")
        drawer = _ask("Associated lottery person (blank for none): ") or None
        try:
            prize = self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
            print(f"Added prize: {prize.name}")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _set_avoid_groups(self) -> None:
        prize = self._select_prize()
        if prize is None:
            return
        if self.users:
            known = ", ".join(self.list_manager.get_group_info(self.users).keys())
            print(f"Available groups: {known}")
        prize.avoid_groups = _split_items(
            _ask("Avoidance groups (comma-separated, blank to clear): ")
        )
        print(f"Updated avoidance groups for {prize.name}.")

    def _set_drawer(self) -> None:
        prize = self._select_prize()
        if prize is None:
            return
        print(f"Lottery persons: {', '.join(DRAWERS)}")
        text = _ask("Associated lottery person (blank to clear): ")
        if not text:
            prize.associated_drawer = None
            print(f"Cleared lottery person for {prize.name}.")
            return
        for valid in DRAWERS:
            if valid.casefold() == text.casefold():
                prize.associated_drawer = valid
                print(f"Set lottery person for {prize.name} to {valid}.")
                return
        print("Unknown lottery person.")

    def _reorder(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        self._print_prizes()
        text = _ask(
            f"Enter the new order as serial numbers separated by spaces (1-{len(prizes)}): "
        )
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._print_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # -------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        print(f"Starting lottery with {len(prizes)} round(s).")
        for number, prize in enumerate(prizes, start=1):
            self._run_round(prize, number, len(prizes))
        print("\nAll lottery rounds have been completed.")
        self.show_results()

    def _rule_description(self, prize: Prize) -> str:
        parts: list[str] = []
        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            parts.append("Only previous winners are excluded (avoidance groups not applied)")
        else:
            parts.append("Previous winners are excluded")
            if prize.avoid_groups:
                parts.append(
                    "avoidance groups " + ", ".join(prize.avoid_groups)
                    + " are drawn after other members"
                )
        if drawer:
            parts.append(f"lottery person: {drawer}")
        if drawer == MA_JIAQI:
            parts.append(
                f"{CHENG_RU_GROUP} protection: if the last two Chen Qixian/Jin Duo draws "
                f"had no {CHENG_RU_GROUP} winner, only its members are eligible"
            )
        return "; ".join(parts)

    def _run_round(self, prize: Prize, number: int, total: int) -> None:
        print(f"\n=== Round {number}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self._rule_description(prize)}")
        print("Commands: Enter = draw next, 'pause' = pause, 'terminate' = end this round")

        round_winners: list = []
        drawn = 0
        while drawn < prize.quantity:
            command = _ask("> ").lower()
            if command == "pause":
                if not self._handle_pause():
                    print("Round terminated by operator.")
                    break
                continue
            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command not in ("", "draw", "continue"):
                print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")
                continue

            winner = self.lottery.draw_winner(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            drawn += 1
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Currently drawing the {_ordinal(drawn)} winner...")
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        print(f"--- Round results: {prize.name} ---")
        if not round_winners:
            print("  (no winners in this round)")
        for index, winner in enumerate(round_winners, start=1):
            print(f"  {index}. {winner.name} ({winner.department})")

    def _handle_pause(self) -> bool:
        """Pause the lottery. Returns True to resume, False to terminate the round."""
        print("Lottery paused.")
        while True:
            command = _ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command.")

    # -------------------------------------------------------------- results
    def show_results(self) -> None:
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        total = sum(len(items) for items in grouped.values())
        print("\n========== Winner List ==========")
        if total == 0:
            print("No winners yet.")
        for prize in prizes:
            print(f"\n{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.sequence}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.won_at:%Y-%m-%d %H:%M:%S}"
                )

        if _ask("\nExport winner list to txt (CSV format)? (y/n): ").lower() == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    """Entry point for the lottery command-line program."""
    cli = LotteryCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")


if __name__ == "__main__":
    main()
