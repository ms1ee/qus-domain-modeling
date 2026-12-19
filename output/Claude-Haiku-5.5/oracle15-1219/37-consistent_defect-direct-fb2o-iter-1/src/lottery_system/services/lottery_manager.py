"""Lottery rule engine."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


def _name_key(user: User) -> str:
    return user.name.strip().casefold()


def _is_cheng_ru(user: User) -> bool:
    return user.department.strip().casefold() == CHENG_RU_GROUP.casefold()


class LotteryManager:
    """Applies filtering, avoidance and fallback rules to draw winners.

    Rules:
    - Previous winners are never drawn again (no exceptions).
    - Members of the current prize's avoidance groups are automatically
      excluded from the pool (basic filtering, no exceptions for any lottery
      person), except where a special rule overrides it.
    - Lottery person 'Li Bin': only previous winners are filtered; avoidance
      groups are not applied.
    - Fallback (Cheng Ru protection): if neither of the last two results of
      Chen Qixian / Jin Duo contained a Cheng Ru Group member, the next
      lottery person Ma Jiaqi may only draw from Cheng Ru Group members, even
      if that group is an avoidance group of the prize.
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in this lottery."""
        return _name_key(user) in self._winner_keys

    def _available_users(self) -> list[User]:
        return [user for user in self._users if not self.is_winner(user)]

    def is_fallback_active(self, prize: Prize) -> bool:
        """Return True if the Cheng Ru fallback restriction applies to this prize."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the eligible candidates for the prize (first element is drawn next)."""
        available = self._available_users()

        if prize.associated_drawer == LI_BIN:
            random.shuffle(available)
            return available

        if self.is_fallback_active(prize):
            cheng_ru = [user for user in available if _is_cheng_ru(user)]
            if cheng_ru:
                random.shuffle(cheng_ru)
                return cheng_ru

        avoid = {group.strip().casefold() for group in prize.avoid_groups}
        eligible = [
            user for user in available
            if user.department.strip().casefold() not in avoid
        ]
        random.shuffle(eligible)
        return eligible

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = pool[0]
        self._winner_keys.add(_name_key(winner))
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback state after a round finishes."""
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            has_cheng_ru = any(_is_cheng_ru(user) for user in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results = []

    def get_rule_description(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to this prize round."""
        if prize.associated_drawer == LI_BIN:
            return (
                "Previous winners are excluded only; avoidance groups are not applied "
                "(special rule for Li Bin)."
            )
        if self.is_fallback_active(prize):
            return (
                "Fallback protection active: only Cheng Ru Group members are eligible "
                "for this round."
            )
        parts = ["Previous winners are excluded."]
        if prize.avoid_groups:
            groups = ", ".join(prize.avoid_groups)
            parts.append(f"Members of avoidance group(s) [{groups}] are excluded from this round.")
        else:
            parts.append("No avoidance groups configured.")
        if prize.associated_drawer:
            parts.append(f"Associated lottery person: {prize.associated_drawer}.")
        return " ".join(parts)
