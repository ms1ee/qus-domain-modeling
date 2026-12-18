"""Lottery rule engine: eligibility filtering, special rules, fallback and draws."""

import random

from lottery_system.models import (
    FALLBACK_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    RELAXED_DRAWER,
    is_cheng_ru_user,
    normalize_text,
)


_TRIGGER_KEYS = {normalize_text(name) for name in FALLBACK_TRIGGER_DRAWERS}
_FALLBACK_KEY = normalize_text(FALLBACK_DRAWER)
_RELAXED_KEY = normalize_text(RELAXED_DRAWER)


class LotteryManager:
    """Runs lottery draws while enforcing all lottery rules."""

    def __init__(self, users):
        self._users = list(users)
        self._winner_keys = set()
        # Records, for the most recent draws by Chen Qixian / Jin Duo,
        # whether the winner belonged to the Cheng Ru group.
        self.last_two_draw_results = []

    def _drawer_key(self, prize):
        return normalize_text(prize.associated_drawer or "")

    def _is_relaxed(self, prize):
        return self._drawer_key(prize) == _RELAXED_KEY

    def _is_fallback_active(self, prize):
        return (
            self._drawer_key(prize) == _FALLBACK_KEY
            and self.last_two_draw_results == [False, False]
        )

    def _get_eligible_pool(self, prize):
        """Return the users eligible to win the given prize right now."""
        candidates = [
            user for user in self._users
            if normalize_text(user.name) not in self._winner_keys
        ]

        # Fallback: Cheng Ru group protection overrides group avoidance.
        if self._is_fallback_active(prize):
            protected = [user for user in candidates if is_cheng_ru_user(user)]
            if protected:
                return protected

        # Special rule for Li Bin: relaxed filtering (group avoidance waived).
        if self._is_relaxed(prize):
            return candidates

        avoided = {normalize_text(group) for group in prize.avoid_groups}
        return [
            user for user in candidates
            if normalize_text(user.department) not in avoided
        ]

    def get_eligible_pool(self, prize):
        """Public accessor for the current eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def describe_rule(self, prize):
        """Return a human-readable description of the rules for a round."""
        parts = []
        if self._is_fallback_active(prize):
            parts.append(
                "Fallback protection active: only Cheng Ru Group members are "
                "eligible (group avoidance waived)."
            )
        elif self._is_relaxed(prize):
            parts.append(
                "Special rule for Li Bin: relaxed filtering, group avoidance waived."
            )
        elif prize.avoid_groups:
            parts.append(f"Avoid groups: {', '.join(prize.avoid_groups)}.")
        else:
            parts.append("No group avoidance.")
        parts.append("Previous winners are excluded.")
        return " ".join(parts)

    def draw(self, prize):
        """Draw one winner for the prize.

        Returns the winning User, or None if no eligible participant remains.
        """
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_keys.add(normalize_text(winner.name))

        drawer_key = self._drawer_key(prize)
        if drawer_key in _TRIGGER_KEYS:
            self.last_two_draw_results.append(is_cheng_ru_user(winner))
            del self.last_two_draw_results[:-2]
        elif drawer_key == _FALLBACK_KEY:
            # The fallback window is consumed by Ma Jiaqi's draw.
            self.last_two_draw_results.clear()
        return winner
