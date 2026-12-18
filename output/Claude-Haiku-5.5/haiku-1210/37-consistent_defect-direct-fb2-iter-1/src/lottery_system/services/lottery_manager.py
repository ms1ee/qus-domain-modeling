"""Lottery rule engine: eligibility filtering and winner drawing."""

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
    is_cheng_ru_group,
    normalize_group,
)


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_names: set[str] = set()
        # One entry per Chen Qixian / Jin Duo lottery round (most recent two kept):
        # True if that round produced at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        # Identity of the round that produced the latest entry.
        self._last_round_prize: Prize | None = None
        self._last_round_drawer: str | None = None
        self._rng = rng if rng is not None else random.Random()

    @property
    def winners(self) -> list[User]:
        """All users who have won so far, in winning order."""
        return list(self._winners)

    def _available_users(self) -> list[User]:
        """Users who have not won yet (anti-duplication)."""
        return [u for u in self._users if u.name not in self._winner_names]

    def _cheng_ru_fallback_active(self) -> bool:
        """True when neither of the last two Chen/Jin rounds included Cheng Ru members."""
        return (
            len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = self._available_users()

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize.
        if prize.associated_drawer == MA_JIAQI and self._cheng_ru_fallback_active():
            return [u for u in available if is_cheng_ru_group(u.department)]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return available

        # Default rule: exclude previous winners and avoidance groups.
        avoid = {normalize_group(g) for g in prize.avoid_groups}
        return [u for u in available if normalize_group(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize."""
        rules: list[str] = []
        if prize.associated_drawer == LI_BIN:
            rules.append(
                "Special rule: only previous winners are excluded; "
                "avoidance groups are not applied"
            )
        else:
            rules.append("Previous winners are excluded")
            if prize.avoid_groups:
                rules.append("Avoidance groups excluded: " + ", ".join(prize.avoid_groups))
            else:
                rules.append("No avoidance groups")
        if prize.associated_drawer == MA_JIAQI and self._cheng_ru_fallback_active():
            rules.append(f"Fallback active: only {CHENG_RU_GROUP} members are eligible")
        if prize.associated_drawer:
            rules.append(f"Associated lottery person: {prize.associated_drawer}")
        return "; ".join(rules)

    def _record_person_draw(self, prize: Prize, user: User) -> None:
        """Aggregate Chen Qixian / Jin Duo round results into last_two_draw_results."""
        is_new_round = (
            not self.last_two_draw_results
            or prize is not self._last_round_prize
            or prize.associated_drawer != self._last_round_drawer
        )
        if is_new_round:
            self.last_two_draw_results.append(False)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
            self._last_round_prize = prize
            self._last_round_drawer = prize.associated_drawer
        if is_cheng_ru_group(user.department):
            self.last_two_draw_results[-1] = True

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if the pool is empty."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winners.append(user)
        self._winner_names.add(user.name)

        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self._record_person_draw(prize, user)
        return user
