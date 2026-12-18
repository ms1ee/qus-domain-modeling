"""Lottery rule engine: eligibility filtering and drawing."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)


def _norm(text):
    """Normalize a department/group name for comparison."""
    return (text or "").strip().casefold()


def _is_cheng_ru(user):
    """Return True if the user belongs to the Cheng Ru group."""
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


def _in_groups(user, groups):
    """Return True if the user's department is one of the given groups."""
    normalized = {_norm(g) for g in groups}
    return _norm(user.department) in normalized


class LotteryManager:
    """Draws winners while enforcing the lottery rules."""

    def __init__(self, users):
        self.users = list(users)
        self._winner_names = set()
        # Results (True = the draw by Chen Qixian / Jin Duo produced a
        # Cheng Ru group member) of the two most recent such draws.
        self.last_two_draw_results = []

    def has_won(self, name):
        """Return True if the person has already won a prize in this process."""
        return name in self._winner_names

    def is_fallback_active(self, prize):
        """Cheng Ru group protection applies to Ma Jiaqi's prize when the two
        most recent Chen Qixian / Jin Duo draws both had no Cheng Ru group winner."""
        if _norm(prize.associated_drawer) != _norm(MA_JIAQI):
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        recent = self.last_two_draw_results[-2:]
        return not any(recent)

    def _get_eligible_pool(self, prize):
        """Return the users eligible to win the given prize."""
        candidates = [u for u in self.users if u.name not in self._winner_names]

        # Fallback mechanism overrides avoidance groups.
        if self.is_fallback_active(prize):
            return [u for u in candidates if _is_cheng_ru(u)]

        # Special rule: relaxed filtering for Li Bin (no avoidance groups).
        if _norm(prize.associated_drawer) == _norm(LI_BIN):
            return candidates

        return [u for u in candidates if not _in_groups(u, prize.avoid_groups or [])]

    def describe_rule(self, prize):
        """Return a human-readable description of the rules for this prize."""
        parts = ["Previous winners are excluded"]
        if _norm(prize.associated_drawer) == _norm(LI_BIN):
            parts.append("relaxed rules for Li Bin: avoidance groups not applied")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if self.is_fallback_active(prize):
            parts.append(
                "Cheng Ru group protection active: only Cheng Ru group members eligible"
            )
        return "; ".join(parts)

    def draw(self, prize):
        """Draw one winner for the prize. Returns a User or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        winner = random.choice(pool) if pool else None

        if winner is not None:
            self._winner_names.add(winner.name)

        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            is_cheng_ru = winner is not None and _is_cheng_ru(winner)
            self.last_two_draw_results.append(is_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        return winner
