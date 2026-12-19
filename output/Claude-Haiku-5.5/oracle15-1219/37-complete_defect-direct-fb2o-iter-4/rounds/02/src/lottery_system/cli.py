"""Command-line interface for the team building lottery."""

from lottery_system.models import CHENG_RU_GROUP, LI_BIN, MA_JIAQI, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MENU_TEXT = """
==================== Main Menu ====================
 1. Load default team building list
 2. Upload custom list (.txt, "Name,Department Group" per line)
 3. View department groups
 4. Load default prize library
 5. Add custom prize
 6. View / reorder prizes
 7. Configure avoidance groups for a prize
 8. Start lottery
 9. View winner list
10. Export winner list (awards_result_YYYYMMDD.txt)
 0. Exit
==================================================="""


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive controller for the lottery system."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self._completed_prizes: set[str] = set()

    # ------------------------------------------------------------------ helpers
    def _read(self, prompt: str = "") -> str:
        return input(prompt).strip()

    def _read_int(self, prompt: str, minimum: int = 1, maximum: int | None = None) -> int:
        while True:
            raw = self._read(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value < minimum or (maximum is not None and value > maximum):
                print(f"Please enter a number between {minimum} and {maximum if maximum is not None else 'infinity'}.")
                continue
            return value

    def _set_users(self, users: list[User]) -> None:
        self.users = list(users)
        self.lottery = None
        self._completed_prizes.clear()
        print(f"List loaded successfully: {len(self.users)} valid user(s).")

    def _accept_users(self, users: list[User], errors: list[str]) -> None:
        """Verify a loaded list and let the user decide how to handle problems."""
        if not users and errors:
            for error in errors:
                print(error)
            print("Upload failed. Current list unchanged.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._set_users(valid)
            return

        print(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate name(s):")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate Name: {dup.name} ({dup.department}) already appears earlier in the list")
        print(f"{len(valid)} valid user(s) available.")
        print("  [r] Remove the invalid/duplicate entries and keep the valid users")
        print("  [t] Terminate the upload (current list unchanged)")
        while True:
            choice = self._read("Choose r or t: ").lower()
            if choice == "r":
                self._set_users(valid)
                return
            if choice == "t":
                print("Upload terminated. Current list unchanged.")
                return
            print("Please enter r or t.")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _select_avoid_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            print("No department groups available. Load a participant list first to set avoidance groups.")
            return []
        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self._read("Enter group numbers separated by commas (blank = none): ")
        selected: list[str] = []
        for token in raw.replace(" ", "").split(","):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignoring invalid group selection: '{token}'")
        return selected

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "-"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    # ------------------------------------------------------------ menu actions
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._accept_users(users, errors)

    def _upload_custom_list(self) -> None:
        path = self._read("Enter the path of the .txt list: ").strip("\"'")
        if not path:
            print("No path given.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._accept_users(users, errors)

    def _show_groups(self) -> None:
        if not self.users:
            print("No list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"Valid department groups ({len(info)}):")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(error)
        else:
            print("Default prize library loaded.")

    def _add_prize(self) -> None:
        name = self._read("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._read_int("Quantity: ")
        groups = self._select_avoid_groups()
        drawer = self._read("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _manage_prize_order(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self._read("Enter new order as serial numbers (e.g. 2 1 3), blank to keep: ")
        if not raw:
            return
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated:")
            self._print_prizes()
        else:
            print("Invalid order: every serial number from 1 to N must appear exactly once.")

    def _configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        index = self._read_int("Select prize serial number: ", 1, len(prizes))
        prize = prizes[index - 1]
        prize.avoid_groups = self._select_avoid_groups()
        avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        print(f"Avoidance groups for '{prize.name}' set to: {avoid}")

    def _describe_rules(self, prize: Prize) -> list[str]:
        rules = ["Rule: previous winners are excluded (no one can win twice)."]
        if prize.associated_drawer == LI_BIN:
            rules.append("Special rule (Li Bin): only previous winners are filtered; avoidance groups do not apply.")
            return rules
        if prize.avoid_groups:
            rules.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("Avoided groups: none")
        if prize.associated_drawer:
            rules.append(f"Lottery person: {prize.associated_drawer}")
        if prize.associated_drawer == MA_JIAQI and self.lottery is not None:
            if self.lottery.is_fallback_active(prize):
                rules.append(f"Fallback active: only {CHENG_RU_GROUP} members are eligible in this round.")
            else:
                rules.append(
                    f"Fallback rule: if neither of the last two draws by Chen Qixian / Jin Duo "
                    f"included a {CHENG_RU_GROUP} member, only {CHENG_RU_GROUP} members are eligible."
                )
        return rules

    def _round_control(self, prompt: str) -> bool:
        """Handle manual control commands. Returns True to keep drawing, False to terminate."""
        while True:
            command = self._read(prompt).lower()
            if command in ("", "continue"):
                return True
            if command == "terminate":
                return False
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._read("> ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return True
                    if resume == "terminate":
                        return False
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause', 'continue' or 'terminate'.")
            prompt = "> "

    def _run_round(self, number: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print("\n" + "=" * 60)
        print(f"Round {number}/{total}: {prize.name} | Quantity: {prize.quantity}")
        for line in self._describe_rules(prize):
            print(f"  {line}")
        candidates = self.lottery.get_eligible_candidates(prize)
        print(f"  Eligible candidates: {len(candidates)}")
        print("=" * 60)

        if not candidates:
            print("No eligible candidates for this round. Round skipped.")
            self.lottery.finish_round(prize, [])
            return

        print("Commands: Enter = next draw | pause | continue | terminate")
        if not self._round_control("Press Enter to start this round: "):
            print("Round terminated.")
            self.lottery.finish_round(prize, [])
            return

        round_winners: list[User] = []
        for n in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(n)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates left; the round ends early.")
                break
            round_winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            if n < prize.quantity and not self._round_control("Press Enter for next draw: "):
                print("Round terminated by user.")
                break

        self.lottery.finish_round(prize, round_winners)

        print(f"\nResults for {prize.name}:")
        if round_winners:
            for index, user in enumerate(round_winners, start=1):
                print(f"  {index}. {user.name} ({user.department})")
        else:
            print("  (no winners)")

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Load the default library or add prizes first.")
            return

        if self.lottery is None:
            self.lottery = LotteryManager(self.users)
            for winner in self.result_manager.get_all_winners():
                self.lottery.register_winner(winner.user)

        print("\nLottery starting. Good luck everyone!")
        for number, prize in enumerate(prizes, start=1):
            if prize.name in self._completed_prizes:
                print(f"Prize '{prize.name}' was already drawn. Skipped.")
                continue
            if self.lottery.remaining_count() == 0:
                print("No participants left to draw from.")
                break
            self._run_round(number, len(prizes), prize)
            self._completed_prizes.add(prize.name)

        print("\nAll rounds completed.")
        self._print_summary(prizes)

    def _print_summary(self, prizes: list[Prize]) -> None:
        print("\n==================== Winner List ====================")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")
        print("=====================================================")

    def _show_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_summary(prizes)

    def _export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else f"Export failed: {message}")

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("Welcome to the Company Team Building Smart Lottery System")
        actions = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_prize,
            "6": self._manage_prize_order,
            "7": self._configure_avoid_groups,
            "8": self._start_lottery,
            "9": self._show_winners,
            "10": self._export_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._read("Select an option: ").lower()
            if choice in ("0", "exit", "quit"):
                print("Goodbye!")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option. Please try again.")
                continue
            try:
                action()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting the lottery system.")
                return


def main() -> None:
    """Entry point for the lottery command-line program."""
    LotteryCLI().run()


if __name__ == "__main__":
    main()
