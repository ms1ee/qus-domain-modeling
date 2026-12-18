"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


def _is_cheng_ru(user: User) -> bool:
    return user.department.strip().casefold() == CHENG_RU_GROUP.casefold()


class LotteryManager:
    """Draws winners one at a time while enforcing the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        # Every person who has won so far (in winning order), regardless of prize.
        self.winners: list[User] = []
        # Records, for the two most recent draws by Chen Qixian / Jin Duo,
        # whether that draw produced at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    @property
    def drawn_names(self) -> set[str]:
        """Names of all previous winners."""
        return {w.name for w in self.winners}

    def _fallback_active(self) -> bool:
        """True when the last two draws (Chen Qixian and Jin Duo) had no Cheng Ru member."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users who may win the given prize right now."""
        # Anti-duplication and basic filtering: exclude previous winners.
        excluded = self.drawn_names
        pool = [u for u in self.users if u.name not in excluded]

        drawer = prize.associated_drawer
        # Special rule: Li Bin's draws only filter previous winners.
        if drawer == LI_BIN:
            return pool

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's draws; overrides avoid groups
        # and strictly limits the pool to Cheng Ru group members.
        if drawer == MA_JIAQI and self._fallback_active():
            return [u for u in pool if _is_cheng_ru(u)]

        # Normal rule: apply avoidance groups.
        avoid = {g.strip().casefold() for g in prize.avoid_groups}
        return [u for u in pool if u.department.strip().casefold() not in avoid]

    def draw_next(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible person exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winners.append(winner)
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update the fallback state after a round completes."""
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            hit = any(_is_cheng_ru(w) for w in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        elif drawer == MA_JIAQI:
            # The consecutive-draw condition has been consumed by this draw.
            self.last_two_draw_results = []
