"""Command-line interface for the lottery system."""

from __future__ import annotations

from lottery_system.models import CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rule(prize: Prize) -> str:
    drawer = prize.associated_drawer
    if drawer == LI_BIN:
        return "Rule: only previous winners are excluded (avoidance groups do not apply)."
    parts = ["Rule: previous winners are excluded."]
    if prize.avoid_groups:
        parts.append(
            "Members of avoidance group(s) "
            f"{', '.join(prize.avoid_groups)} remain eligible but are drawn after other members."
        )
    if drawer == MA_JIAQI:
        parts.append(
            f"Fallback: if neither of the last two Chen Qixian/Jin Duo rounds included "
            f"{CHENG_RU_GROUP} members, the pool is limited to {CHENG_RU_GROUP} members."
        )
    return " ".join(parts)


class LotteryCLI:
    MAIN_MENU = (
        "\n=== Team Building Smart Lottery ===\n"
        "1. Load participant list\n"
        "2. View departments and member counts\n"
        "3. Configure prizes\n"
        "4. Start lottery\n"
        "0. Exit"
    )
    PRIZE_MENU = (
        "\n--- Prize Configuration ---\n"
        "1. Load default prizes\n"
        "2. Add custom prize\n"
        "3. Set avoidance groups / drawer of a prize\n"
        "4. Reorder prizes (lottery sequence)\n"
        "5. View prizes\n"
        "0. Back"
    )

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results = ResultManager()
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("Welcome to the Company Team Building Smart Lottery System.")
        while True:
            print(self.MAIN_MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_departments()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----------------------------------------------------------- participants
    def load_participants(self) -> None:
        print("1. Use built-in default list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        choice = ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Cancelled.")
            return

        valid, duplicates = self.list_manager.validate_users(users)

        if errors or duplicates:
            print("\nList validation found issues:")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate name: '{dup.name}' ({dup.department})")
            print(
                "Type 'remove' to drop invalid/duplicate entries and continue, "
                "or 'terminate' to abort the upload."
            )
            while True:
                decision = ask("Your choice (remove/terminate): ").lower()
                if decision == "remove":
                    break
                if decision == "terminate":
                    print("Upload terminated. Participant list unchanged.")
                    return
                print("Please type 'remove' or 'terminate'.")

        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(self.users)} valid participants.")
        self.show_departments()

    def show_departments(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nValid department groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} member(s)")

    # ----------------------------------------------------------------- prizes
    def prize_menu(self) -> None:
        while True:
            print(self.PRIZE_MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                print("Default prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.edit_prize_rules()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "5":
                self.show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "N/A"
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoidance groups: {avoid}"
            )

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            value = ask(prompt)
            try:
                number = int(value)
                if number >= 1:
                    return number
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def _show_groups(self) -> list[str]:
        if not self.users:
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available department groups: " + ", ".join(groups))
        return groups

    def add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        quantity = self._ask_positive_int("Quantity: ")
        drawer = ask("Associated lottery person (leave empty for none): ")
        groups_known = self._show_groups()
        raw_groups = ask("Avoidance groups (comma-separated, leave empty for none): ")
        groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
        for group in groups:
            if groups_known and group not in groups_known:
                print(f"  Warning: group '{group}' is not in the participant list.")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def edit_prize_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        try:
            index = int(ask("Enter the prize serial number to edit: "))
            prize = prizes[index - 1]
        except (ValueError, IndexError):
            print("Invalid serial number.")
            return
        groups_known = self._show_groups()
        raw_groups = ask(
            f"Avoidance groups (comma-separated, current: "
            f"{', '.join(prize.avoid_groups) or 'None'}): "
        )
        groups: list[str] = []
        for group in raw_groups.split(","):
            cleaned = group.strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)
                if groups_known and cleaned not in groups_known:
                    print(f"  Warning: group '{cleaned}' is not in the participant list.")
        prize.avoid_groups = groups
        drawer = ask(
            f"Associated lottery person (current: {prize.associated_drawer or 'None'}, "
            f"Enter to keep, '-' to clear): "
        )
        if drawer == "-":
            prize.associated_drawer = None
        elif drawer:
            prize.associated_drawer = drawer
        print("Prize rules updated.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self.show_prizes()
        raw = ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in raw.split()]
        except ValueError:
            print("Invalid input.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self.show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.results = ResultManager()
        self.lottery = LotteryManager(self.users)

        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self.run_round(prize, round_no, total)

        self.show_summary(prizes)
        choice = ask("Export the winner list to a txt (CSV) file? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = self.results.export_to_csv(prizes)
            print(message)
        print("Lottery finished.")

    def run_round(self, prize: Prize, round_no: int, total: int) -> None:
        assert self.lottery is not None
        drawer = prize.associated_drawer or "N/A"
        print(f"\n===== Round {round_no}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity} | Lottery person: {drawer}")
        print(describe_rule(prize))
        print("Commands: Enter = draw next | 'pause' = pause | 'terminate' = end this round")

        round_winners: list[Winner] = []
        while len(round_winners) < prize.quantity:
            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            command = ask("> ").lower()

            if command == "pause":
                terminated = self._wait_while_paused()
                if terminated:
                    print("Round terminated by user.")
                    break
                continue
            if command == "terminate":
                print("Round terminated by user.")
                break
            if command != "":
                print("Unknown command. Press Enter to draw, or type pause / terminate.")
                continue

            user = self.lottery.draw(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = self.results.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery.record_round_result(prize, [w.user for w in round_winners])

        print(f"\nRound results for {prize.name} (winning order):")
        if not round_winners:
            print("  (no winners)")
        for winner in round_winners:
            print(
                f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})"
            )

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns False) or 'terminate' (returns True)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = ask("(paused) > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return False
            if command == "terminate":
                return True
            print("Type 'continue' or 'terminate'.")

    def show_summary(self, prizes: list[Prize]) -> None:
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n========== Complete Winner List ==========")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {winner.prize_name}"
                )


def main() -> int:
    cli = LotteryCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
    return 0
