"""Command-line interface for the lottery process."""

from __future__ import annotations

import re
import time

from lottery_system.constants import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.utils import normalize, ordinal

MENU_LINES = [
    "1. Load built-in default participant list",
    "2. Upload custom participant list (txt)",
    "3. View department groups and member counts",
    "4. Load preset prize library",
    "5. Add custom prize",
    "6. Configure avoidance groups for a prize",
    "7. Reorder prizes (lottery sequence)",
    "8. View prizes",
    "9. Start lottery",
    "10. Export results to txt",
    "0. Exit",
]


class LotteryCLI:
    def __init__(self, delay: float = 0.8):
        self.delay = delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self._actions = {
            "1": self._load_default_participants,
            "2": self._load_custom_participants,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_custom_prize,
            "6": self._configure_avoidance,
            "7": self._reorder_prizes,
            "8": self._show_prizes,
            "9": self._start_lottery,
            "10": self._export_results,
        }

    # ------------------------------------------------------------ basics
    @staticmethod
    def _say(text: str = "") -> None:
        print(text)

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    def run(self) -> None:
        self._say("=" * 60)
        self._say("  Company Team Building Smart Lottery System")
        self._say("=" * 60)
        try:
            while True:
                self._say()
                for line in MENU_LINES:
                    self._say(line)
                choice = self._ask("Select an option: ").strip()
                if choice == "0":
                    self._say("Goodbye!")
                    break
                action = self._actions.get(choice)
                if action is None:
                    self._say("Invalid option, please try again.")
                    continue
                action()
        except (EOFError, KeyboardInterrupt):
            self._say("\nExiting lottery system.")

    # ------------------------------------------------------ participants
    def _load_default_participants(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._print_errors(errors)
        self.users = users
        self._say(f"Loaded {len(users)} participants from the default list.")

    def _load_custom_participants(self) -> None:
        path = self._ask("Enter the path of the txt participant list: ").strip().strip('"')
        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            self._say(f"Found {len(errors)} issue(s) in the list:")
            self._print_errors(errors)
            choice = self._ask(
                "Type 'remove' to drop invalid/duplicate data and continue, "
                "or 'terminate' to abort the upload: "
            ).strip().lower()
            while choice not in ("remove", "terminate"):
                choice = self._ask("Please type 'remove' or 'terminate': ").strip().lower()
            if choice == "terminate":
                self._say("Upload terminated. Current participant list unchanged.")
                return
        if not users:
            self._say("No valid participants found. Upload aborted.")
            return
        self.users = users
        self._say(f"Loaded {len(users)} valid participants.")

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        if not info:
            self._say("No participants loaded. Please load a list first.")
            return
        self._say("Department groups:")
        for dept, count in info.items():
            self._say(f"  - {dept}: {count} member(s)")

    def _print_errors(self, errors) -> None:
        for error in errors:
            self._say(f"  ! {error}")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ------------------------------------------------------------- prizes
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        self._print_errors(errors)
        self._say("Preset prize library loaded.")

    def _parse_groups(self, text: str) -> list[str]:
        groups = self._group_names()
        result: list[str] = []
        for token in text.split(","):
            token = " ".join(token.split())
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                token = groups[int(token) - 1]
            if token not in result:
                result.append(token)
        return result

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._say("Quantity must be a positive integer.")
            return

        groups_info = self._group_names()
        if groups_info:
            self._say("Available groups:")
            for i, group in enumerate(groups_info, start=1):
                self._say(f"  {i}. {group}")
        groups = self._parse_groups(
            self._ask("Avoidance groups (numbers or names, comma separated; blank for none): ")
        )
        drawer = self._ask("Associated lottery person (blank for none): ").strip()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            self._say(f"Prize added: {prize.name} (quantity {prize.quantity}).")
        except ValueError as exc:
            self._say(f"Error: {exc}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        for i, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            self._say(
                f"{i}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | drawer: {drawer}"
            )

    def _configure_avoidance(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the prize number to configure: ").strip()
        if not text.isdigit() or not (1 <= int(text) <= len(prizes)):
            self._say("Invalid prize number.")
            return
        prize = prizes[int(text) - 1]
        groups_info = self._group_names()
        if groups_info:
            self._say("Available groups:")
            for i, group in enumerate(groups_info, start=1):
                self._say(f"  {i}. {group}")
        groups = self._parse_groups(
            self._ask("New avoidance groups (blank to clear): ")
        )
        prize.avoid_groups = groups
        self._say(f"Avoidance groups for '{prize.name}': {', '.join(groups) or 'none'}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the new order as serial numbers (e.g. 2 1 3): ").strip()
        try:
            order = [int(t) for t in re.split(r"[\s,]+", text) if t]
        except ValueError:
            self._say("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._say("Prize order updated.")
            self._show_prizes()
        else:
            self._say("Invalid order: each serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery
    def _describe_rule(self, prize) -> str:
        rules = ["Previous winners are excluded."]
        if prize.associated_drawer and normalize(prize.associated_drawer) == normalize(LI_BIN):
            rules.append("Special rule (Li Bin): avoidance groups are not applied.")
        elif prize.avoid_groups:
            rules.append(
                f"Avoidance group(s) {', '.join(prize.avoid_groups)}: members remain "
                f"eligible but are drawn after other members."
            )
        if self.lottery is not None and self.lottery.is_fallback_active(prize):
            rules.append("Cheng Ru group protection active: only Cheng Ru group members are eligible.")
        return " ".join(rules)

    def _start_lottery(self) -> None:
        if not self.users:
            self._say("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        self._say("Commands: press Enter to draw the next winner, 'pause' to interrupt, "
                  "'continue' to resume, 'terminate' to end the current round.")

        for round_no, prize in enumerate(prizes, start=1):
            self._say()
            self._say(f"=== Round {round_no}: {prize.name} | Quantity: {prize.quantity} ===")
            self._say(f"Rule: {self._describe_rule(prize)}")
            round_winners = self._run_round(prize)
            self._say(f"--- Round {round_no} results ---")
            if not round_winners:
                self._say("No winners in this round.")
            for winner in round_winners:
                self._say(
                    f"  {winner.winning_order}. {winner.user.name} ({winner.user.department}) "
                    f"- {prize.name}"
                )

        self._print_summary(prizes)
        if self._ask("Export results to txt now? (y/n): ").strip().lower() in ("y", "yes"):
            self._export_results()

    def _run_round(self, prize) -> list:
        won: list = []
        draw_no = 1
        while draw_no <= prize.quantity:
            cmd = self._ask(
                f"[{ordinal(draw_no)} winner] Press Enter to draw, or type pause / terminate: "
            ).strip().lower()
            if cmd == "terminate":
                self._say("Round terminated by operator. Skipping remaining draws.")
                break
            if cmd == "pause":
                if self._wait_while_paused() == "terminate":
                    self._say("Round terminated by operator. Skipping remaining draws.")
                    break
            elif cmd:
                self._say("Unknown command. Press Enter to draw, or type pause / terminate.")
                continue

            self._say(f"Currently drawing the {ordinal(draw_no)} winner...")
            time.sleep(self.delay)
            winner = self.lottery.draw_winner(prize)
            if winner is None:
                self._say("No eligible participants remain for this prize. Round ends early.")
                break
            won.append(winner)
            self._say(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}"
            )
            draw_no += 1
        return won

    def _wait_while_paused(self) -> str:
        self._say("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            cmd = self._ask("(paused) > ").strip().lower()
            if cmd == "continue":
                self._say("Lottery resumed.")
                return "continue"
            if cmd == "terminate":
                return "terminate"
            self._say("Type 'continue' or 'terminate'.")

    def _print_summary(self, prizes) -> None:
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        self._say()
        self._say("=== Final Winner List (by prize level, high to low) ===")
        for prize_name, winners in grouped.items():
            self._say(prize_name)
            if not winners:
                self._say("  (no winners)")
            for winner in winners:
                self._say(
                    f"  #{winner.winning_order}  {winner.user.name} "
                    f"({winner.user.department}) - {prize_name}"
                )

    def _export_results(self) -> None:
        if self.lottery is None:
            self._say("No lottery results to export yet. Run the lottery first.")
            return
        _, message = self.lottery.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._say(message)


def main() -> None:
    LotteryCLI().run()
