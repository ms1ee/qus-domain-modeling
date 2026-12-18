"""Lottery rule engine and draw logic."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    normalize,
)
from lottery_system.models import Prize, User


def _is_cheng_ru(user: User) -> bool:
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


class LotteryManager:
    """Applies lottery rules and performs draws.

    last_two_draw_results: for the two most recent rounds run by Chen Qixian or Jin Duo,
    True if that round produced at least one Cheng Ru Group winner, else False.
    """

    def __init__(self, users: list[User]):
        self._users = list(users)
        self._winner_keys: set[str] = set()
        self._round_winners: list[User] = []
        self.last_two_draw_results: list[bool] = []

    # ----- eligibility -----

    @staticmethod
    def _key(name: str) -> str:
        return normalize(name)

    def _available_users(self) -> list[User]:
        return [u for u in self._users if self._key(u.name) not in self._winner_keys]

    def is_fallback_active(self) -> bool:
        """Cheng Ru protection is active when neither of the last two drawer rounds
        (Chen Qixian / Jin Duo) contained a Cheng Ru Group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        drawer = normalize(prize.associated_drawer or "")

        # Special rule: Li Bin only filters previous winners.
        if drawer == normalize(LI_BIN):
            return available

        # Fallback: Ma Jiaqi's pool is forcibly limited to Cheng Ru Group members,
        # even if that group is an avoidance group of the prize.
        if drawer == normalize(MA_JIAQI) and self.is_fallback_active():
            return [u for u in available if _is_cheng_ru(u)]

        # Standard rule: exclude previous winners and avoidance groups.
        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        rules = ["previous winners are excluded"]
        drawer = normalize(prize.associated_drawer or "")
        if drawer == normalize(LI_BIN):
            rules.append("special rule: avoidance groups are NOT applied")
        elif drawer == normalize(MA_JIAQI) and self.is_fallback_active():
            rules.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible "
                "(avoidance groups ignored)"
            )
        elif prize.avoid_groups:
            rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer:
            rules.append(f"lottery person: {prize.associated_drawer}")
        return "; ".join(rules)

    # ----- drawing -----

    def start_round(self, prize: Prize) -> None:
        self._round_winners = []

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winner_keys.add(self._key(user.name))
        self._round_winners.append(user)
        return user

    def finish_round(self, prize: Prize) -> None:
        drawer = normalize(prize.associated_drawer or "")
        if drawer == normalize(MA_JIAQI) and self.is_fallback_active():
            # The protection has been applied once; reset the history.
            self.last_two_draw_results.clear()
        elif drawer in (normalize(CHEN_QIXIAN), normalize(JIN_DUO)) and self._round_winners:
            has_cheng_ru = any(_is_cheng_ru(u) for u in self._round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            del self.last_two_draw_results[:-2]
        self._round_winners = []
