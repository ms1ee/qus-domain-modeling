"""Command-line interface for the team building smart lottery system."""

from lottery_system.models import User, normalize_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. Exit
"""

PRIZE_MENU = """
--- Prize Configuration ---
1. Load default prize library
2. Add custom prize
3. View prizes
4. Reorder lottery sequence
5. Back
"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._out = output_func
        self._list_manager = ListManager()
        self._prize_manager = PrizeManager()
        self._users: list[User] = []

    # ----- helpers -----
    def _say(self, text: str = "") -> None:
        self._out(text)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    # ----- main loop -----
    def run(self) -> None:
        self._say("Welcome to the Team Building Smart Lottery System.")
        try:
            while True:
                self._say(MENU)
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self._load_participants()
                elif choice == "2":
                    self._show_groups()
                elif choice == "3":
                    self._prize_menu()
                elif choice == "4":
                    self._start_lottery()
                elif choice == "5":
                    self._say("Goodbye!")
                    return
                else:
                    self._say("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            self._say("\nExiting the lottery system.")

    # ----- list management -----
    def _load_participants(self) -> None:
        self._say("1. Built-in default team building list")
        self._say("2. Upload custom txt list (each line: Name,Department Group)")
        self._say("3. Cancel")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self._list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip().strip("\"'")
            if not path:
                self._say("Upload cancelled.")
                return
            users, errors = self._list_manager.load_custom_list(path)
        else:
            return
        self._verify_and_accept(users, errors)

    def _verify_and_accept(self, users, errors) -> bool:
        valid, duplicates = self._list_manager.validate_users(users)
        if not errors and not duplicates:
            self._users = valid
            self._say(f"Loaded {len(valid)} participants.")
            return True

        self._say(
            f"Verification found {len(errors)} format error(s) and "
            f"{len(duplicates)} duplicate name(s):"
        )
        for error in errors:
            self._say(f"  {error}")
        for dup in duplicates:
            self._say(f"  Duplicate Name: {dup.name} ({dup.department}) - entry ignored")
        self._say(
            "Invalid and duplicate entries are excluded automatically.\n"
            "Commands: 'continue' - accept the valid entries; "
            "'remove <Name>' - drop a participant; 'terminate' - cancel the upload."
        )

        current = list(valid)
        while True:
            cmd = self._ask("Enter command: ")
            head, _, rest = cmd.partition(" ")
            head = head.lower()
            if head == "continue":
                if not current:
                    self._say("No valid participants remain; use 'terminate' to cancel.")
                    continue
                self._users = current
                self._say(f"Loaded {len(current)} participants.")
                return True
            if head == "terminate":
                self._say("Upload terminated. Participant list unchanged.")
                return False
            if head == "remove":
                target = normalize_text(rest)
                if not target:
                    self._say("Usage: remove <Name>")
                    continue
                before = len(current)
                current = [u for u in current if normalize_text(u.name) != target]
                self._say(f"Removed {before - len(current)} entry(ies).")
                continue
            self._say("Unknown command.")

    def _show_groups(self) -> None:
        if not self._users:
            self._say("No participant list loaded.")
            return
        info = self._list_manager.get_group_info(self._users)
        self._say(f"Valid department groups ({len(info)}):")
        for dept, count in info.items():
            self._say(f"  {dept}: {count} person(s)")

    # ----- prize configuration -----
    def _prize_menu(self) -> None:
        while True:
            self._say(PRIZE_MENU)
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self._prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(f"Error: {error}")
                else:
                    self._say("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                return
            else:
                self._say("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._say("Error: Quantity must be a positive integer.")
            return
        if self._users:
            groups = ", ".join(self._list_manager.get_group_info(self._users))
            self._say(f"Available department groups: {groups}")
        avoid_text = self._ask("Avoidance groups (comma-separated, blank for none): ")
        avoid_groups = [g.strip() for g in avoid_text.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self._prize_manager.add_prize(name, quantity, avoid_groups, drawer or None)
            self._say("Prize added.")
        except ValueError as exc:
            self._say(f"Error: {exc}")

    def _show_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._say("Current lottery sequence:")
        for idx, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            self._say(
                f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Associated person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes to reorder.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers, e.g. '2 1 3': ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            self._say("Error: please enter integers only.")
            return
        if self._prize_manager.reorder_prizes(order):
            self._say("Lottery sequence updated.")
        else:
            self._say(f"Error: order must include each serial number 1-{len(prizes)} exactly once.")

    # ----- lottery process -----
    def _start_lottery(self) -> None:
        if not self._users:
            self._say("Please load the participant list first.")
            return
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            self._say("Please configure prizes first.")
            return

        lottery = LotteryManager(self._users)
        results = ResultManager()
        self._say(
            "\nLottery starts! During a round: press Enter to draw the next winner, "
            "'pause' to interrupt, 'terminate' to end the round."
        )
        for idx, prize in enumerate(prizes, start=1):
            self._run_round(idx, len(prizes), prize, lottery, results)

        self._show_summary(prizes, results)
        answer = self._ask("Export winner list (txt, CSV format)? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = results.export_to_csv(prizes)
            self._say(message)

    def _run_round(self, idx, total, prize, lottery, results) -> None:
        self._say(f"\n--- Round {idx}/{total}: {prize.name} | Quantity: {prize.quantity} ---")
        self._say(f"Rule: {lottery.describe_rules(prize)}")

        round_winners: list[User] = []
        paused = False
        terminated = False
        while len(round_winners) < prize.quantity and not terminated:
            if paused:
                cmd = self._ask(
                    "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
                ).lower()
                if cmd == "continue":
                    paused = False
                    self._say("Lottery resumed.")
                elif cmd == "terminate":
                    terminated = True
                    self._say("Round terminated; moving to the next round.")
                else:
                    self._say("Unknown command.")
                continue

            position = len(round_winners) + 1
            cmd = self._ask(
                f"Currently drawing the {_ordinal(position)} winner. "
                "Press Enter to draw, 'pause' or 'terminate': "
            ).lower()
            if cmd == "pause":
                paused = True
                self._say("Lottery paused.")
                continue
            if cmd == "terminate":
                terminated = True
                self._say("Round terminated; moving to the next round.")
                continue
            if cmd not in ("", "draw"):
                self._say("Unknown command.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                self._say("No eligible candidates remain for this prize.")
                break
            results.add_winner(winner, prize)
            round_winners.append(winner)
            self._say(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        lottery.end_round(prize, round_winners)
        self._say(f"Round finished: {len(round_winners)}/{prize.quantity} winner(s) drawn.")
        if round_winners:
            self._say("Round results in winning order:")
            for n, winner in enumerate(round_winners, start=1):
                self._say(f"  {n}. {winner.name} ({winner.department})")

    def _show_summary(self, prizes, results) -> None:
        grouped = results.get_winners_by_prize(prizes)
        self._say("\n=========== Final Winner List ===========")
        for prize_name, winners in grouped.items():
            self._say(f"\n[{prize_name}]")
            if not winners:
                self._say("  (no winners)")
            for winner in winners:
                self._say(
                    f"  {winner.sequence}. {winner.user.name} "
                    f"({winner.user.department}) - {winner.prize_name}"
                )


def main() -> None:
    LotteryCLI().run()


if __name__ == "__main__":
    main()
