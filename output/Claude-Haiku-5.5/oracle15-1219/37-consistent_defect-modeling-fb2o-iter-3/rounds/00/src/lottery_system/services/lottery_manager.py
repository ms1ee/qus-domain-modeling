"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User, is_cheng_ru_group, normalize

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"

_TRACKED_DRAWERS = (normalize(CHEN_QIXIAN), normalize(JIN_DUO))


def _drawer_key(prize: Prize) -> str:
    return normalize(prize.associated_drawer) if prize.associated_drawer else ""


class LotteryManager:
    """Applies the lottery rules and draws winners."""

    def __init__(self, users: list[User]):
        self.users: list[User] = list(users)
        self.winner_keys: set[str] = set()
        # Results of recent prize rounds drawn by Chen Qixian / Jin Duo:
        # True means the round contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _available_users(self) -> list[User]:
        return [u for u in self.users if normalize(u.name) not in self.winner_keys]

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru protection: active for Ma Jiaqi when the last two Chen/Jin results had no Cheng Ru member."""
        return (_drawer_key(prize) == normalize(MA_JIAQI)
                and len(self.last_two_draw_results) == 2
                and not any(self.last_two_draw_results))

    def _split_pool(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (primary tier, avoidance tier). Avoidance members are drawn only after primary members."""
        available = self._available_users()

        if self.is_fallback_active(prize):
            cengru = [u for u in available if is_cheng_ru_group(u.department)]
            if cengru:
                return cengru, []

        if _drawer_key(prize) == normalize(LI_BIN):
            # Special rule: only previous winners are filtered out.
            return available, []

        avoid = {normalize(g) for g in prize.avoid_groups}
        primary: list[User] = []
        secondary: list[User] = []
        for user in available:
            if normalize(user.department) in avoid:
                secondary.append(user)
            else:
                primary.append(user)
        return primary, secondary

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Eligible candidates in draw priority order (non-avoidance members first)."""
        primary, secondary = self._split_pool(prize)
        return primary + secondary

    def has_candidates(self, prize: Prize) -> bool:
        """True if at least one candidate can still be drawn for the prize."""
        return bool(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is available."""
        primary, secondary = self._split_pool(prize)
        tier = primary or secondary
        if not tier:
            return None
        winner = self._rng.choice(tier)
        self.winner_keys.add(normalize(winner.name))
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback history after a prize round has finished."""
        drawer = _drawer_key(prize)
        if drawer in _TRACKED_DRAWERS:
            has_cengru = any(is_cheng_ru_group(u.department) for u in winners)
            self.last_two_draw_results.append(has_cengru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == normalize(MA_JIAQI) and self.is_fallback_active(prize):
            # Fallback consumed; start a fresh observation window.
            self.last_two_draw_results = []

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applying to a prize round."""
        key = _drawer_key(prize)
        parts = ["Previous winners are excluded"]

        if key == normalize(LI_BIN):
            parts.append("Special rule (Li Bin): avoidance groups do not apply")
        elif prize.avoid_groups:
            parts.append(
                "Avoidance groups: " + ", ".join(prize.avoid_groups)
                + " (members are drawn after other members)"
            )

        if key == normalize(MA_JIAQI):
            if self.is_fallback_active(prize):
                parts.append("Cheng Ru fallback ACTIVE: only Cheng Ru Group members are eligible")
            else:
                parts.append(
                    "Cheng Ru fallback: applies if the last two draws by "
                    "Chen Qixian/Jin Duo had no Cheng Ru Group winners"
                )
        return "; ".join(parts)
