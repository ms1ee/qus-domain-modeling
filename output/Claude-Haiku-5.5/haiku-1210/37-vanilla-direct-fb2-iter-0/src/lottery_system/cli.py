"""Command-line interface for the team building lottery system."""
from __future__ import annotations

from lottery_system.constants import (
    CHENG_RU_GROUP,
    CONTINUE_CMD,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
    MA_JIAQI,
    PAUSE_CMD,
    TERMINATE_CMD,
)
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ask(prompt: str) -> str:
    """Read a stripped line of input."""
    return input(prompt).strip()


def ordinal(n: int) -> str:
    """Format an integer as an English ordinal (1st, 2nd, ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rules(prize: Prize) -> list[str]:
    """Build a human-readable description of the rules applied to a prize round."""
    rules: list[str] = []
    drawer = prize.associated_drawer
    rules.append(f"Associated lottery person: {drawer}" if drawer
                 else "Associated lottery person: none")
    rules.append("Previous winners are excluded (anti-duplication).")
    if drawer == LI_BIN:
        rules.append("Special rule: only previous winners are filtered; "
                     "avoidance groups are NOT applied.")
    elif prize.avoid_groups:
        rules.append("Avoided groups: " + ", ".join(prize.avoid_groups))
    if drawer == MA_JIAQI:
        triggers = " and ".join(FALLBACK_TRIGGER_DRAWERS)
        rules.append(
            f"Fallback rule: if the last two results of {triggers} both contain no "
            f"{CHENG_RU_GROUP} member, the pool is limited to {CHENG_RU_GROUP} members "
            "(overriding avoidance groups)."
        )
    return rules


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ----- main loop -----
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print("\n=== Main Menu ===")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. Export winner list")
            print("0. Exit")
            choice = ask("Select an option: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- participants -----
    def load_participants(self) -> None:
        print("\n1. Load built-in default list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Back")
        choice = ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print(f"\nVerification found {len(errors)} issue(s):")
            for error in errors:
                print(f"  - {error}")
            decision = ask("Enter 'k' to keep valid entries (remove invalid data), "
                           "'t' to terminate upload: ").lower()
            if decision != "k":
                print("Upload terminated. The previous list is kept.")
                return

        if not users:
            print("No valid participants found. The list was not changed.")
            return

        self.users = users
        print(f"Loaded {len(users)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} person(s)")
        print(f"Total: {len(self.users)} participant(s) in {len(info)} group(s).")

    # ----- prizes -----
    def configure_prizes(self) -> None:
        while True:
            print("\n=== Prize Configuration ===")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder prizes")
            print("0. Back")
            choice = ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.show_prizes()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    def _select_groups(self) -> list[str] | None:
        """Ask for avoidance groups by number. Returns None when input is invalid."""
        if not self.users:
            print("No participant list loaded; no avoidance groups available.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = ask("Select avoidance groups by number, comma-separated (blank for none): ")
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.replace(" ", "").split(","):
            if not token.isdigit() or not 1 <= int(token) <= len(groups):
                print(f"Invalid group number: '{token}'")
                return None
            group = groups[int(token) - 1]
            if group not in selected:
                selected.append(group)
        return selected

    def add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        quantity_raw = ask("Quantity: ")
        if not quantity_raw.isdigit() or int(quantity_raw) <= 0:
            print("Quantity must be a positive integer.")
            return
        avoid = self._select_groups()
        if avoid is None:
            return
        drawer = ask("Associated lottery person (blank for none): ")
        try:
            prize = self.prize_manager.add_prize(name, int(quantity_raw), avoid, drawer or None)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def reorder_prizes(self) -> None:
        self.show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        raw = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self.show_prizes()
        else:
            print("Invalid order: please include every serial number exactly once.")

    # ----- lottery -----
    def start_lottery(self) -> None:
        if self.lottery_done:
            print("The lottery has already been completed in this session.")
            return
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        print(f"\nStarting the lottery with {len(prizes)} round(s).")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, len(prizes), prize)
        self.lottery_done = True

        self.show_summary(prizes)
        if ask("Export the winner list now? (y/n): ").lower() in ("y", "yes"):
            self.export_results()

    def _await_draw_command(self) -> str:
        """Wait for user command. Returns 'draw' or 'terminate'."""
        while True:
            cmd = ask("Press Enter to draw the next winner, or type 'pause' / 'terminate': ").lower()
            if cmd in ("", CONTINUE_CMD):
                return "draw"
            if cmd == TERMINATE_CMD:
                return "terminate"
            if cmd == PAUSE_CMD:
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = ask("(paused) > ").lower()
                    if sub == CONTINUE_CMD:
                        print("Lottery resumed.")
                        break
                    if sub == TERMINATE_CMD:
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
                continue
            print("Unknown command.")

    def _run_round(self, round_no: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n----- Round {round_no}/{total} -----")
        print(f"Prize: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for rule in describe_rules(prize):
            print(f"  * {rule}")

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            remaining = self.lottery.available_count(prize)
            if remaining == 0:
                print("No eligible candidates remain for this prize. Round ends early.")
                break
            print(f"Eligible candidates remaining: {remaining}")

            if self._await_draw_command() == "terminate":
                print("Round terminated manually. Remaining winners of this prize are skipped.")
                break

            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends early.")
                break

            round_winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")
            print("Current round results:")
            for index, won in enumerate(round_winners, start=1):
                print(f"  {index}. {won.name} ({won.department})")

        self.lottery.finish_round(prize, round_winners)
        print(f"Round {round_no} finished: {len(round_winners)}/{prize.quantity} winner(s) drawn.")

    def show_summary(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List (highest prize level first) =====")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  #{winner.sequence} {winner.user.name} ({winner.user.department}) "
                      f"- {winner.prize_name} at {winner.won_at}")

    def export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured; nothing to export.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    """Application entry point."""
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
    return 0
