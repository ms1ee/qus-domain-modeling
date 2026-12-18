"""Lottery rule engine: eligibility filtering, special rules and fallback."""

from __future__ import annotations

import random

from lottery_system import config
from lottery_system.models import Prize, User


def _norm(text: object) -> str:
    return " ".join(str(text or "").split()).casefold()


def _same(a: object, b: object) -> bool:
    return _norm(a) == _norm(b)


def describe_prize_rules(prize: Prize) -> str:
    """Return a human-readable description of the rules applied to a prize."""
    rules = ["previous winners are excluded"]
    drawer = prize.associated_drawer

    if _same(drawer, config.LI_BIN):
        rules.append("special rule for Li Bin: avoidance groups do not apply")
    elif prize.avoid_groups:
        rules.append(
            "members of avoidance group(s) "
            + ", ".join(prize.avoid_groups)
            + " are drawn only after all other eligible members"
        )

    if _same(drawer, config.MA_JIAQI):
        rules.append(
            "fallback protection: if the last two draws by "
            f"{config.CHEN_QIXIAN} and {config.JIN_DUO} both produced no "
            f"{config.CHENG_RU_GROUP} winner, this draw is limited to "
            f"{config.CHENG_RU_GROUP} members"
        )

    if drawer:
        rules.append(f"lottery person: {drawer}")
    return "; ".join(rules)


class LotteryManager:
    """Performs individual draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users = list(users)
        self._winner_names: set[str] = set()
        # Results (True = winner belongs to Cheng Ru Group) of the most recent
        # draws by Chen Qixian / Jin Duo, newest last, at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in this session."""
        return user.name in self._winner_names

    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        return _same(user.department, config.CHENG_RU_GROUP)

    @staticmethod
    def _in_avoid_groups(user: User, prize: Prize) -> bool:
        return any(_same(user.department, group) for group in prize.avoid_groups)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _build_tiers(self, prize: Prize) -> tuple[list[list[User]], bool]:
        """Return prioritized candidate tiers and whether fallback protection applied.

        Earlier tiers are always drawn before later ones. Members of avoidance
        groups form the last tier, so they are drawn only after all others.
        """
        candidates = [user for user in self._users if not self.is_winner(user)]
        drawer = prize.associated_drawer

        if _same(drawer, config.MA_JIAQI) and self._fallback_active():
            protected = [user for user in candidates if self.is_cheng_ru_member(user)]
            if protected:
                return [protected], True

        if _same(drawer, config.LI_BIN):
            return [candidates], False

        normal = [user for user in candidates if not self._in_avoid_groups(user, prize)]
        avoided = [user for user in candidates if self._in_avoid_groups(user, prize)]
        return [normal, avoided], False

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users currently eligible for the prize's next draw.

        Previous winners are always excluded. Members of avoidance groups are
        excluded while other eligible members remain; they become eligible only
        after all other members are exhausted.
        """
        tiers, _ = self._build_tiers(prize)
        for tier in tiers:
            if tier:
                return list(tier)
        return []

    def _record_draw_result(self, is_cheng_ru_winner: bool) -> None:
        self.last_two_draw_results = (self.last_two_draw_results + [is_cheng_ru_winner])[-2:]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        tiers, fallback_used = self._build_tiers(prize)
        chosen: User | None = None
        for tier in tiers:
            if tier:
                chosen = self._rng.choice(tier)
                break
        if chosen is None:
            return None

        self._winner_names.add(chosen.name)
        drawer = prize.associated_drawer
        if _same(drawer, config.CHEN_QIXIAN) or _same(drawer, config.JIN_DUO):
            self._record_draw_result(self.is_cheng_ru_member(chosen))
        elif _same(drawer, config.MA_JIAQI) and fallback_used:
            # The protection has been applied; start a fresh observation window.
            self.last_two_draw_results = []
        return chosen
