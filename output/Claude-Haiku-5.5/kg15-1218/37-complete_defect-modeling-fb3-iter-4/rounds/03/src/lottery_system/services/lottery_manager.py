"""Lottery rule engine: eligibility pools, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner


CHENG_RU_GROUP = "Cheng Ru Group"
SPECIAL_LOTTERY_PERSON = "Li Bin"
FALLBACK_TRIGGER_PERSONS = ("Chen Qixian", "Jin Duo")
FALLBACK_PROTECTED_PERSON = "Ma Jiaqi"


def _key(value: str | None) -> str:
    """Normalise names/groups for comparison (case-insensitive, whitespace-trimmed)."""
    return " ".join((value or "").split()).casefold()


_CHENG_RU_KEY = _key(CHENG_RU_GROUP)
_SPECIAL_KEY = _key(SPECIAL_LOTTERY_PERSON)
_PROTECTED_KEY = _key(FALLBACK_PROTECTED_PERSON)
_TRIGGER_KEYS = tuple(_key(name) for name in FALLBACK_TRIGGER_PERSONS)


class LotteryManager:
    """Draws winners for prizes while applying the lottery rules."""

    def __init__(
        self,
        users: list[User],
        result_manager: ResultManager | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._users = list(users)
        self.result_manager = result_manager if result_manager is not None else ResultManager()
        self._rng = rng if rng is not None else random.Random()
        # Per-round results of the trigger lottery persons (True = a Cheng Ru Group member won).
        self.last_two_draw_results: list[bool] = []

    def is_fallback_active(self) -> bool:
        """Fallback triggers when the last two trigger-person results both lack a Cheng Ru member."""
        results = list(self.last_two_draw_results)
        if len(results) < 2:
            return False
        return not any(results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the prize right now."""
        pool = [user for user in self._users if not self.result_manager.has_won(user)]

        drawer = _key(prize.associated_drawer)
        if drawer == _SPECIAL_KEY:
            # Special rule: only previous winners are filtered out.
            return pool

        if drawer == _PROTECTED_KEY and self.is_fallback_active():
            # Fallback: force the pool to Cheng Ru Group, even if it is an avoidance group.
            return [user for user in pool if _key(user.department) == _CHENG_RU_KEY]

        if prize.avoid_groups:
            avoided = {_key(group) for group in prize.avoid_groups}
            pool = [user for user in pool if _key(user.department) not in avoided]
        return pool

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["previous winners excluded"]
        drawer = prize.associated_drawer
        drawer_key = _key(drawer)
        if drawer:
            rules.append(f"lottery person: {drawer}")
        if drawer_key == _SPECIAL_KEY:
            rules.append("special rule: avoidance groups not applied")
        elif prize.avoid_groups:
            rules.append("avoids groups: " + ", ".join(prize.avoid_groups))
        if drawer_key == _PROTECTED_KEY:
            if self.is_fallback_active():
                rules.append("fallback active: only Cheng Ru Group members eligible")
            else:
                rules.append(
                    "fallback: Cheng Ru Group protection applies if the last two "
                    "Chen Qixian/Jin Duo rounds had no Cheng Ru Group winners"
                )
        return "; ".join(rules)

    def draw_step(self, prize: Prize) -> Winner | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        return self.result_manager.add_winner(user, prize)

    def record_round_result(self, prize: Prize, winners: list[Winner]) -> None:
        """Update fallback state after a prize round finishes."""
        drawer = _key(prize.associated_drawer)
        if drawer in _TRIGGER_KEYS:
            if winners:
                has_cheng_ru = any(
                    _key(w.user.department) == _CHENG_RU_KEY for w in winners
                )
                self.last_two_draw_results.append(has_cheng_ru)
                self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _PROTECTED_KEY:
            # The protection window is consumed once the protected person's round ends.
            self.last_two_draw_results.clear()
