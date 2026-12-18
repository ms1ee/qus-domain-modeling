"""Lottery rule engine."""

import random

from lottery_system.models import User


CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_TARGET_DRAWER = MA_JIAQI
HISTORY_LENGTH = 2


def _normalize(value):
    return value.strip().casefold()


def is_cheng_ru_member(user):
    """Return True if the user belongs to the Cheng Ru group."""
    return _normalize(user.department) == _normalize(CHENG_RU_GROUP)


class LotteryManager:
    """Applies lottery rules and performs draws across all rounds."""

    def __init__(self, users):
        self.users = list(users)
        # Outcomes (True = winner is Cheng Ru member) of the most recent draws
        # made by Chen Qixian or Jin Duo, at most two entries.
        self.last_two_draw_results = []
        self._winner_names = set()
        self._rng = random.Random()

    def _non_winners(self):
        return [u for u in self.users if _normalize(u.name) not in self._winner_names]

    def _is_avoided(self, user, prize):
        groups = {_normalize(g) for g in prize.avoid_groups}
        return _normalize(user.department) in groups

    def is_fallback_active(self, prize):
        """Return True if Cheng Ru group protection applies to this prize's next draw."""
        return (
            prize.associated_drawer == FALLBACK_TARGET_DRAWER
            and len(self.last_two_draw_results) == HISTORY_LENGTH
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize):
        """Return the pool the next winner of `prize` is drawn from.

        Rules:
        - Previous winners are always excluded (anti-duplication).
        - Li Bin: only previous winners are excluded; avoidance groups do not apply.
        - Fallback: if Ma Jiaqi draws and the last two draws by Chen Qixian and
          Jin Duo contained no Cheng Ru group member, the pool is limited to
          Cheng Ru group members (even if it is an avoidance group).
        - Avoidance groups: their members remain eligible but are only drawn
          once no other eligible member is left.
        """
        candidates = self._non_winners()
        if prize.associated_drawer == LI_BIN:
            return candidates

        if self.is_fallback_active(prize):
            protected = [u for u in candidates if is_cheng_ru_member(u)]
            if protected:
                return protected

        primary = [u for u in candidates if not self._is_avoided(u, prize)]
        if primary:
            return primary
        return [u for u in candidates if self._is_avoided(u, prize)]

    def _get_eligible_pool_public(self, prize):
        return self._get_eligible_pool(prize)

    def eligible_pool(self, prize):
        """Public accessor for the current eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw(self, prize):
        """Draw one winner for the prize. Returns User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(_normalize(user.name))
        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(is_cheng_ru_member(user))
            del self.last_two_draw_results[:-HISTORY_LENGTH]
        return user

    def is_winner(self, user):
        """Return True if the user has already won in this lottery."""
        return _normalize(user.name) in self._winner_names
