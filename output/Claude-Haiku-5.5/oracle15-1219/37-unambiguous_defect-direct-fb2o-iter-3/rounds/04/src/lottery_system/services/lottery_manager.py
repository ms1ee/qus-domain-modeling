"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

import random

from lottery_system.common import (
    FALLBACK_SOURCE_DRAWERS,
    FALLBACK_TARGET_DRAWER,
    RELAXED_DRAWER,
    is_cheng_ru,
    normalize,
)


class LotteryManager:
    """Draws winners while enforcing the lottery rules."""

    def __init__(self, users, rng=None):
        self._users = list(users)
        self._winner_keys = set()
        self._winners = []
        self._rng = rng if rng is not None else random.Random()
        # Records whether each recent draw by a fallback source drawer
        # (Chen Qixian / Jin Duo) produced a Cheng Ru group member. Keeps last two.
        self.last_two_draw_results = []

    @property
    def winners(self):
        """Return winners in the order they were drawn."""
        return list(self._winners)

    def _available_users(self):
        """Users who have not won any prize yet (anti-duplication)."""
        return [u for u in self._users if normalize(u.name) not in self._winner_keys]

    def _fallback_active(self):
        """True when the last two source draws both had no Cheng Ru group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize):
        """Return the users eligible to win the given prize right now."""
        available = self._available_users()
        drawer = normalize(prize.associated_drawer)

        # Fallback: force Cheng Ru group members, ignoring avoidance groups.
        if drawer == normalize(FALLBACK_TARGET_DRAWER) and self._fallback_active():
            protected = [u for u in available if is_cheng_ru(u)]
            if protected:
                return protected

        # Special rule: relaxed filtering for Li Bin (avoidance groups ignored,
        # previous winners still excluded).
        if drawer == normalize(RELAXED_DRAWER):
            return available

        avoid = {normalize(group) for group in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def draw_one(self, prize):
        """Draw one winner for the prize. Returns the User, or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)
        key = normalize(winner.name)
        if key in self._winner_keys:
            raise RuntimeError(f"duplicate winner detected: {winner.name}")
        self._winner_keys.add(key)
        self._winners.append(winner)

        drawer = normalize(prize.associated_drawer)
        if drawer in {normalize(d) for d in FALLBACK_SOURCE_DRAWERS}:
            self.last_two_draw_results.append(is_cheng_ru(winner))
            del self.last_two_draw_results[:-2]
        return winner
