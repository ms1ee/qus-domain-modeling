"""Lottery rule engine: eligibility filtering, special rules and drawing."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    User,
    Prize,
)


def _same(first, second) -> bool:
    """Case- and whitespace-insensitive string comparison."""
    if first is None or second is None:
        return False
    return first.strip().casefold() == second.strip().casefold()


class LotteryManager:
    """Applies lottery rules and draws winners for each prize round."""

    FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
    FALLBACK_TARGET_DRAWER = MA_JIAQI

    def __init__(self, users) -> None:
        self.users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Records whether each recent draw by Chen Qixian / Jin Duo included a Cheng Ru member.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in this lottery."""
        return user.name in self._winner_names

    def _available_users(self) -> list[User]:
        return [user for user in self.users if user.name not in self._winner_names]

    def _is_avoid_member(self, user: User, prize: Prize) -> bool:
        return any(_same(user.department, group) for group in prize.avoid_groups)

    def _fallback_active(self) -> bool:
        """Cheng Ru protection: last two trigger draws both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _build_tiers(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (filtered pool, last-resort tier).

        Filtered pool: previous winners and avoidance-group members are excluded.
        Last-resort tier: avoidance-group members, drawn only when the filtered
        pool is exhausted (they remain eligible but come after other members).
        """
        available = self._available_users()

        # Special rule: Li Bin only filters previous winners.
        if _same(prize.associated_drawer, LI_BIN):
            return available, []

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if _same(prize.associated_drawer, self.FALLBACK_TARGET_DRAWER) and self._fallback_active():
            cheng_ru_members = [
                user for user in available if _same(user.department, CHENG_RU_GROUP)
            ]
            if cheng_ru_members:
                return cheng_ru_members, []

        pool = [user for user in available if not self._is_avoid_member(user, prize)]
        last_resort = [user for user in available if self._is_avoid_member(user, prize)]
        return pool, last_resort

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users eligible under the basic filtering rules.

        Previous winners and members of the prize's avoidance groups are excluded.
        Li Bin's prize does not apply avoidance groups; the Cheng Ru fallback
        restricts the pool to Cheng Ru group members.
        """
        pool, _ = self._build_tiers(prize)
        return pool

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool, last_resort = self._build_tiers(prize)
        if pool:
            chosen_pool = pool
        else:
            chosen_pool = last_resort
        if not chosen_pool:
            return None

        winner = random.choice(chosen_pool)
        self._winner_names.add(winner.name)

        if any(_same(prize.associated_drawer, drawer) for drawer in self.FALLBACK_TRIGGER_DRAWERS):
            self.last_two_draw_results.append(_same(winner.department, CHENG_RU_GROUP))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def describe_rules(self, prize: Prize) -> list[str]:
        """Return human-readable descriptions of the rules applying to the prize."""
        descriptions = ["Basic filter: previous winners are excluded from the draw."]

        drawer = prize.associated_drawer
        if drawer is None:
            descriptions.append("Lottery person: none specified (standard rules).")
        else:
            descriptions.append(f"Lottery person: {drawer}.")

        if _same(drawer, LI_BIN):
            descriptions.append("Special rule: avoidance groups are NOT applied for Li Bin.")
        elif prize.avoid_groups:
            groups = ", ".join(prize.avoid_groups)
            descriptions.append(
                f"Avoidance groups: {groups}. Their members are excluded from the normal pool "
                "and are drawn only after all other members are exhausted."
            )

        if any(_same(drawer, trigger) for trigger in self.FALLBACK_TRIGGER_DRAWERS):
            descriptions.append(
                "Cheng Ru protection: draw results are monitored for the next lottery person."
            )
        if _same(drawer, self.FALLBACK_TARGET_DRAWER):
            descriptions.append(
                "Fallback rule: if the last two Chen Qixian/Jin Duo draws had no Cheng Ru group "
                "member, the pool is limited to Cheng Ru group members."
            )
        return descriptions
