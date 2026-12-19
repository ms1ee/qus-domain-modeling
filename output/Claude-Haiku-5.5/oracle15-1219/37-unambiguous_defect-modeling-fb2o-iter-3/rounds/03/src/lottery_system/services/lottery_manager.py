"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User


CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
LOTTERY_PERSONS: list[str] = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

CHENG_RU_KEYWORD = "cheng ru"


def normalize(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def same_text(first: str, second: str) -> bool:
    return normalize(first) == normalize(second)


def is_cheng_ru_member(user: User) -> bool:
    return CHENG_RU_KEYWORD in normalize(user.department)


class LotteryManager:
    """Runs lottery draws for a list of users while enforcing all rules.

    Rules:
    - Previous winners are always excluded (anti-duplication, any prize type).
    - Members of the prize's avoidance groups are excluded.
    - Special rule: when the associated lottery person is "Li Bin", the
      avoidance-group filter is relaxed (previous winners are still excluded).
    - Fallback (Cheng Ru protection): if the last two draws by Chen Qixian / Jin Duo
      both had no Cheng Ru group member, Ma Jiaqi's prize pool is limited to
      Cheng Ru group members (ignoring avoidance groups).
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()
        self._round_hit_cheng_ru = False

    # ----- helpers -------------------------------------------------------
    def _is_available(self, user: User) -> bool:
        return normalize(user.name) not in self._winner_keys

    def _is_relaxed(self, prize: Prize) -> bool:
        return prize.associated_drawer is not None and same_text(prize.associated_drawer, LI_BIN)

    def _is_ma_jiaqi(self, prize: Prize) -> bool:
        return prize.associated_drawer is not None and same_text(prize.associated_drawer, MA_JIAQI)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    # ----- eligibility ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        if self._is_ma_jiaqi(prize) and self._fallback_active():
            return [
                user
                for user in self._users
                if self._is_available(user) and is_cheng_ru_member(user)
            ]

        relaxed = self._is_relaxed(prize)
        avoid = {normalize(group) for group in prize.avoid_groups}
        pool: list[User] = []
        for user in self._users:
            if not self._is_available(user):
                continue
            if not relaxed and normalize(user.department) in avoid:
                continue
            pool.append(user)
        return pool

    # ----- round control -------------------------------------------------
    def describe_rules(self, prize: Prize) -> str:
        parts: list[str] = ["Previous winners are excluded."]

        if prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
        else:
            parts.append("No group avoidance.")

        if self._is_relaxed(prize):
            parts.append("Special rule (Li Bin): group avoidance is relaxed.")

        if self._is_ma_jiaqi(prize):
            status = "ACTIVE" if self._fallback_active() else "not active"
            parts.append(
                "Fallback rule (Cheng Ru protection): if the last two draws of "
                "Chen Qixian and Jin Duo both had no Cheng Ru group member, the pool "
                f"is limited to Cheng Ru group members ({status} for this round)."
            )

        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}.")
        else:
            parts.append("No associated lottery person.")

        return " ".join(parts)

    def start_round(self, prize: Prize) -> None:
        self._round_hit_cheng_ru = False

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(normalize(user.name))
        if is_cheng_ru_member(user):
            self._round_hit_cheng_ru = True
        return user

    def finish_round(self, prize: Prize) -> None:
        drawer = prize.associated_drawer or ""
        if same_text(drawer, CHEN_QIXIAN) or same_text(drawer, JIN_DUO):
            self.last_two_draw_results.append(self._round_hit_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif same_text(drawer, MA_JIAQI):
            # Protection has been applied/consumed; restart the observation window.
            self.last_two_draw_results = []
        self._round_hit_cheng_ru = False
