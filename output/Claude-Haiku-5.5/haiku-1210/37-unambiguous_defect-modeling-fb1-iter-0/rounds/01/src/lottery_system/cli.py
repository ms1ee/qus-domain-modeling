"""Command-line interaction for the lottery system."""
from __future__ import annotations

import re

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

BANNER = "=" * 60
_SPLIT_PATTERN = re.compile(r"[,\s]+")


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def ask(prompt: str) -> str:
    return input(prompt).strip()


def parse_ints(raw: str) -> list[int] | None:
    """Parse comma/space separated integers. Returns None on invalid input."""
    try:
        return [int(token) for token in _SPLIT_PATTERN.split(raw.strip()) if token]
    except ValueError:
        return None


class LotteryApp:
    """Interactive controller for the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ flow
    def run(self) -> None:
        print(BANNER)
        print("Company Team Building Smart Lottery System")
        print(BANNER)
        if not self.setup_participants():
            print("No participant list loaded. Exiting.")
            return
        if not self.configure_prizes():
            print("Exiting.")
            return
        self.run_lottery()
        self.show_final_results()
        self.offer_export()

    # ----------------------------------------------------- participant setup
    def setup_participants(self) -> bool:
        while True:
            print("\n=== Participant List ===")
            print("1. Load built-in default list")
            print("2. Upload custom txt list")
            print("0. Exit")
            choice = ask("Select: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                if self._verify_list(users, errors):
                    return True
            elif choice == "2":
                path = ask("Enter txt file path (format per line: Name,Department): ")
                users, errors = self.list_manager.load_custom_list(path)
                if self._verify_list(users, errors):
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _verify_list(self, users: list[User], errors: list[str]) -> bool:
        if errors:
            print("\nFormat errors detected:")
            for error in errors:
                print(f"  {error}")
            print(f"Total invalid lines: {len(errors)}")
            choice = ask("Enter 'r' to remove invalid data and continue, or 't' to terminate upload: ").lower()
            if choice != "r":
                print("Upload terminated.")
                return False

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("\nDuplicate names detected (later occurrences):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            choice = ask("Enter 'r' to remove duplicates and continue, or 't' to terminate upload: ").lower()
            if choice != "r":
                print("Upload terminated.")
                return False

        if not valid:
            print("No valid participants found.")
            return False

        self.users = valid
        print(f"\nLoaded {len(valid)} participant(s).")
        self.show_groups()
        return True

    def show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nValid department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # --------------------------------------------------------- prize config
    def configure_prizes(self) -> bool:
        """Return True when the user starts the lottery, False when exiting."""
        while True:
            print("\n=== Prize Configuration ===")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. View prizes and rules")
            print("5. Reorder prizes (draw sequence)")
            print("6. View participant groups")
            print("7. Start lottery")
            print("0. Exit")
            choice = ask("Select: ")
            if choice == "1":
                self._load_presets()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_prize_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self.show_groups()
            elif choice == "7":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting the lottery.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _load_presets(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  {error}")
        else:
            print("Preset prize library loaded.")

    def _add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        try:
            quantity = int(ask("Quantity: "))
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = ask("Associated lottery person (leave blank for none): ") or None
        avoid_groups = self._select_groups("Avoidance groups")
        if avoid_groups is None:
            return
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name.strip()}' added.")

    def _set_prize_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize.name}")
        raw = ask("Select prize number: ")
        selected = parse_ints(raw)
        if not selected or len(selected) != 1 or not 1 <= selected[0] <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[selected[0] - 1]
        avoid_groups = self._select_groups(f"Avoidance groups for '{prize.name}'")
        if avoid_groups is None:
            return
        self.prize_manager.update_avoid_groups(prize.name, avoid_groups)
        print("Avoidance groups updated.")

    def _select_groups(self, title: str) -> list[str] | None:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if not groups:
            print("No groups available. Load a participant list first.")
            return []
        print(f"\n{title} - available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        while True:
            raw = ask("Enter group numbers separated by commas (blank for none): ")
            if not raw:
                return []
            numbers = parse_ints(raw)
            if numbers is None or any(n < 1 or n > len(groups) for n in numbers):
                print("Invalid selection, please try again.")
                continue
            selected: list[str] = []
            for number in numbers:
                if groups[number - 1] not in selected:
                    selected.append(groups[number - 1])
            return selected

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid: {avoid}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        order = parse_ints(raw)
        if order is None or not self.prize_manager.reorder_prizes(order):
            print("Invalid order. Each serial number must appear exactly once.")
            return
        print("Prize sequence updated.")

    # ------------------------------------------------------------ lottery
    def run_lottery(self) -> None:
        self.lottery_manager = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        print("\n=== Lottery Start ===")
        for round_number, prize in enumerate(prizes, start=1):
            self._run_round(round_number, len(prizes), prize)
        print("\n=== Lottery Finished ===")

    def _run_round(self, round_number: int, total_rounds: int, prize: Prize) -> None:
        manager = self.lottery_manager
        assert manager is not None
        print(f"\n--- Round {round_number}/{total_rounds}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'None'}")
        print("Rules:")
        for rule in manager.describe_rules(prize):
            print(f"  - {rule}")

        round_winners: list[Winner] = []
        terminated = False
        for position in range(1, prize.quantity + 1):
            if not manager.has_eligible(prize):
                print("No eligible participants remain for this prize.")
                break
            if self._await_action() == "terminate":
                terminated = True
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        manager.record_round_result(prize, [w.user for w in round_winners])

        if terminated:
            print(f"Round terminated early. {len(round_winners)} winner(s) drawn.")
        else:
            print(f"Round complete. {len(round_winners)} winner(s) drawn.")
        if round_winners:
            print("Round results (winning order):")
            for index, winner in enumerate(round_winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def _await_action(self) -> str:
        """Prompt before each draw. Returns 'draw' or 'terminate'."""
        while True:
            command = ask("[Enter] draw next | 'pause' | 'terminate': ").lower()
            if command in ("", "continue"):
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = ask("paused> ").lower()
                    if resume == "continue":
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command.")

    # ----------------------------------------------------------- results
    def show_final_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        ordered = sorted(prizes, key=lambda p: p.level)
        print("\n=== Final Winner List (by prize level) ===")
        for prize in ordered:
            print(f"\n[{prize.name}]")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
                continue
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} "
                      f"({winner.user.department})")

    def offer_export(self) -> None:
        choice = ask("\nExport winner list to file? (y/n): ").lower()
        if choice != "y":
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else f"Export failed: {message}")


def main() -> int:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram interrupted. Goodbye.")
        return 1
    return 0
