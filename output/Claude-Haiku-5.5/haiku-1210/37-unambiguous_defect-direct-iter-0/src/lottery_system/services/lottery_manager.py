"""Lottery rule engine: filtering, special lottery person rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


class LotteryManager:
    """Runs individual draws while enforcing all lottery rules.

    last_two_draw_results holds, for the two most recent rounds run by the
    lottery persons Chen Qixian / Jin Duo, whether that round produced at
    least one Cheng Ru Group winner.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_keys: set[str] = set()
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    def _is_cheng_ru(self, user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        """True when the last two results of Chen Qixian / Jin Duo both lack Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [user for user in self._users if not self.is_winner(user)]
        drawer = _norm(prize.associated_drawer)

        # Fallback (Cheng Ru group protection): overrides avoidance groups.
        if drawer == _norm(MA_JIAQI) and self._fallback_active():
            cheng_ru_pool = [user for user in available if self._is_cheng_ru(user)]
            if cheng_ru_pool:
                return cheng_ru_pool

        # Special rule for Li Bin: relaxed filtering, avoidance groups are ignored.
        if drawer == _norm(LI_BIN):
            return available

        # Basic filtering: exclude avoidance groups.
        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in available if _norm(user.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None when no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winners.append(winner)
        self._winner_keys.add(_norm(winner.name))
        return winner

    def complete_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a finished round for the Cheng Ru fallback mechanism."""
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            has_cheng_ru = any(self._is_cheng_ru(user) for user in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]

    def describe_rule(self, prize: Prize) -> str:
        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(LI_BIN):
            return (
                "Relaxed rules for Li Bin: previous winners are excluded; "
                "avoidance groups are ignored."
            )
        parts = ["previous winners are excluded"]
        if prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        text = "Standard rules: " + "; ".join(parts) + "."
        if drawer == _norm(MA_JIAQI):
            if self._fallback_active():
                text += (
                    " Cheng Ru Group protection is ACTIVE: only Cheng Ru Group members "
                    "are eligible (overrides avoidance groups)."
                )
            else:
                text += " Cheng Ru Group protection is inactive."
        return text
