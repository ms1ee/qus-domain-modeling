"""Command-line interface for the lottery system."""

from lottery_system.models import (
    FALLBACK_TARGET_DRAWER,
    LI_BIN,
    Prize,
    User,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


MENU = """
================ Smart Lottery System ================
 1. Load built-in default team building list
 2. Upload custom txt list
 3. View department groups
 4. Load preset prize library
 5. Add custom prize
 6. Set avoidance groups for a prize
 7. Reorder prizes
 8. View prizes
 9. Start lottery
10. Export winner list
 0. Exit
======================================================
"""


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rules(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    parts = [f"Drawer: {prize.associated_drawer or 'none'}", "previous winners excluded"]
    if prize.associated_drawer == LI_BIN:
        parts.append("avoidance groups NOT applied (special rule)")
    else:
        if prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoidance groups")
        if prize.associated_drawer == FALLBACK_TARGET_DRAWER:
            parts.append(
                "Cheng Ru group protection: pool limited to Cheng Ru group if the last two "
                "Chen Qixian/Jin Duo draws had no Cheng Ru winners"
            )
    return "; ".join(parts)


def _parse_int_list(text: str) -> list[int] | None:
    try:
        return [int(item.strip()) for item in text.split(",") if item.strip()]
    except ValueError:
        return None


class LotteryCLI:
    """Interactive console application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager: ResultManager | None = None

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._view_groups,
            "4": self._load_default_prizes,
            "5": self._add_custom_prize,
            "6": self._set_avoid_groups,
            "7": self._reorder_prizes,
            "8": self._view_prizes,
            "9": self._start_lottery,
            "10": self._export_results,
        }
        print("Welcome to the Company Team Building Smart Lottery System.")
        try:
            while True:
                print(MENU)
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting system.")

    # ------------------------------------------------------------------ #
    # List management
    # ------------------------------------------------------------------ #
    def _load_default_list(self):
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            print(error)
        self.users = users
        print(f"Loaded {len(users)} participants from the built-in list.")

    def _upload_custom_list(self):
        path = input("Enter the path of the txt file: ").strip()
        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print(f"\nFound {len(errors)} problem(s) in the uploaded list:")
            for error in errors:
                print("  " + error)
            choice = input(
                "Enter 'r' to remove invalid data and continue, or 't' to terminate the upload: "
            ).strip().lower()
            if choice != "r":
                print("Upload terminated. The current list was not changed.")
                return
        if not users:
            print("No valid participants found. The current list was not changed.")
            return
        self.users = users
        print(f"Uploaded {len(users)} valid participants.")

    def _view_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    def _select_groups(self) -> list[str]:
        info = self.list_manager.get_group_info(self.users)
        groups = list(info.keys())
        if not groups:
            print("No department groups available (load a participant list first).")
            return []
        print("Available department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group} ({count})")
        while True:
            text = input("Select avoidance groups by number, separated by commas (blank for none): ")
            if not text.strip():
                return []
            numbers = _parse_int_list(text)
            if numbers and all(1 <= number <= len(groups) for number in numbers):
                return [groups[number - 1] for number in dict.fromkeys(numbers)]
            print("Invalid selection, please try again.")

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def _load_default_prizes(self):
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Preset prize library loaded.")

    def _add_custom_prize(self):
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        while True:
            text = input("Prize quantity: ").strip()
            try:
                quantity = int(text)
                if quantity > 0:
                    break
            except ValueError:
                pass
            print("Quantity must be a positive integer.")
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        avoid_groups = self._select_groups()
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _set_avoid_groups(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prize_list(prizes)
        text = input("Enter the prize number to configure: ").strip()
        numbers = _parse_int_list(text)
        if not numbers or len(numbers) != 1 or not 1 <= numbers[0] <= len(prizes):
            print("Invalid prize number.")
            return
        index = numbers[0] - 1
        groups = self._select_groups()
        if self.prize_manager.update_avoid_groups(index, groups):
            print(f"Avoidance groups updated for {prizes[index].name}.")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prize_list(prizes)
        text = input("Enter the new order as serial numbers, e.g. 2,1,3: ")
        order = _parse_int_list(text)
        if order is not None and self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order. Each serial number must appear exactly once.")

    def _view_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prize_list(prizes)

    def _print_prize_list(self, prizes):
        print("Current prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize.name} | quantity: {prize.quantity}")
            print(f"     {describe_rules(prize)}")

    # ------------------------------------------------------------------ #
    # Lottery process
    # ------------------------------------------------------------------ #
    def _start_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        print("\nLottery started. Commands: Enter=draw next, 'pause', 'terminate' (end this round).")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, round_no)
        print("\n===== Final Winner List =====")
        self._print_summary(prizes)
        print("Use option 10 to export the winner list.")

    def _run_round(self, lottery: LotteryManager, prize: Prize, round_no: int):
        print(f"\n--- Round {round_no}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")
        round_winners: list[Winner] = []
        for position in range(1, prize.quantity + 1):
            if not lottery.get_candidates(prize):
                print("No eligible candidates remain; this round ends early.")
                break
            if self._wait_for_command() == "terminate":
                print(f"Round {round_no} terminated manually.")
                break
            print(f"Currently drawing the {_ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain; this round ends early.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
        if round_winners:
            print(f"Round {round_no} results (winning order):")
            for index, winner in enumerate(round_winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")
        else:
            print(f"Round {round_no} produced no winners.")

    def _wait_for_command(self) -> str:
        """Returns 'draw' or 'terminate'. Handles 'pause' and 'continue' internally."""
        while True:
            command = input(
                "Press Enter to draw the next winner, or type 'pause' / 'terminate': "
            ).strip().lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = input("> ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        break
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command. Type 'continue' or 'terminate'.")
                continue
            if command == "continue":
                print("Lottery is not paused.")
                continue
            print("Unknown command.")

    def _print_summary(self, prizes):
        grouped = self.result_manager.get_winners_by_prize(prizes)
        total = 0
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            print(f"{prize.name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                total += 1
                print(f"  - {winner.user.name} ({winner.user.department})")
        print(f"Total winners: {total}")

    def _export_results(self):
        if self.result_manager is None or not self.result_manager.get_winners():
            print("No lottery results to export. Run the lottery first.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main():
    LotteryCLI().run()
