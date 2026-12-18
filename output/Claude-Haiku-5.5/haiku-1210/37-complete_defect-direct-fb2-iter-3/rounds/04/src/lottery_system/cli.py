"""Command-line interface for the team building lottery system."""

from .models import LI_BIN, MA_JIAQI
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _ask(prompt: str) -> str:
    return input(prompt).strip()


class LotteryCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self):
        self._list_manager = ListManager()
        self._prize_manager = PrizeManager()
        self._users = []
        self._list_loaded = False
        self._lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ menu
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            print("\nMain Menu")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. Exit")
            choice = _ask("Select an option: ")
            if choice == "1":
                self._load_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._configure_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                print("Goodbye!")
                return
            else:
                print("Invalid option.")

    # ------------------------------------------------------------ list module
    def _load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        choice = _ask("Select a loading mode: ")
        if choice == "1":
            users, errors = self._list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter the txt file path: ")
            users, errors = self._list_manager.load_custom_list(path)
        else:
            print("Invalid option.")
            return

        valid, duplicates = self._list_manager.validate_users(users)
        if errors or duplicates:
            print("\nList verification found problems:")
            for error in errors:
                print(f"  {error}")
            for dup in duplicates:
                print(f"  Duplicate name: {dup.name} ({dup.department}) - later entry ignored")
            print("Options: r = remove invalid data and continue, t = terminate upload")
            while True:
                action = _ask("Choose (r/t): ").lower()
                if action == "t":
                    print("Upload terminated.")
                    return
                if action == "r":
                    break
                print("Please enter 'r' or 't'.")

        if not valid:
            print("No valid participants found. Upload cancelled.")
            return

        self._users = valid
        self._list_loaded = True
        self._lottery = None
        print(f"Loaded {len(valid)} valid participants.")

    def _show_groups(self) -> None:
        if not self._list_loaded:
            print("Please load the participant list first.")
            return
        info = self._list_manager.get_group_info(self._users)
        print(f"Valid department groups: {len(info)}")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # --------------------------------------------------------- prize module
    def _configure_prizes(self) -> None:
        while True:
            print("\nPrize Configuration")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder prizes")
            print("5. Back to main menu")
            choice = _ask("Select an option: ")
            if choice == "1":
                errors = self._prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        if not self._list_loaded:
            print("Please load the participant list first.")
            return
        name = _ask("Prize name: ")
        try:
            quantity = int(_ask("Quantity: "))
        except ValueError:
            print("Quantity must be an integer.")
            return

        groups = list(self._list_manager.get_group_info(self._users).keys())
        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        avoid_text = _ask("Avoid group numbers (comma separated, blank for none): ")
        avoid: list[str] = []
        try:
            for part in avoid_text.split(","):
                part = part.strip()
                if not part:
                    continue
                index = int(part)
                if not 1 <= index <= len(groups):
                    raise ValueError
                avoid.append(groups[index - 1])
        except ValueError:
            print("Invalid group selection.")
            return

        drawer = _ask("Associated lottery person (blank for none): ") or None
        try:
            self._prize_manager.add_prize(name, quantity, avoid, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _show_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self._show_prizes()
        text = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in text.split()]
        except ValueError:
            print("Invalid input. Please enter integers only.")
            return
        if self._prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order. Each serial number must appear exactly once.")

    # ------------------------------------------------------- lottery control
    def _start_lottery(self) -> None:
        if not self._list_loaded:
            print("Please load the participant list first.")
            return
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self._lottery = LotteryManager(self._users)
        print("\nLottery starts!")
        print("During a draw: press Enter to draw next, or type 'pause' / 'terminate'.")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize)

        self._show_summary(prizes)
        choice = _ask("Export winner list to txt (CSV format)? (y/n): ").lower()
        if choice == "y":
            _, message = self._lottery.results.export_to_csv(prizes)
            print(message)

    def _run_round(self, index: int, prize) -> None:
        lottery = self._lottery
        print("\n" + "-" * 60)
        print(f"Round {index}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        if prize.associated_drawer:
            print(f"Lottery person: {prize.associated_drawer}")
        print(f"Rules: {self._describe_rules(prize)}")
        print("-" * 60)

        drawn = 0
        while drawn < prize.quantity:
            command = _ask(
                f"[Enter] draw the {_ordinal(drawn + 1)} winner, or type pause/terminate: "
            ).lower()
            if command == "terminate":
                print("Round terminated manually.")
                break
            if command == "pause":
                if not self._wait_until_resumed():
                    break
                continue
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command:
                print("Unknown command. Use Enter, pause, or terminate.")
                continue

            print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends early.")
                break
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        winners = lottery.finish_round(prize)
        print(f"\nRound {index} results:")
        if not winners:
            print("  No winners in this round.")
        for position, user in enumerate(winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    def _wait_until_resumed(self) -> bool:
        """Block while paused. Returns False if the round was terminated."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = _ask("> ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Round terminated manually.")
                return False
            print("Lottery is paused. Commands: continue, terminate")

    def _describe_rules(self, prize) -> str:
        parts = ["previous winners are excluded"]
        if prize.associated_drawer == LI_BIN:
            parts.append("special rule for Li Bin: avoidance groups are not applied")
        elif prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer == MA_JIAQI:
            if self._lottery is not None and self._lottery.is_fallback_active():
                parts.append(
                    "Cheng Ru Group protection ACTIVE: only Cheng Ru Group members are eligible"
                )
            else:
                parts.append("Cheng Ru Group protection inactive")
        return "; ".join(parts)

    def _show_summary(self, prizes) -> None:
        print("\n" + "=" * 60)
        print("Final Winner List")
        print("=" * 60)
        grouped = self._lottery.results.get_winners_by_prize(prizes)
        for prize in prizes:
            print(prize.name)
            winners = grouped[prize.name]
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} | {winner.user.department} | {prize.name}")


def main() -> int:
    """Start the interactive lottery program."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
    return 0
