"""Command-line interface for the team building lottery system."""

from lottery_system.constants import LI_BIN, LOTTERY_PERSONS, FALLBACK_TARGET_PERSON
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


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
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.lottery_manager = None
        self.result_manager = ResultManager()
        self._drawn_prize_names: set[str] = set()

    # ------------------------------------------------------------------ helpers
    def _say(self, message: str = "") -> None:
        self._print(message)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                self._say("Please enter a whole number.")
                continue
            if value > 0:
                return value
            self._say("Please enter a positive number.")

    def _groups_list(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _apply_users(self, users) -> None:
        if self.result_manager.get_all_winners():
            self._say("Note: participant list changed; previous lottery results have been cleared.")
        self.users = list(users)
        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self._drawn_prize_names = set()

    # ------------------------------------------------------------- entry point
    def run(self) -> None:
        self._say("=" * 60)
        self._say("  Company Team Building - Smart Lottery System")
        self._say("=" * 60)
        try:
            if not self._load_list_flow():
                self._say("Exiting.")
                return
            while True:
                self._show_main_menu()
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self._load_list_flow()
                elif choice == "2":
                    self._show_groups()
                elif choice == "3":
                    self._prize_menu()
                elif choice == "4":
                    self._start_lottery()
                elif choice == "5":
                    self._show_summary()
                elif choice == "6":
                    self._export()
                elif choice == "0":
                    self._say("Goodbye!")
                    return
                else:
                    self._say("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            self._say("\nInput closed. Exiting.")

    def _show_main_menu(self) -> None:
        self._say("")
        self._say("---------------- Main Menu ----------------")
        self._say("  1. Reload participant list")
        self._say("  2. View department groups")
        self._say("  3. Manage prizes")
        self._say("  4. Start lottery")
        self._say("  5. View winner summary")
        self._say("  6. Export winner list")
        self._say("  0. Exit")

    # -------------------------------------------------------- list management
    def _load_list_flow(self) -> bool:
        while True:
            self._say("Load participant list:")
            self._say("  1. Use built-in default team building list")
            self._say("  2. Upload custom txt list (each line: Name,Department Group)")
            self._say("  0. Cancel")
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                return bool(self.users)
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ").strip().strip('"')
                if not path:
                    self._say("No path entered.")
                    continue
                users, errors = self.list_manager.load_custom_list(path)
            else:
                self._say("Invalid option.")
                continue
            if self._review_and_confirm(users, errors):
                return True

    def _review_and_confirm(self, users, errors) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._apply_users(valid)
            self._say(f"Loaded {len(valid)} participants.")
            return True

        self._say("Validation issues found:")
        for error in errors:
            self._say(f"  - {error}")
        for dup in duplicates:
            self._say(f"  - Duplicate name: {dup.name} ({dup.department})")

        while True:
            choice = self._ask(
                "Options: [r] remove invalid data and continue, "
                "[m] manually remove entries, [t] terminate upload: "
            ).strip().lower()
            if choice == "r":
                return self._finish_review(valid)
            if choice == "m":
                self._say("Current valid participants:")
                for user in valid:
                    self._say(f"  - {user.name} ({user.department})")
                names = self._ask("Enter names to remove, comma-separated (blank for none): ")
                to_remove = {n.strip() for n in names.split(",") if n.strip()}
                remaining = [u for u in valid if u.name not in to_remove]
                self._say(f"Removed {len(valid) - len(remaining)} entries.")
                return self._finish_review(remaining)
            if choice == "t":
                self._say("Upload terminated. No changes were applied.")
                return False
            self._say("Invalid option, please try again.")

    def _finish_review(self, valid) -> bool:
        if not valid:
            self._say("No valid participants remain. Upload cancelled.")
            return False
        self._apply_users(valid)
        self._say(f"Loaded {len(valid)} participants.")
        return True

    def _show_groups(self) -> None:
        if not self.users:
            self._say("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Department groups:")
        for i, (dept, count) in enumerate(info.items(), start=1):
            self._say(f"  {i}. {dept}: {count} people")
        self._say(f"Total: {len(self.users)} people")

    # ----------------------------------------------------------- prize config
    def _prize_menu(self) -> None:
        while True:
            self._say("")
            self._say("---------------- Prize Management ----------------")
            self._say("  1. Load preset prizes")
            self._say("  2. Add custom prize")
            self._say("  3. View prizes")
            self._say("  4. Reorder prizes (lottery sequence)")
            self._say("  0. Back")
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                return
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(f"  - {error}")
                else:
                    self._say("Preset prizes loaded.")
            elif choice == "2":
                self._add_prize_flow()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_flow()
            else:
                self._say("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        for i, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            status = " (drawn)" if prize.name in self._drawn_prize_names else ""
            self._say(
                f"  {i}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}{status}"
            )

    def _ask_lottery_person(self):
        self._say("Associated lottery person: " + ", ".join(LOTTERY_PERSONS) + " (blank for none)")
        while True:
            value = self._ask("Lottery person: ").strip()
            if not value:
                return None
            for person in LOTTERY_PERSONS:
                if person.lower() == value.lower():
                    return person
            self._say("Unknown lottery person.")

    def _select_groups(self) -> list[str]:
        groups = self._groups_list()
        if not groups:
            return []
        self._say("Available groups:")
        for i, group in enumerate(groups, start=1):
            self._say(f"  {i}. {group}")
        while True:
            raw = self._ask(
                "Select avoidance groups by number or name, comma-separated (blank for none): "
            ).strip()
            if not raw:
                return []
            selected: list[str] = []
            ok = True
            for token in (t.strip() for t in raw.split(",")):
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    group = groups[int(token) - 1]
                else:
                    group = next((g for g in groups if g.lower() == token.lower()), None)
                if group is None:
                    self._say(f"Unknown group: {token}")
                    ok = False
                    break
                if group not in selected:
                    selected.append(group)
            if ok:
                return selected

    def _add_prize_flow(self) -> None:
        name = self._ask("Prize name: ").strip()
        if not name:
            self._say("Prize name cannot be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._ask_lottery_person()
        groups = self._select_groups()
        if drawer == LI_BIN and groups:
            self._say("Note: Li Bin's prizes ignore avoidance groups.")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            self._say(f"Prize '{name}' added.")
        except ValueError as exc:
            self._say(f"Error: {exc}")

    def _reorder_flow(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            self._say("At least two prizes are needed to reorder.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers, e.g. 2,1,3: ").strip()
        try:
            order = [int(x) for x in raw.split(",") if x.strip()]
        except ValueError:
            self._say("Invalid order: please enter serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._say("Prize order updated.")
        else:
            self._say("Invalid order: each serial number must be used exactly once.")

    # ---------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users or self.lottery_manager is None:
            self._say("Please load a participant list first.")
            return
        pending = [
            p for p in self.prize_manager.get_prizes()
            if p.name not in self._drawn_prize_names
        ]
        if not pending:
            self._say("No pending prize rounds. Configure prizes first.")
            return
        total = len(pending)
        self._say(f"Lottery started with {total} round(s).")
        for index, prize in enumerate(pending, start=1):
            self._run_round(index, total, prize)
            self._drawn_prize_names.add(prize.name)
        self._say("All lottery rounds completed.")
        self._show_summary()

    def _describe_rules(self, prize) -> str:
        parts = []
        if prize.associated_drawer == LI_BIN:
            parts.append(
                "Special rule (Li Bin): only previous winners are excluded; "
                "avoidance groups do not apply"
            )
        else:
            parts.append("Previous winners are excluded")
            if prize.avoid_groups:
                parts.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        if prize.associated_drawer == FALLBACK_TARGET_PERSON:
            parts.append(
                "Fallback: if Chen Qixian and Jin Duo's last two draws had no "
                "Cheng Ru Group winner, the pool is limited to Cheng Ru Group"
            )
        return "; ".join(parts)

    def _wait_for_action(self) -> str:
        while True:
            cmd = self._ask(
                "Press Enter to draw the next winner (or type pause / terminate): "
            ).strip().lower()
            if cmd in ("", "continue"):
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                self._say("Lottery paused.")
                while True:
                    cmd2 = self._ask(
                        "Type 'continue' to resume or 'terminate' to end this round: "
                    ).strip().lower()
                    if cmd2 == "continue":
                        self._say("Lottery resumed.")
                        return "draw"
                    if cmd2 == "terminate":
                        return "terminate"
                    self._say("Unknown command.")
            self._say("Unknown command.")

    def _run_round(self, round_no: int, total: int, prize) -> None:
        self._say("")
        self._say(f"--- Round {round_no}/{total}: {prize.name} ---")
        self._say(f"Quantity: {prize.quantity}")
        self._say(f"Rule: {self._describe_rules(prize)}")

        round_winners = []
        for order in range(1, prize.quantity + 1):
            action = self._wait_for_action()
            if action == "terminate":
                self._say("Round terminated, skipping remaining draws.")
                break
            self._say(f"Currently drawing the {_ordinal(order)} winner...")
            user = self.lottery_manager.draw(prize)
            if user is None:
                self._say("No eligible participants remain for this prize; round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            self._say(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        self._say(f"Round {round_no} results:")
        if not round_winners:
            self._say("  (no winners)")
        for i, winner in enumerate(round_winners, start=1):
            self._say(f"  {i}. {winner.user.name} ({winner.user.department})")

    # ---------------------------------------------------------------- results
    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            self._say("No winners yet.")
            return
        self._say("=== Winner List ===")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            self._say(f"{prize_name}:")
            for winner in winners:
                self._say(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize_name}"
                )

    def _export(self) -> None:
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._say(message)


def main() -> None:
    LotteryCLI().run()
