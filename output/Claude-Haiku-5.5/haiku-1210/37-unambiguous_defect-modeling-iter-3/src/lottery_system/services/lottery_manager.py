"""Lottery rule engine: filtering, special rules and Cheng Ru protection."""

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"
PROTECTED_PAIR = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_DRAWER = MA_JIAQI


def _norm(text) -> str:
    return (text or "").strip().lower()


def _same_person(a, b) -> bool:
    return _norm(a) != "" and _norm(a) == _norm(b)


def is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Runs lottery rounds over a fixed set of participants.

    last_two_draw_results: for the most recent draws by Chen Qixian / Jin Duo,
    True if that round produced at least one Cheng Ru Group member.
    """

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        self.last_two_draw_results: list[bool] = []
        self.current_round_winners: list[Winner] = []
        self._round_prize: Prize | None = None
        self._round_has_cheng_ru = False

    # ----- rule engine -------------------------------------------------
    def _winner_names(self) -> set[str]:
        return {_norm(w.user.name) for w in self.result_manager.all_winners()}

    def _is_fallback_active(self, prize: Prize) -> bool:
        return (
            _same_person(prize.associated_drawer, FALLBACK_DRAWER)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winners = self._winner_names()
        candidates = [user for user in self.users if _norm(user.name) not in winners]

        # Cheng Ru protection overrides everything, including avoidance groups.
        if self._is_fallback_active(prize):
            return [user for user in candidates if is_cheng_ru(user)]

        # Special rule for Li Bin: avoidance groups are relaxed.
        if _same_person(prize.associated_drawer, LI_BIN):
            return candidates

        avoided = {_norm(group) for group in prize.avoid_groups}
        return [user for user in candidates if _norm(user.department) not in avoided]

    def describe_rule(self, prize: Prize) -> str:
        rules = ["previous winners are excluded"]
        if self._is_fallback_active(prize):
            rules.append(
                "Cheng Ru protection active: only Cheng Ru Group members are eligible "
                "(avoidance groups overridden)"
            )
        elif _same_person(prize.associated_drawer, LI_BIN):
            rules.append("special rule for Li Bin: avoidance groups relaxed")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        return "; ".join(rules)

    # ----- round control -----------------------------------------------
    def start_round(self, prize: Prize) -> None:
        self._round_prize = prize
        self._round_has_cheng_ru = False
        self.current_round_winners = []

    def draw_one(self, prize: Prize | None = None) -> User | None:
        prize = prize or self._round_prize
        if prize is None:
            raise RuntimeError("No prize selected; call start_round first")
        if len(self.current_round_winners) >= prize.quantity:
            return None
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        winner = self.result_manager.add_winner(user, prize)
        self.current_round_winners.append(winner)
        if is_cheng_ru(user):
            self._round_has_cheng_ru = True
        return user

    def finish_round(self, prize: Prize | None = None) -> None:
        prize = prize or self._round_prize
        if prize is not None:
            drawer = prize.associated_drawer
            if any(_same_person(drawer, name) for name in PROTECTED_PAIR):
                self.last_two_draw_results.append(self._round_has_cheng_ru)
                self.last_two_draw_results = self.last_two_draw_results[-2:]
            elif _same_person(drawer, FALLBACK_DRAWER):
                # Ma Jiaqi's round closes the protection window.
                self.last_two_draw_results = []
        self._round_prize = None
        self._round_has_cheng_ru = False
