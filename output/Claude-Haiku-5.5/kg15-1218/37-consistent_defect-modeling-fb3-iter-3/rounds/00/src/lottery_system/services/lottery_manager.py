import random

from lottery_system.config import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)


def _norm(text):
    return (text or "").strip().casefold()


class LotteryManager:
    """Lottery rule engine: eligibility pools, drawing and fallback tracking."""

    TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
    FALLBACK_DRAWER = MA_JIAQI

    def __init__(self, users):
        self.users = list(users)
        self.winner_names = set()
        # Results (True = Cheng Ru Group member won) of the most recent draws
        # made by Chen Qixian / Jin Duo; at most the last two are kept.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def is_cheng_ru_member(user):
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    @staticmethod
    def _is_drawer(prize, drawer_name):
        return prize.associated_drawer is not None and \
            _norm(prize.associated_drawer) == _norm(drawer_name)

    def is_winner(self, user):
        return user.name in self.winner_names

    def mark_winner(self, user):
        self.winner_names.add(user.name)

    def _available_users(self):
        return [u for u in self.users if u.name not in self.winner_names]

    def is_fallback_active(self, prize):
        """Ma Jiaqi's prize is restricted when the last two draws by Chen Qixian
        and Jin Duo both produced no Cheng Ru Group winner."""
        return (
            self._is_drawer(prize, self.FALLBACK_DRAWER)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize):
        available = self._available_users()

        if self.is_fallback_active(prize):
            cheng_ru = [u for u in available if self.is_cheng_ru_member(u)]
            if cheng_ru:
                return cheng_ru

        # Special rule: Li Bin only filters previous winners.
        if self._is_drawer(prize, LI_BIN):
            return available

        avoid = {_norm(g) for g in prize.avoid_groups}
        primary = [u for u in available if _norm(u.department) not in avoid]
        secondary = [u for u in available if _norm(u.department) in avoid]
        # Members of avoidance groups stay eligible but are drawn after others.
        return primary if primary else secondary

    def _record_draw(self, prize, user):
        if self._is_drawer(prize, self.FALLBACK_DRAWER):
            self.last_two_draw_results = []
        elif any(self._is_drawer(prize, d) for d in self.TRACKED_DRAWERS):
            self.last_two_draw_results.append(self.is_cheng_ru_member(user))
            self.last_two_draw_results = self.last_two_draw_results[-2:]

    def draw(self, prize):
        """Draw one winner for the prize. Returns User or None if no eligible person."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.mark_winner(user)
        self._record_draw(prize, user)
        return user

    def describe_rule(self, prize):
        drawer = prize.associated_drawer or "None (no specific drawer)"
        parts = [f"Drawer: {drawer}", "previous winners are excluded"]
        if self._is_drawer(prize, LI_BIN):
            parts.append("special rule: avoidance groups are NOT applied")
        elif prize.avoid_groups:
            parts.append(
                "avoidance groups (" + ", ".join(prize.avoid_groups)
                + ") are drawn after other members"
            )
        else:
            parts.append("no avoidance groups")
        if self._is_drawer(prize, self.FALLBACK_DRAWER):
            parts.append(
                "fallback: if the last two draws by Chen Qixian and Jin Duo had no "
                "Cheng Ru Group winner, only Cheng Ru Group members are eligible"
            )
            if self.is_fallback_active(prize):
                parts.append("FALLBACK ACTIVE for this round")
        return "; ".join(parts)
