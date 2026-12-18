"""Lottery rule engine: filtering, avoidance tiers and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners according to the configured lottery rules."""

    LI_BIN = "Li Bin"
    FALLBACK_DRAWER = "Ma Jiaqi"
    TRACKED_DRAWERS = ("Chen Qixian", "Jin Duo")
    PROTECTED_GROUP = "Cheng Ru Group"

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Records, for the two most recent tracked lottery persons' rounds,
        # whether at least one Cheng Ru Group member was drawn.
        self.last_two_draw_results: list[bool] = []

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won a prize in this session."""
        return user.name in self._winner_names

    @classmethod
    def _is_protected(cls, user: User) -> bool:
        return user.department.strip().casefold() == cls.PROTECTED_GROUP.casefold()

    def _fallback_active(self) -> bool:
        """Fallback triggers when the last two tracked results contain no Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _split_pool(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (primary_pool, avoidance_pool).

        primary_pool: users eligible under the basic rules (previous winners
        and avoidance group members excluded).
        avoidance_pool: avoidance group members, only drawn after primary_pool
        is exhausted.
        """
        available = [user for user in self._users if user.name not in self._winner_names]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if drawer == self.LI_BIN:
            return available, []

        # Fallback protection: Ma Jiaqi's pool is forced to Cheng Ru Group members,
        # even if that group is an avoidance group of the prize.
        if drawer == self.FALLBACK_DRAWER and self._fallback_active():
            return [user for user in available if self._is_protected(user)], []

        avoid = {group.strip().casefold() for group in prize.avoid_groups if group.strip()}
        primary: list[User] = []
        avoided: list[User] = []
        for user in available:
            if user.department.strip().casefold() in avoid:
                avoided.append(user)
            else:
                primary.append(user)
        return primary, avoided

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users eligible for the prize under the basic filtering rules.

        Previous winners and members of the prize's avoidance groups are excluded,
        except for the special Li Bin rule and the Cheng Ru fallback rule.
        """
        primary, _ = self._split_pool(prize)
        return primary

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None when nobody is eligible."""
        primary, avoided = self._split_pool(prize)
        candidates = primary or avoided
        if not candidates:
            return None
        winner = random.choice(candidates)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Record the outcome of a finished round for the fallback mechanism."""
        if prize.associated_drawer in self.TRACKED_DRAWERS:
            hit = any(self._is_protected(winner) for winner in winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
