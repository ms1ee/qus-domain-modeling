"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def _ordinal(number: int) -> str:
    """Return the English ordinal form of a number, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager: ResultManager | None = None
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def _actions(self) -> dict:
        return {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_custom_prize,
            "6": self._set_avoid_groups,
            "7": self._reorder_prizes,
            "8": self._show_prizes,
            "9": self._start_lottery,
            "10": self._show_results,
            "11": self._export_results,
        }

    def _print_menu(self) -> None:
        print("\n" + "=" * 60)
        print("MAIN MENU")
        print("  1. Load built-in default participant list")
        print("  2. Upload custom participant list (txt)")
        print("  3. View department groups")
        print("  4. Load preset prizes")
        print("  5. Add custom prize")
        print("  6. Set avoidance groups for a prize")
        print("  7. Reorder prizes (lottery sequence)")
        print("  8. View prizes")
        print("  9. Start lottery")
        print(" 10. View winner list")
        print(" 11. Export winner list to txt (CSV format)")
        print("  0. Exit")
        print("=" * 60)

    def _known_groups(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _parse_group_selection(self, text: str) -> list[str]:
        """Accept group names or group serial numbers, comma-separated."""
        known = self._known_groups()
        selected: list[str] = []
        for token in text.split(","):
            value = token.strip()
            if not value:
                continue
            if value.isdigit() and 1 <= int(value) <= len(known):
                selected.append(known[int(value) - 1])
            else:
                selected.append(value)
        return list(dict.fromkeys(selected))

    # ------------------------------------------------------- participant lists
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_loaded_list(users, errors)

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file (format: Name,Department Group per line): ")
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print(f"Found {len(errors)} invalid line(s):")
            for error in errors:
                print(f"  {error}")
            choice = self._ask(
                "Type 'remove' to discard invalid lines and continue, "
                "or 'terminate' to abort the upload: "
            ).lower()
            if choice != "remove":
                print("Upload terminated. Participant list unchanged.")
                return
            print(f"Removed {len(errors)} invalid line(s).")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            choice = self._ask(
                "Type 'remove' to discard duplicates (keep first occurrence), "
                "or 'terminate' to abort the upload: "
            ).lower()
            if choice != "remove":
                print("Upload terminated. Participant list unchanged.")
                return

        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid
        self.result_manager = None
        self.lottery_manager = None
        print(f"Loaded {len(valid)} participant(s).")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"Valid department groups ({len(info)}):")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ------------------------------------------------------------------ prizes
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Preset prizes loaded.")
        self._show_prizes()

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Prize quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._ask("Associated lottery person (leave blank for none): ")
        groups_text = self._ask(
            "Avoidance groups (comma-separated names or group numbers, blank for none): "
        )
        groups = self._parse_group_selection(groups_text)
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Could not add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _show_prizes(self) -> list:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return prizes
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
            print(
                f"  {index}. {prize.name} | quantity {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )
        return prizes

    def _parse_index(self, text: str, count: int) -> int | None:
        if not text.isdigit() or not (1 <= int(text) <= count):
            print("Invalid serial number.")
            return None
        return int(text) - 1

    def _set_avoid_groups(self) -> None:
        prizes = self._show_prizes()
        if not prizes:
            return
        index = self._parse_index(self._ask("Select prize serial number: "), len(prizes))
        if index is None:
            return
        prize = prizes[index]
        if self._known_groups():
            print("Available groups:")
            for number, group in enumerate(self._known_groups(), start=1):
                print(f"  {number}. {group}")
        groups_text = self._ask("Avoidance groups (comma-separated, blank to clear): ")
        groups = self._parse_group_selection(groups_text)
        if self.prize_manager.update_avoid_groups(prize.name, groups):
            print(f"Avoidance groups for '{prize.name}' updated.")
        else:
            print("Prize not found.")

    def _reorder_prizes(self) -> None:
        prizes = self._show_prizes()
        if not prizes:
            return
        text = self._ask(
            f"Enter the new order as serial numbers 1-{len(prizes)} (e.g. 2 1 3): "
        )
        tokens = text.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first (options 1 or 2).")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first (options 4 or 5).")
            return
        if self.result_manager is not None and self.result_manager.get_all_winners():
            answer = self._ask(
                "A previous lottery has results. Start a new lottery and discard them? (yes/no): "
            ).lower()
            if answer != "yes":
                print("Lottery cancelled.")
                return

        self.result_manager = ResultManager()
        self.lottery_manager = LotteryManager(self.users, self.result_manager)
        print(f"\nLottery started: {len(prizes)} round(s).")
        print("Commands: Enter = draw next winner | 'pause' = pause | "
              "'continue' = resume | 'terminate' = end current round")

        for round_number, prize in enumerate(prizes, start=1):
            self._run_round(round_number, len(prizes), prize)

        print("\nAll rounds completed.")
        self._show_results()

    def _await_command(self) -> bool:
        """Wait for the operator before drawing. Returns False if the round is terminated."""
        while True:
            command = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if command in ("", "continue"):
                return True
            if command == "terminate":
                print("Current round terminated and skipped.")
                return False
            if command == "pause":
                print("Lottery paused.")
                return self._wait_resume()
            print(f"Unknown command '{command}'.")

    def _wait_resume(self) -> bool:
        """Block while paused. Returns True to resume, False to terminate the round."""
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Current round terminated and skipped.")
                return False
            print("Unknown command.")

    def _run_round(self, round_number: int, total_rounds: int, prize) -> None:
        lottery = self.lottery_manager
        print("\n" + "-" * 60)
        print(f"Round {round_number}/{total_rounds}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {lottery.describe_rules(prize)}")

        round_winners: list[Winner] = []
        status = "completed"
        for position in range(1, prize.quantity + 1):
            if not self._await_command():
                status = "terminated"
                break
            print(f"Currently drawing the {_ordinal(position)} winner...")
            winner = lottery.draw_step(prize)
            if winner is None:
                print("No eligible participants remain for this prize.")
                status = "ended early (no eligible participants)"
                break
            round_winners.append(winner)
            print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}!"
            )

        lottery.record_round_result(prize, round_winners)
        print(
            f"Round {round_number} {status}: "
            f"{len(round_winners)}/{prize.quantity} winner(s) drawn."
        )
        if round_winners:
            print("Round results (winning order):")
            for winner in round_winners:
                print(
                    f"  {winner.draw_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize.name}"
                )

    def _show_results(self) -> None:
        if self.result_manager is None or not self.result_manager.get_all_winners():
            print("No winners yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner List ===")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}:")
            for winner in winners:
                print(
                    f"  {winner.user.name} | {winner.user.department} | {prize_name}"
                )

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        result_manager = self.result_manager if self.result_manager is not None else ResultManager()
        _, message = result_manager.export_to_csv(prizes)
        print(message)

    # ------------------------------------------------------------------- main
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        actions = self._actions()
        while True:
            self._print_menu()
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option. Please try again.")
                continue
            action()


def main() -> int:
    """Run the interactive lottery program."""
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    return 0
