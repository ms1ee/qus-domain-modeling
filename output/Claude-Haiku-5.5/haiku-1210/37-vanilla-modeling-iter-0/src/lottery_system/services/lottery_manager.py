"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru,
    is_same,
    normalize,
)


class LotteryManager:
    """Runs lottery draws while enforcing all lottery rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru group member) of the last two
        # rounds drawn by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []

    def is_fallback_active(self) -> bool:
        """True when the last two Chen/Jin rounds contained no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the participants eligible to win the given prize."""
        pool = [user for user in self.users if normalize(user.name) not in self._winner_keys()]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if is_same(drawer, LI_BIN):
            return pool

        # Fallback (Cheng Ru group protection) overrides avoidance groups.
        if is_same(drawer, MA_JIAQI) and self.is_fallback_active():
            return [user for user in pool if is_cheng_ru(user.department)]

        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in pool if normalize(user.department) not in avoid]

    def _winner_keys(self) -> set[str]:
        return {normalize(name) for name in self.winner_names}

    def describe_rule(self, prize: Prize) -> str:
        """Return a human-readable description of the rules for a prize round."""
        drawer = prize.associated_drawer
        avoid_text = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer_text = f"Lottery person: {drawer}. " if drawer else ""

        if is_same(drawer, LI_BIN):
            return (
                f"{drawer_text}Special rule: only previous winners are excluded; "
                f"avoidance groups are not applied."
            )
        if is_same(drawer, MA_JIAQI) and self.is_fallback_active():
            return (
                f"{drawer_text}Fallback active: prize pool limited to "
                f"{CHENG_RU_GROUP} members (previous winners excluded)."
            )
        return (
            f"{drawer_text}Previous winners are excluded; "
            f"avoidance groups: {avoid_text}."
        )

    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns a User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.winner_names.add(user.name)
        return user

    def finish_round(self, prize: Prize, winners) -> None:
        """Update fallback tracking after a prize round has finished."""
        drawer = prize.associated_drawer
        if is_same(drawer, CHEN_QIXIAN) or is_same(drawer, JIN_DUO):
            hit = any(is_cheng_ru(user.department) for user in winners)
            self.last_two_draw_results.append(hit)
            del self.last_two_draw_results[:-2]
        elif is_same(drawer, MA_JIAQI):
            # The fallback protection has been applied; reset the tracking.
            self.last_two_draw_results.clear()
