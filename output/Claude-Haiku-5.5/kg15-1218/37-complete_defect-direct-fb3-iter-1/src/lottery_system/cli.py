"""Command-line interface: list setup, prize configuration, lottery process and results."""

from lottery_system.constants import (
    DRAWER_LI_BIN,
    DRAWER_MA_JIAQI,
    KNOWN_DRAWERS,
)
from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "-" * 60


def ask(message: str) -> str:
    """Read a stripped line from the user."""
    return input(message).strip()


def ordinal(n: int) -> str:
    """Return the English ordinal for n (1st, 2nd, 3rd, 4th, 11th...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def parse_group_selection(text: str, groups: list[str]) -> tuple[list[str], str | None]:
    """Parse comma-separated group numbers or names. Returns (selected, error)."""
    selected: list[str] = []
    for token in [t.strip() for t in text.split(",") if t.strip()]:
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(groups):
                return [], f"Invalid group number: {token}"
            item = groups[index - 1]
        else:
            matches = [g for g in groups if g.lower() == token.lower()]
            if not matches:
                return [], f"Unknown group: {token}"
            item = matches[0]
        if item not in selected:
            selected.append(item)
    return selected, None


def describe_rules(prize: Prize, lottery: LotteryManager | None = None) -> str:
    """Build a human-readable rule description for a prize round."""
    parts: list[str] = []
    if prize.associated_drawer:
        parts.append(f"lottery person: {prize.associated_drawer}")
    parts.append("previous winners excluded")

    if prize.associated_drawer == DRAWER_LI_BIN:
        parts.append("special rule for Li Bin: avoidance groups not applied")
    elif prize.avoid_groups:
        parts.append("avoid groups: " + ", ".join(prize.avoid_groups))

    if prize.associated_drawer == DRAWER_MA_JIAQI:
        if lottery is not None and lottery.is_fallback_active(prize):
            parts.append("Cheng Ru group protection ACTIVE: only Cheng Ru group members eligible")
        else:
            parts.append(
                "Cheng Ru group protection applies if the last Chen Qixian and Jin Duo "
                "rounds had no Cheng Ru group winners"
            )
    return "; ".join(parts)


class LotterySystemApp:
    """Interactive application controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self.lottery_completed = False

    # ----- main menu -----

    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            print("\nMain Menu")
            print(" 1. Load participant list")
            print(" 2. View department groups")
            print(" 3. Prize configuration")
            print(" 4. Start lottery")
            print(" 0. Exit")
            choice = ask("Select an option: ")
            if choice == "1":
                self.load_list_menu()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option.")

    # ----- list management -----

    def load_list_menu(self) -> None:
        print("\nLoad participant list")
        print(" 1. Built-in default team building list")
        print(" 2. Upload custom txt list (each line: Name,Department Group)")
        print(" 0. Back")
        choice = ask("Select: ")
        if choice == "1":
            users, _ = self.list_manager.load_default_list()
            self._set_users(users)
        elif choice == "2":
            self.load_custom_list_flow()
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    def load_custom_list_flow(self) -> None:
        path = ask("Enter the path of the txt file (or 'cancel'): ")
        if not path or path.lower() == "cancel":
            print("Upload cancelled.")
            return

        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print(f"\n{len(errors)} problem(s) found:")
            for error in errors:
                print(f"  - {error}")

        if not users:
            print("No readable participant data found. Upload aborted.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\nDuplicate names found ({len(duplicates)}); later entries are duplicates:")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print("Options: 'remove' = discard invalid/duplicate entries and continue; "
                  "'terminate' = abort upload")
            choice = ask("Your choice (remove/terminate): ").lower()
            while choice not in ("remove", "terminate"):
                choice = ask("Please enter 'remove' or 'terminate': ").lower()
            if choice == "terminate":
                print("Upload terminated. Current list unchanged.")
                return

        self._set_users(valid)

    def _set_users(self, users: list) -> None:
        self.users = list(users)
        print(f"Participant list loaded: {len(self.users)} valid participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ----- prize configuration -----

    def prize_menu(self) -> None:
        while True:
            print("\nPrize Configuration")
            print(" 1. Load preset prizes")
            print(" 2. Add custom prize")
            print(" 3. Set avoidance groups for a prize")
            print(" 4. View prizes")
            print(" 5. Reorder lottery rounds")
            print(" 0. Back")
            choice = ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.configure_avoid_groups()
            elif choice == "4":
                self.view_prizes()
            elif choice == "5":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        for index, drawer in enumerate(KNOWN_DRAWERS, start=1):
            print(f"  {index}. {drawer}")
        print("  Enter a number, a custom name, or leave blank for none.")
        text = ask("Choice: ")
        if not text:
            return None
        if text.isdigit() and 1 <= int(text) <= len(KNOWN_DRAWERS):
            return KNOWN_DRAWERS[int(text) - 1]
        return text

    def _available_groups(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _choose_avoid_groups(self) -> list[str] | None:
        groups = self._available_groups()
        if not groups:
            print("No department groups available (load a participant list first); "
                  "no avoidance groups set.")
            return []
        print("Department groups to avoid (comma-separated numbers or names, blank = none):")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = ask("Avoidance groups: ")
        selected, error = parse_group_selection(text, groups)
        if error:
            print(error)
            return None
        return selected

    def add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity_text = ask("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) < 1:
            print("Quantity must be a positive integer.")
            return
        drawer = self._choose_drawer()
        groups = self._choose_avoid_groups()
        if groups is None:
            print("Prize not added.")
            return
        if drawer == DRAWER_LI_BIN and groups:
            print("Note: Li Bin's special rule means avoidance groups will not be applied.")
        try:
            self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(exc)

    def configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        text = ask("Enter the serial number of the prize: ")
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid serial number.")
            return
        prize = prizes[int(text) - 1]
        groups = self._choose_avoid_groups()
        if groups is None:
            return
        self.prize_manager.set_avoid_groups(prize.name, groups)
        print(f"Avoidance groups for '{prize.name}' updated.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {avoid}")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        text = ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        tokens = text.split()
        if not tokens or not all(token.isdigit() for token in tokens):
            print("Invalid order: please enter serial numbers.")
            return
        order = [int(token) for token in tokens]
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self.view_prizes()
        else:
            print(f"Invalid order: must contain each number from 1 to {len(prizes)} exactly once.")

    # ----- lottery process -----

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if self.lottery_completed:
            print("A lottery has already been completed in this session. "
                  "Restart the program to run again.")
            return
        confirm = ask("Start the lottery now? (y/n): ").lower()
        if confirm != "y":
            return

        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()

        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total, prize)

        self.lottery_completed = True
        self.show_final_results(prizes)

    def _run_round(self, round_no: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print("\n" + SEPARATOR)
        print(f"Round {round_no}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize, self.lottery)}")
        print(SEPARATOR)

        drawn = []
        while len(drawn) < prize.quantity:
            remaining = prize.quantity - len(drawn)
            command = ask(
                f"Press Enter to draw ({remaining} left), or type 'pause' / 'terminate': "
            ).lower()
            if command == "terminate":
                print("Round terminated by operator; skipping remaining winners of this prize.")
                break
            if command == "pause":
                if not self._pause_until_resume():
                    print("Round terminated by operator; skipping remaining winners of this prize.")
                    break
            elif command:
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            position = len(drawn) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize; round ends.")
                break
            drawn.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        self.lottery.record_round_result(prize, drawn)

        print(f"\nRound results for {prize.name}:")
        if not drawn:
            print("  (no winners)")
        for position, user in enumerate(drawn, start=1):
            print(f"  {ordinal(position)}: {user.name} ({user.department})")

    def _pause_until_resume(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused.")
        while True:
            command = ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command.")

    # ----- results -----

    def show_final_results(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n" + "=" * 60)
        print("Final Winner List")
        print("=" * 60)
        for prize in prizes:
            print(f"\n{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  Name: {winner.user.name} | Department: {winner.user.department} | "
                      f"Prize: {winner.prize_name}")

        choice = ask("\nExport the winner list to a txt (CSV) file? (y/n): ").lower()
        if choice == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> int:
    app = LotterySystemApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
        return 1
    return 0
