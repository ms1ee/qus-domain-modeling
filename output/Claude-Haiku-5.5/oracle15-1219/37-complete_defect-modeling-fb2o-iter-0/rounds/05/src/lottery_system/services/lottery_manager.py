"""Lottery rule engine: eligibility pools, fallback protection and draws."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    User,
)


FALLBACK_TRIGGER_DRAWERS = {CHEN_QIXIAN, JIN_DUO}


def _same_text(a, b):
    return str(a).strip().casefold() == str(b).strip().casefold()


class LotteryManager:
    """Executes lottery rounds while enforcing all lottery rules."""

    def __init__(self, users):
        self.users = list(users)
        self.winners = []
        self._winner_names = set()
        # Per completed round of Chen Qixian / Jin Duo: True if the round
        # produced at least one Cheng Ru group member. Keeps the last two.
        self.last_two_draw_results = []

    # ------------------------------------------------------------- queries

    def has_won(self, user):
        return user.name.casefold() in self._winner_names

    def _available_users(self):
        return [u for u in self.users if not self.has_won(u)]

    def _is_fallback_active(self, prize):
        """Fallback: Ma Jiaqi's pool is limited to Cheng Ru group members when
        the last two results of Chen Qixian / Jin Duo contain no Cheng Ru members."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) >= 2
            and not any(self.last_two_draw_results[-2:])
        )

    def _get_eligible_pool(self, prize):
        """Return the users who may still win this prize."""
        available = self._available_users()

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return available

        # Fallback (Cheng Ru group protection) overrides avoidance groups.
        if self._is_fallback_active(prize):
            protected = [u for u in available if _same_text(u.department, CHENG_RU_GROUP)]
            if protected:
                return protected

        avoid = {str(g).strip().casefold() for g in prize.avoid_groups}
        return [u for u in available if u.department.strip().casefold() not in avoid]

    def get_pool_size(self, prize):
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize):
        """Human-readable description of the rules applying to this round."""
        if prize.associated_drawer == LI_BIN:
            return ("Only previous winners are excluded "
                    "(special rule for Li Bin: avoidance groups not applied).")
        if self._is_fallback_active(prize):
            return ("Fallback protection active: only Cheng Ru Group members are eligible "
                    "(avoidance groups overridden).")
        parts = ["Previous winners are excluded"]
        if prize.avoid_groups:
            parts.append("avoiding groups: " + ", ".join(prize.avoid_groups))
        return "; ".join(parts) + "."

    # ------------------------------------------------------------- actions

    def draw_one(self, prize):
        """Draw a single winner for the prize. Returns the User or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winner_names.add(user.name.casefold())
        self.winners.append(user)
        return user

    def end_round(self, prize, round_winners):
        """Record the outcome of a finished round for the fallback mechanism."""
        if prize.associated_drawer not in FALLBACK_TRIGGER_DRAWERS:
            return
        if not round_winners:
            return
        contains_cheng_ru = any(
            _same_text(u.department, CHENG_RU_GROUP) for u in round_winners
        )
        self.last_two_draw_results.append(contains_cheng_ru)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
