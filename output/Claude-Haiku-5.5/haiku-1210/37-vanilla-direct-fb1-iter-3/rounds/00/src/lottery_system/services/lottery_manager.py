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
    normalize_text,
)


PROTECTION_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
PROTECTED_DRAWER = MA_JIAQI


def _is_cheng_ru(user: User) -> bool:
    return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)


class LotteryManager:
    """Applies lottery rules and draws winners for each prize."""

    def __init__(self, users, rng=None):
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self._rng = rng if rng is not None else random.Random()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if that prize's winners contained a Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []

    def _is_protection_active(self, prize: Prize) -> bool:
        """Fallback: Ma Jiaqi's pool is limited to Cheng Ru Group when the
        last two results from Chen Qixian / Jin Duo both lack Cheng Ru members."""
        return (
            prize.associated_drawer is not None
            and normalize_text(prize.associated_drawer) == normalize_text(PROTECTED_DRAWER)
            and len(self.last_two_draw_results) >= 2
            and not any(self.last_two_draw_results[-2:])
        )

    def _is_special_li_bin(self, prize: Prize) -> bool:
        return prize.associated_drawer is not None and (
            normalize_text(prize.associated_drawer) == normalize_text(LI_BIN)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        pool = [u for u in self._users if normalize_text(u.name) not in self._winner_keys]

        if self._is_special_li_bin(prize):
            # Special rule: only previous winners are filtered.
            return pool

        if self._is_protection_active(prize):
            # Fallback overrides avoidance groups.
            return [u for u in pool if _is_cheng_ru(u)]

        avoid = {normalize_text(g) for g in prize.avoid_groups}
        return [u for u in pool if normalize_text(u.department) not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        if self._is_special_li_bin(prize):
            return (
                "Special rule (Li Bin): only previous winners are excluded; "
                "avoidance groups are not applied."
            )
        if self._is_protection_active(prize):
            return (
                "Cheng Ru Group protection: the last two draws by Chen Qixian and "
                "Jin Duo had no Cheng Ru Group winners, so only Cheng Ru Group "
                "members are eligible (overrides avoidance groups)."
            )
        rule = "Previous winners are excluded"
        if prize.avoid_groups:
            rule += "; avoidance groups: " + ", ".join(prize.avoid_groups)
        return rule + "."

    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns User, or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(normalize_text(winner.name))
        return winner

    def end_round(self, prize: Prize, round_winners) -> None:
        """Record the outcome of a finished round for the fallback mechanism."""
        if prize.associated_drawer is None:
            return
        if normalize_text(prize.associated_drawer) in {
            normalize_text(name) for name in PROTECTION_TRIGGER_DRAWERS
        }:
            hit = any(_is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
