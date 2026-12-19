"""Command-line interface for the team building smart lottery."""

from __future__ import annotations

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rules
from lottery_system.services.prize_manager import PrizeManager

MENU = """
==================== Team Building Smart Lottery ====================
 1. Load default team building list
 2. Upload custom list (txt, format: Name,Department Group)
 3. View department groups and headcounts
 4. Load default prize library
 5. Add custom prize
 6. View prizes
 7. Set avoidance groups for a prize
 8. Reorder prizes
 9. Start lottery
10. View winner summary
11. Export winner list (CSV txt)
 0. Exit
"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive console application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                value = 0
            if value > 0:
                return value
            print("Please enter a positive integer.")

    @staticmethod
    def _parse_groups(raw: str) -> list[str]:
        return [g.strip() for g in raw.split(",") if g.strip()]

    def _print_menu(self) -> None:
        print(MENU)

    # ---------------------------------------------------------- list management
    def _finalize_users(self, users, errors) -> bool:
        """Verify loaded users, ask the operator how to handle problems."""
        if errors:
            print(f"{len(errors)} invalid line(s) found:")
            for err in errors:
                print("  " + err)
            answer = self._ask(
                "Type 'remove' to drop invalid lines and continue, or 'terminate' to cancel: "
            ).casefold()
            if answer != "remove":
                print("List upload terminated.")
                return False

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            answer = self._ask(
                "Type 'remove' to drop duplicates (keep first occurrence), or 'terminate' to cancel: "
            ).casefold()
            if answer != "remove":
                print("List upload terminated.")
                return False

        if not valid:
            print("No valid participants found. List not loaded.")
            return False

        self.users = valid
        print(f"Loaded {len(valid)} participant(s).")
        return True

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        if self._finalize_users(users, errors):
            print("Default team building list loaded.")

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter path of the txt file: ")
        users, errors = self.list_manager.load_custom_list(path)
        self._finalize_users(users, errors)

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for dept, count in info.items():
            print(f"  {dept}: {count} person(s)")

    # ----------------------------------------------------------- prize management
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for err in errors:
                print("  " + err)
        else:
            print("Default prize library loaded.")

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Prize quantity: ")
        drawer = self._ask("Associated lottery person (leave blank for none): ") or None
        groups = self._parse_groups(
            self._ask("Avoidance groups, comma-separated (leave blank for none): ")
        )
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, start=1):
            print(f"{idx}. {prize.name} | Quantity: {prize.quantity}")
            print(f"   Rules: {describe_rules(prize)}")

    def _set_avoid_groups(self) -> None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        raw = self._ask("Enter prize serial number: ")
        try:
            index = int(raw) - 1
        except ValueError:
            print("Invalid serial number.")
            return
        groups = self._parse_groups(
            self._ask("Avoidance groups, comma-separated (blank to clear): ")
        )
        if self.prize_manager.set_avoid_groups(index, groups):
            print("Avoidance groups updated.")
        else:
            print("Invalid serial number.")

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        raw = self._ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Order must contain only serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: every prize must appear exactly once.")

    # ------------------------------------------------------------ lottery process
    def _await_action(self) -> str:
        """Wait for operator command before drawing. Returns 'draw' or 'terminate'."""
        while True:
            cmd = self._ask(
                "Press Enter to draw next winner (or 'pause' / 'terminate'): "
            ).casefold()
            if cmd in ("", "continue"):
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    paused_cmd = self._ask("(paused) > ").casefold()
                    if paused_cmd == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if paused_cmd == "terminate":
                        return "terminate"
                    print("Type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _run_round(self, index: int, total: int, prize) -> None:
        print()
        print(f"----- Round {index}/{total}: {prize.name} -----")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")

        winners = []
        for n in range(1, prize.quantity + 1):
            action = self._await_action()
            if action == "terminate":
                print("Current round terminated, skipping to next round.")
                break
            winner = self.lottery.draw_next(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            winners.append(winner)
            print(f"Currently drawing the {_ordinal(n)} winner...")
            print(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}"
            )

        self.lottery.record_round(prize, winners)

        print(f"Round results for {prize.name}:")
        if not winners:
            print("  (no winners)")
        for pos, winner in enumerate(winners, start=1):
            print(f"  {pos}. {winner.name} ({winner.department})")

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        print("Lottery started. Type 'pause' during prompts to interrupt.")
        total = len(prizes)
        for idx, prize in enumerate(prizes, start=1):
            self._run_round(idx, total, prize)
        print()
        print("All rounds completed.")
        self._show_winner_summary()

    # ------------------------------------------------------------------ results
    def _show_winner_summary(self) -> None:
        if self.lottery is None:
            print("No lottery has been held yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.lottery.results.get_winners_by_prize(prizes)
        print("========== Winner Summary ==========")
        for prize_name, winners in grouped.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} ({winner.user.department})")

    def _export_results(self) -> None:
        if self.lottery is None:
            print("No winners to export. Run the lottery first.")
            return
        ok, message = self.lottery.results.export_to_csv(self.prize_manager.get_prizes())
        print(message if ok else f"Error: {message}")

    # ---------------------------------------------------------------- main loop
    def run(self) -> None:
        handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_prize,
            "6": self._show_prizes,
            "7": self._set_avoid_groups,
            "8": self._reorder_prizes,
            "9": self._start_lottery,
            "10": self._show_winner_summary,
            "11": self._export_results,
        }
        while True:
            self._print_menu()
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option.")
                continue
            handler()


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
