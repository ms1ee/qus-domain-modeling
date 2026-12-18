"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_group,
    same_group,
)


class LotteryManager:
    """Runs individual draws while applying the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Members of a prize's avoidance groups are excluded from the primary pool and
      are only drawn after all other eligible members are exhausted.
    - Lottery person "Li Bin" only excludes previous winners.
    - Fallback: if the last two draws by Chen Qixian / Jin Duo contained no Cheng Ru
      group member, Ma Jiaqi's prize pool is restricted to Cheng Ru group members.
      The draw history is consumed by Ma Jiaqi's round.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Results (True = Cheng Ru member won) of the most recent draws by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._rng = rng if rng is not None else random.Random()

    def _is_previous_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _is_avoid_member(self, user: User, prize: Prize) -> bool:
        return any(same_group(user.department, group) for group in prize.avoid_groups)

    def _fallback_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the primary eligible pool for the next draw of the given prize."""
        candidates = [u for u in self.users if not self._is_previous_winner(u)]
        if prize.associated_drawer == LI_BIN:
            return candidates
        if self._fallback_active(prize):
            protected = [u for u in candidates if is_cheng_ru_group(u.department)]
            if protected:
                return protected
        return [u for u in candidates if not self._is_avoid_member(u, prize)]

    def _get_avoid_pool(self, prize: Prize) -> list[User]:
        """Return remaining avoidance-group members, drawn only after the primary pool."""
        if prize.associated_drawer == LI_BIN:
            return []
        return [
            u
            for u in self.users
            if not self._is_previous_winner(u) and self._is_avoid_member(u, prize)
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_avoid_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)
        return winner

    def record_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback history after a round finishes."""
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            has_protected = any(is_cheng_ru_group(u.department) for u in round_winners)
            self.last_two_draw_results.append(has_protected)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results.clear()

    def describe_rules(self, prize: Prize) -> list[str]:
        """Return human-readable rule descriptions for a prize round."""
        lines: list[str] = []
        if prize.associated_drawer:
            lines.append(f"Lottery person: {prize.associated_drawer}")
        else:
            lines.append("Lottery person: none specified")
        if prize.associated_drawer == LI_BIN:
            lines.append("Rule: previous winners are excluded; avoidance groups are NOT applied")
            return lines
        lines.append("Rule: previous winners are excluded")
        if prize.avoid_groups:
            lines.append(
                "Avoidance groups: "
                + ", ".join(prize.avoid_groups)
                + " (members remain eligible but are drawn after other members)"
            )
        if self._fallback_active(prize):
            lines.append("Fallback active: only Cheng Ru group members are eligible for this prize")
        return lines
