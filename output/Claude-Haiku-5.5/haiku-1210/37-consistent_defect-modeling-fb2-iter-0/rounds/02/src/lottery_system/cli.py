"""Command-line interface controlling the lottery process and displaying results."""
from __future__ import annotations

from lottery_system.models import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI, Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

BANNER = "=" * 60 + "\n   Company Team Building Smart Lottery System\n" + "=" * 60

MENU = """
---------------- Main Menu ----------------
 1. Load built-in default participant list
 2. Upload custom participant list (txt)
 3. View department groups and member counts
 4. Load default prize library
 5. Add custom prize
 6. Configure avoidance groups / lottery person of a prize
 7. View prize list
 8. Adjust prize (lottery) order
 9. Start lottery
10. View winner summary
11. Export winner list (txt/CSV)
 0. Exit
-------------------------------------------"""


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def ordinal(n: int) -> str:
    """Return the English ordinal form of n (1st, 2nd, 3rd, 11th, ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rule(prize: Prize) -> str:
    """Build the rule description shown at the start of each round."""
    parts: list[str] = []
    drawer = prize.associated_drawer
    if drawer:
        parts.append(f"Lottery person: {drawer}")
    if drawer == LI_BIN:
        parts.append("Only previous winners are excluded (avoidance groups not applied)")
    else:
        if prize.avoid_groups:
            parts.append(
                "Avoidance groups (drawn after other members): " + ", ".join(prize.avoid_groups)
            )
        parts.append("Previous winners are excluded")
    if drawer == MA_JIAQI:
        parts.append(
            "Fallback: if the last two draws by Chen Qixian / Jin Duo had no "
            f"{CHENG_RU_GROUP} member, the pool is limited to {CHENG_RU_GROUP}"
        )
    if drawer in (CHEN_QIXIAN, JIN_DUO):
        parts.append(f"Results feed the {CHENG_RU_GROUP} protection check for {MA_JIAQI}")
    return "; ".join(parts) if parts else "Previous winners are excluded"


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager: LotteryManager | None = None
        self.users: list = []

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print(BANNER)
        handlers = {
            "1": self._load_default_list,
            "2": self._load_custom_list,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_prize,
            "6": self._edit_prize_rules,
            "7": self._show_prizes,
            "8": self._reorder_prizes,
            "9": self._start_lottery,
            "10": self._show_summary,
            "11": self._export_results,
        }
        while True:
            print(MENU)
            choice = _ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------ list management
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self.users = users
        for error in errors:
            print(error)
        print(f"Built-in list loaded: {len(users)} participants.")

    def _load_custom_list(self) -> None:
        path = _ask("Path to txt list (each line: Name,Department Group): ")
        if not path:
            print("Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if any(err.startswith("File Error") for err in errors):
            for err in errors:
                print(err)
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Custom list loaded: {len(valid)} participants.")
            return

        print("Validation problems found:")
        for err in errors:
            print(f"  - {err}")
        for dup in duplicates:
            print(f"  - Duplicate Name: '{dup.name}' ({dup.department}) on the list")
        print("  [1] Remove invalid data and continue")
        print("  [2] Terminate upload")
        if _ask("Choose an option: ") == "1":
            self.users = valid
            print(f"Invalid data removed. Loaded {len(valid)} participants.")
        else:
            print("Upload terminated; participant list unchanged.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s), {len(info)} group(s).")

    # ------------------------------------------------------------ prize management
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Default prize library loaded.")

    def _ask_groups(self, prompt: str) -> list[str]:
        raw = _ask(prompt)
        groups = [g.strip() for g in raw.split(",") if g.strip()]
        known = set(self.list_manager.get_group_info(self.users)) if self.users else set()
        for group in groups:
            if known and group not in known:
                print(f"Warning: group '{group}' does not exist in the participant list.")
        return groups

    def _add_prize(self) -> None:
        name = _ask("Prize name: ")
        try:
            quantity = int(_ask("Quantity: "))
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        groups = self._ask_groups("Avoidance groups (comma-separated, blank for none): ")
        drawer = _ask("Associated lottery person (blank for none): ") or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _choose_prize(self) -> Prize | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self._print_prizes(prizes)
        try:
            index = int(_ask("Select prize number: "))
        except ValueError:
            print("Invalid number.")
            return None
        if not 1 <= index <= len(prizes):
            print("Number out of range.")
            return None
        return prizes[index - 1]

    def _edit_prize_rules(self) -> None:
        prize = self._choose_prize()
        if prize is None:
            return
        raw_groups = _ask(
            "New avoidance groups (comma-separated, '-' to clear, blank to keep): "
        )
        if raw_groups == "-":
            prize.avoid_groups = []
        elif raw_groups:
            prize.avoid_groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
            known = set(self.list_manager.get_group_info(self.users)) if self.users else set()
            for group in prize.avoid_groups:
                if known and group not in known:
                    print(f"Warning: group '{group}' does not exist in the participant list.")
        raw_drawer = _ask("New associated lottery person ('-' to clear, blank to keep): ")
        if raw_drawer == "-":
            prize.associated_drawer = None
        elif raw_drawer:
            prize.associated_drawer = raw_drawer
        print(f"Rules updated for '{prize.name}'.")

    def _print_prizes(self, prizes) -> None:
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        self._print_prizes(prizes)

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        raw = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Order must contain only serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        if self.result_manager.get_all_winners():
            answer = _ask("Previous results exist. Start a new session and clear them? (y/n): ")
            if answer.lower() != "y":
                return

        self.result_manager = ResultManager()
        self.lottery_manager = LotteryManager(self.users)
        total = len(prizes)
        print("\nLottery started. Commands: Enter = draw, 'pause', 'continue', 'terminate'.")
        for index, prize in enumerate(prizes, start=1):
            print("\n" + "-" * 60)
            print(f"Round {index}/{total}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {describe_rule(prize)}")
            print("-" * 60)
            round_winners = self._run_round(prize)
            print(f"\nRound {index} results:")
            if not round_winners:
                print("  (no winners)")
            for winner in round_winners:
                print(
                    f"  #{winner.winning_order}: {winner.user.name} "
                    f"({winner.user.department}) - {winner.prize_name}"
                )
        print("\nAll rounds completed.")
        self._show_summary()

    def _run_round(self, prize: Prize) -> list:
        drawn: list = []
        paused = False
        while len(drawn) < prize.quantity:
            if paused:
                command = _ask("Paused. Type 'continue' to resume or 'terminate' to end this round: ").lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                    continue
                if command == "terminate":
                    print("Round terminated by operator.")
                    break
                print("Invalid command while paused.")
                continue

            position = len(drawn) + 1
            command = _ask(
                f"Currently drawing the {ordinal(position)} winner "
                "(Enter to draw, 'pause', 'terminate'): "
            ).lower()
            if command == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command:
                print("Invalid command.")
                continue

            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            drawn.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return drawn

    # ------------------------------------------------------------ results
    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners = self.result_manager.get_sorted_winners(prizes)
        if not winners:
            print("No winners yet.")
            return
        print("\n========== Winner Summary ==========")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            entries = grouped.get(prize.name, [])
            if not entries:
                continue
            print(f"{prize.name}:")
            for winner in entries:
                print(f"  {winner.user.name} | {winner.user.department} | {winner.prize_name}")
        print("====================================")

    def _export_results(self) -> None:
        ok, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> int:
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
    return 0
