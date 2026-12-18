"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from lottery_system.models import Prize, User


CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Draws winners round by round while enforcing lottery rules."""

    def __init__(self, users: list[User], seed: int | None = None) -> None:
        self._users = list(users)
        self._winner_keys: set[str] = set()
        self._rng = random.Random(seed)
        # Results of the last two Chen Qixian / Jin Duo rounds:
        # True means the round produced at least one Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []
        self._round_prize: Prize | None = None
        self._round_winners: list[User] = []
        self._round_fallback = False

    # ----- helpers -------------------------------------------------------
    def _is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    @staticmethod
    def _is_drawer(prize: Prize, drawer: str) -> bool:
        return _norm(prize.associated_drawer) == _norm(drawer)

    @staticmethod
    def _avoid_set(prize: Prize) -> set[str]:
        return {_norm(group) for group in (prize.avoid_groups or [])}

    def needs_cheng_ru_fallback(self, prize: Prize) -> bool:
        """True when Ma Jiaqi's prize must be limited to Cheng Ru Group members."""
        return (
            self._is_drawer(prize, MA_JIAQI)
            and self.last_two_draw_results == [False, False]
        )

    # ----- eligibility ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the primary eligible pool for a prize.

        - Previous winners are always excluded.
        - Fallback (Cheng Ru protection) limits the pool to Cheng Ru Group members,
          overriding avoidance groups.
        - Li Bin only filters previous winners; avoidance groups are not applied.
        - Otherwise members of the prize's avoidance groups are excluded here and
          are only drawn afterwards (see _get_deferred_pool).
        """
        candidates = [user for user in self._users if not self._is_winner(user)]
        if self.needs_cheng_ru_fallback(prize):
            return [user for user in candidates if self._is_cheng_ru(user)]
        if self._is_drawer(prize, LI_BIN):
            return candidates
        avoid = self._avoid_set(prize)
        return [user for user in candidates if _norm(user.department) not in avoid]

    def _get_deferred_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members, drawn only after all other eligible members."""
        if self.needs_cheng_ru_fallback(prize) or self._is_drawer(prize, LI_BIN):
            return []
        avoid = self._avoid_set(prize)
        if not avoid:
            return []
        return [
            user
            for user in self._users
            if not self._is_winner(user) and _norm(user.department) in avoid
        ]

    # ----- round control ------------------------------------------------
    def start_round(self, prize: Prize) -> None:
        if self._round_prize is not None:
            raise RuntimeError("A lottery round is already in progress.")
        self._round_prize = prize
        self._round_winners = []
        self._round_fallback = self.needs_cheng_ru_fallback(prize)

    def has_active_round(self) -> bool:
        return self._round_prize is not None

    def round_remaining(self) -> int:
        if self._round_prize is None:
            return 0
        return max(0, self._round_prize.quantity - len(self._round_winners))

    def draw_next(self) -> User | None:
        """Draw one winner for the active round. Returns None if nothing can be drawn."""
        if self._round_prize is None:
            raise RuntimeError("No lottery round is in progress.")
        if self.round_remaining() == 0:
            return None
        pool = self._get_eligible_pool(self._round_prize)
        if not pool:
            pool = self._get_deferred_pool(self._round_prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(_norm(winner.name))
        self._round_winners.append(winner)
        return winner

    def finish_round(self) -> list[User]:
        """End the active round (complete or terminated) and update draw history."""
        if self._round_prize is None:
            return []
        prize = self._round_prize
        winners = list(self._round_winners)

        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            hit = any(self._is_cheng_ru(user) for user in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        elif self._round_fallback:
            # Protection has been applied once; reset the history.
            self.last_two_draw_results = []

        self._round_prize = None
        self._round_winners = []
        self._round_fallback = False
        return winners
