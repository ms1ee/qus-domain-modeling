"""Command-line interaction for the lottery system."""

from lottery_system.config import LOTTERY_PERSONS
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    # ----- input helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_int(self, prompt: str, minimum: int = 1) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value < minimum:
                print(f"Value must be at least {minimum}.")
                continue
            return value

    def _ask_choice(self, prompt: str, count: int) -> int | None:
        """Returns 0-based index, or None when '0' / blank is entered."""
        while True:
            raw = self._ask(prompt)
            if raw in ("", "0"):
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw) - 1
            print("Invalid selection.")

    @staticmethod
    def _parse_index_list(raw: str, upper: int) -> list[int] | None:
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            return None
        if any(n < 1 or n > upper for n in numbers):
            return None
        return numbers

    # ----- participants --------------------------------------------------
    def _setup_participants(self) -> bool:
        while True:
            print("\n--- Participant List Loading ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (each line: Name,Department Group)")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter the txt file path: ").strip('"').strip("'")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            for err in errors:
                print(err)
            if not users:
                print("No valid participants were loaded.")
                continue

            valid_users, duplicates = self.list_manager.validate_users(users)
            for dup in duplicates:
                print(f"Duplicate Name: '{dup.name}' ({dup.department}) ignored; name already loaded.")

            if errors or duplicates:
                print(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate name(s).")
                print("[R] Remove invalid data and continue")
                print("[T] Terminate upload")
                action = self._ask("Select action (R/T): ").lower()
                if action != "r":
                    print("Upload terminated.")
                    continue

            self.users = valid_users
            print(f"Loaded {len(self.users)} valid participant(s).")
            self._show_groups()
            return True

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        if not info:
            print("  (none)")
        for i, (dept, count) in enumerate(info.items(), start=1):
            print(f"  {i}. {dept}: {count} member(s)")

    # ----- prizes --------------------------------------------------------
    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for i, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {i}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Show prizes")
            print("2. Load default prize library")
            print("3. Add custom prize")
            print("4. Reorder prizes (lottery sequence)")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                for err in errors:
                    print(err)
                if not errors:
                    print("Default prize library loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_int("Quantity: ", 1)

        print("Associated lottery person:")
        for i, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {i}. {person}")
        print("  0. None")
        drawer_index = self._ask_choice("Select lottery person number: ", len(LOTTERY_PERSONS))
        drawer = LOTTERY_PERSONS[drawer_index] if drawer_index is not None else None

        groups = list(self.list_manager.get_group_info(self.users).keys())
        avoid: list[str] = []
        if groups:
            print("Department groups to avoid:")
            for i, group in enumerate(groups, start=1):
                print(f"  {i}. {group}")
            raw = self._ask("Enter group numbers separated by commas (blank for none): ")
            if raw:
                numbers = self._parse_index_list(raw, len(groups))
                if numbers is None:
                    print("Invalid group selection. Prize not added.")
                    return
                avoid = [groups[n - 1] for n in dict.fromkeys(numbers)]

        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask(f"Enter new order as serial numbers (1-{len(prizes)}), e.g. 2,1,3: ")
        numbers = self._parse_index_list(raw, len(prizes))
        if numbers is None or sorted(numbers) != list(range(1, len(prizes) + 1)):
            print("Invalid order. Each serial number must appear exactly once.")
            return
        if self.prize_manager.reorder_prizes(numbers):
            print("Prize order updated.")
        else:
            print("Failed to reorder prizes.")

    # ----- lottery -------------------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        print("\n=== Lottery Started ===")
        total = len(prizes)
        for idx, prize in enumerate(prizes, start=1):
            print(f"\n--- Round {idx}/{total}: {prize.name} ---")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {lottery.describe_rule(prize)}")
            round_winners = self._run_round(lottery, prize)
            print(f"Round {idx} results:")
            if not round_winners:
                print("  (no winners)")
            for w in round_winners:
                print(f"  {w.sequence_number}. {w.user.name} ({w.user.department})")
        self._show_summary(prizes)

    def _run_round(self, lottery: LotteryManager, prize) -> list:
        round_winners = []
        while len(round_winners) < prize.quantity:
            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            cmd = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()

            if cmd == "terminate":
                print("Current round terminated. Skipping to the next round.")
                break
            if cmd == "pause":
                if not self._wait_for_resume():
                    print("Current round terminated. Skipping to the next round.")
                    break
            elif cmd == "continue":
                print("Lottery is not paused.")
                continue
            elif cmd:
                print("Unknown command.")
                continue

            user = lottery.draw(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return round_winners

    def _wait_for_resume(self) -> bool:
        """Returns True to resume the lottery, False to terminate the round."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            cmd = self._ask("> ").lower()
            if cmd == "continue":
                print("Lottery resumed.")
                return True
            if cmd == "terminate":
                return False
            print("Unknown command. Type 'continue' or 'terminate'.")

    def _show_summary(self, prizes) -> None:
        print("\n=== Final Winner List ===")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners were drawn.")
            return
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}")
            for w in winners:
                print(
                    f"  {w.sequence_number}. {w.user.name} ({w.user.department}) "
                    f"- {w.winning_time:%H:%M:%S}"
                )
        answer = self._ask("\nExport results to awards_result_YYYYMMDD.txt? (y/n): ").lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        if not self._setup_participants():
            print("Goodbye.")
            return
        while True:
            print("\n=== Main Menu ===")
            print("1. View department groups")
            print("2. Prize configuration")
            print("3. Start lottery")
            print("4. Reload participant list")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                if self.users:
                    self._show_groups()
                else:
                    print("No participants loaded.")
            elif choice == "2":
                self._configure_prizes()
            elif choice == "3":
                self._start_lottery()
            elif choice == "4":
                self._setup_participants()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option.")


def main() -> int:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting system.")
    return 0
