"""Command-line interaction for the lottery system."""

import re

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, sort_prizes_by_level


def _ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_yes_no(prompt: str) -> bool:
    while True:
        answer = _ask(f"{prompt} [y/n]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


class LotterySystemCLI:
    """Interactive menu-driven controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.result_manager = ResultManager()

    # ------------------------------------------------------------------ main loop
    def start(self) -> None:
        print("=" * 56)
        print("  Company Team Building Smart Lottery System")
        print("=" * 56)
        while True:
            print("\n=== Main Menu ===")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. View / export winner list")
            print("0. Exit")
            choice = _ask("Select an option: ")
            if choice == "1":
                self._menu_load_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._menu_prizes()
            elif choice == "4":
                self._menu_start_lottery()
            elif choice == "5":
                self._menu_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list management
    def _menu_load_list(self) -> None:
        print("\n--- Load Participant List ---")
        print("1. Use built-in default list")
        print("2. Upload custom txt list (format per line: Name,Department)")
        print("0. Back")
        choice = _ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        users = self._resolve_format_errors(users, errors)
        if users is None:
            print("Upload terminated. Participant list unchanged.")
            return

        users = self._resolve_duplicates(users)
        if users is None:
            print("Upload terminated. Participant list unchanged.")
            return

        if not users:
            print("No valid participants loaded.")
            return

        self.users = users
        print(f"Loaded {len(users)} participant(s).")
        self._show_groups()

    def _resolve_format_errors(self, users: list[User], errors: list[str]) -> list[User] | None:
        if not errors:
            return users
        print(f"Found {len(errors)} invalid entry(ies):")
        for error in errors:
            print(f"  - {error}")
        if _ask_yes_no("Remove invalid data and continue with the valid entries?"):
            return users
        return None

    def _resolve_duplicates(self, users: list[User]) -> list[User] | None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not duplicates:
            return valid
        print(f"Found {len(duplicates)} duplicate name(s):")
        for user in duplicates:
            print(f"  - {user.name} ({user.department})")
        if _ask_yes_no("Remove duplicate entries (keep first occurrence) and continue?"):
            return valid
        return None

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for dept, count in info.items():
            print(f"  - {dept}: {count} people")

    # --------------------------------------------------------------- prize config
    def _menu_prizes(self) -> None:
        print("\n--- Prize Configuration ---")
        print("1. Load preset prizes")
        print("2. Add custom prize")
        print("3. View prize list")
        print("4. Reorder prizes")
        print("0. Back")
        choice = _ask("Select an option: ")
        if choice == "1":
            errors = self.prize_manager.load_default_prizes()
            if errors:
                for error in errors:
                    print(f"  - {error}")
            else:
                print("Preset prizes loaded.")
        elif choice == "2":
            self._add_custom_prize()
        elif choice == "3":
            self._show_prizes()
        elif choice == "4":
            self._reorder_prizes()

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for i, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(
                f"{i}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_raw = _ask("Quantity: ")
        try:
            quantity = int(quantity_raw)
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        avoid_groups = self._ask_avoid_groups()
        drawer = _ask("Associated lottery person (leave blank for none): ")
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer or None)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _ask_avoid_groups(self) -> list[str]:
        if not self.users:
            print("No participant list loaded; no avoidance groups can be selected.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for i, group in enumerate(groups, start=1):
            print(f"  {i}. {group}")
        while True:
            raw = _ask("Avoidance group numbers separated by commas (blank for none): ")
            if not raw:
                return []
            tokens = [t for t in re.split(r"[,\s]+", raw) if t]
            if all(t.isdigit() and 1 <= int(t) <= len(groups) for t in tokens):
                selected = [groups[int(t) - 1] for t in tokens]
                return list(dict.fromkeys(selected))
            print("Invalid group number(s), please try again.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = _ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(t) for t in raw.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ------------------------------------------------------------------ lottery
    def _menu_start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery is not None and self.lottery.winners:
            if not _ask_yes_no("A lottery has already been run. Start a new one and clear previous results?"):
                return
        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()

        print("\n=== Lottery Started ===")
        print("Commands: Enter = draw next winner | pause | continue | terminate (skip round)")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)

        print("\n=== Lottery Finished ===")
        self._print_results()
        if _ask_yes_no("Export the winner list to a txt file now?"):
            self._export_results()

    def _run_round(self, index: int, total: int, prize) -> None:
        print(f"\n--- Round {index}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'not specified'}")
        print("Rules:")
        for rule in self.lottery.describe_rules(prize):
            print(f"  * {rule}")

        round_winners: list[User] = []
        paused = False
        while len(round_winners) < prize.quantity:
            if paused:
                cmd = _ask("[PAUSED] Type 'continue' to resume or 'terminate' to skip the round: ").lower()
                if cmd == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif cmd == "terminate":
                    print("Current round terminated.")
                    break
                else:
                    print("Lottery is paused.")
                continue

            cmd = _ask("Press Enter to draw | 'pause' | 'terminate': ").lower()
            if cmd == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if cmd == "terminate":
                print("Current round terminated.")
                break
            if cmd == "continue":
                print("Lottery is not paused.")
                continue
            if cmd != "":
                print("Unknown command.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {_ordinal(position)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            round_winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        self.lottery.finish_round(prize, round_winners)
        print(f"Round finished: {len(round_winners)}/{prize.quantity} winner(s) drawn.")
        if round_winners:
            print("Round results:")
            for i, w in enumerate(round_winners, start=1):
                print(f"  {i}. {w.name} ({w.department})")

    def _print_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner List ===")
        for prize in sort_prizes_by_level(prizes):
            winners = grouped.get(prize.name, [])
            print(f"{prize.name} ({len(winners)}/{prize.quantity})")
            if not winners:
                print("  (no winners)")
            for i, w in enumerate(winners, start=1):
                print(f"  {i}. {w.user.name} ({w.user.department})")

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)

    def _menu_results(self) -> None:
        self._print_results()
        if _ask_yes_no("Export the winner list to a txt file?"):
            self._export_results()


def run() -> None:
    """Start the interactive program."""
    cli = LotterySystemCLI()
    try:
        cli.start()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
