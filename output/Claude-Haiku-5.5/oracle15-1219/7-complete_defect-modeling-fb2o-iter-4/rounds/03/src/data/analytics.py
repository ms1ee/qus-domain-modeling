"""Data analysis center: activity ranking, win rates, opening patterns, heatmap, CSV export."""
import bisect
import csv
import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from utils.config import EXPORT_DIR

SECONDS_PER_DAY = 86400
ACTIVITY_WINDOW_DAYS = 7
HEATMAP_SHADES = ".:-=+*#%@"
GOMOKU_SIZE = 15
_COORD_RE = re.compile(r"^([A-O])(\d{1,2})$")


@dataclass
class SequencePattern:
    sequence: str
    support: int
    frequency: float


@dataclass
class OpeningHeatmap:
    row_count: int
    column_count: int
    ascii_output: str


@dataclass
class ExportFile:
    file_path: str
    format: str
    includes_header: bool
    exported_at: int


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _resolve_player_id(self, value):
        """Accept a player ID string, a Player-like object, or a player name."""
        candidate = getattr(value, "player_id", value)
        if isinstance(candidate, str) and self.db.get_player(candidate) is None:
            row = self.db.get_player_by_name(candidate)
            if row is not None:
                return row["player_id"]
        return candidate

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else str(player_id)

    def _involves(self, game, player_id):
        return player_id in (game["player1_id"], game["player2_id"])

    def _is_winner(self, game, player_id):
        winner = game["winner_id"]
        if winner is None:
            return False
        return winner == player_id or winner == self._player_name(player_id)

    def _finished_games_for(self, player_id, game_type=None):
        games = self.db.list_games(status="finished", game_type=game_type)
        return [g for g in games if self._involves(g, player_id)]

    def _all_games_for(self, player_id, game_type=None):
        games = self.db.list_games(game_type=game_type)
        return [g for g in games if self._involves(g, player_id)]

    @staticmethod
    def _window_count(sorted_timestamps, now, days):
        """Sliding window: count timestamps in [now - days, now] using binary search bounds."""
        start = now - days * SECONDS_PER_DAY
        left = bisect.bisect_left(sorted_timestamps, start)
        right = bisect.bisect_right(sorted_timestamps, now)
        return right - left

    # ----- activity ranking -----
    def get_activity_ranking(self, days=ACTIVITY_WINDOW_DAYS, now=None):
        """Return list of (player name, battle count) for the last `days` days, descending.

        Every registered player and every player referenced by a battle is listed;
        players without battles in the window get 0.
        """
        now = time.time() if now is None else now
        timestamps = defaultdict(list)
        for game in self.db.list_games():
            timestamps[game["player1_id"]].append(game["start_time"])
            timestamps[game["player2_id"]].append(game["start_time"])
        player_ids = set(timestamps.keys())
        player_ids.update(p["player_id"] for p in self.db.list_players())
        ranking = []
        for player_id in player_ids:
            values = sorted(timestamps.get(player_id, []))
            count = self._window_count(values, now, days)
            ranking.append((self._player_name(player_id), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all battles the player took part in (0.0 when none)."""
        player_id = self._resolve_player_id(player_id)
        games = self._all_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if self._is_winner(g, player_id))
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        player_id = self._resolve_player_id(player_id)
        buckets = defaultdict(lambda: [0, 0])  # [wins, total]
        for game in self._finished_games_for(player_id, game_type):
            moment = datetime.fromtimestamp(game["start_time"])
            if period_type == "weekly":
                iso = moment.isocalendar()
                key = f"{iso[0]}-W{iso[1]:02d}"
            else:
                key = moment.strftime("%Y-%m")
            buckets[key][1] += 1
            if self._is_winner(game, player_id):
                buckets[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Opponent level from experience: novice (<5 finished games), intermediate (<20), expert."""
        player_id = self._resolve_player_id(player_id)
        finished = self.db.list_games(status="finished")
        experience = Counter()
        for game in finished:
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1

        def level_of(opponent_id):
            count = experience[opponent_id]
            if count < 5:
                return "novice"
            if count < 20:
                return "intermediate"
            return "expert"

        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = level_of(opponent)
            buckets[level][1] += 1
            if self._is_winner(game, player_id):
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ----- behaviour analysis -----
    def get_opening_patterns(self, min_support=2, max_length=3, opening_moves=10, game_type="gomoku"):
        """Mine high-frequency contiguous move subsequences within the opening phase."""
        games = self.db.list_games(status="finished", game_type=game_type)
        total = len(games)
        if total == 0:
            return []
        counts = Counter()
        for game in games:
            sequence = game["move_sequence"].split()[:opening_moves]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(sequence) - length + 1):
                    seen.add(tuple(sequence[start:start + length]))
            counts.update(seen)
        patterns = [
            SequencePattern(" ".join(seq), support, support / total)
            for seq, support in counts.items() if support >= min_support
        ]
        patterns.sort(key=lambda p: (-p.support, -len(p.sequence.split()), p.sequence))
        return patterns

    def get_opening_heatmap(self, opening_moves=10, game_type="gomoku"):
        size = GOMOKU_SIZE
        grid = [[0] * size for _ in range(size)]
        for game in self.db.list_games(status="finished", game_type=game_type):
            for coord in game["move_sequence"].split()[:opening_moves]:
                match = _COORD_RE.match(coord)
                if not match:
                    continue
                col = ord(match.group(1)) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    grid[row][col] += 1
        max_value = max(max(line) for line in grid)
        header = "     " + " ".join(chr(ord("A") + c) for c in range(size))
        lines = [header]
        for r in range(size):
            cells = []
            for value in grid[r]:
                if value == 0 or max_value == 0:
                    cells.append(HEATMAP_SHADES[0])
                else:
                    index = 1 + int(value * (len(HEATMAP_SHADES) - 2) / max_value)
                    cells.append(HEATMAP_SHADES[min(index, len(HEATMAP_SHADES) - 1)])
            lines.append(f"{r + 1:>3}  " + " ".join(cells))
        lines.append(f"Legend: '{HEATMAP_SHADES[0]}' = 0, '{HEATMAP_SHADES[-1]}' = highest "
                     f"(max count = {max_value}, first {opening_moves} moves)")
        return OpeningHeatmap(size, size, "\n".join(lines))

    # ----- export -----
    def export_csv(self, analysis_type, file_path=None):
        if analysis_type == "activity":
            description = [
                "player_name: player display name",
                f"battle_count: number of battles in the last {ACTIVITY_WINDOW_DAYS} days (sliding window)",
            ]
            header = ["player_name", "battle_count"]
            rows = [[name, count] for name, count in self.get_activity_ranking()]
            default_name = "activity_ranking.csv"
        elif analysis_type == "win_rate":
            description = [
                "player_name: player display name",
                "game_type: gomoku, xiangqi or all",
                "win_rate: wins divided by battles (0.0 - 1.0)",
            ]
            header = ["player_name", "game_type", "win_rate"]
            rows = []
            for player in self.db.list_players():
                for game_type in (None, "gomoku", "xiangqi"):
                    rate = self.get_win_rate(player["player_id"], game_type)
                    rows.append([player["name"], game_type or "all", round(rate, 4)])
            default_name = "win_rate.csv"
        elif analysis_type == "patterns":
            description = [
                "sequence: space separated move coordinates in the opening",
                "support: number of finished games containing the sequence",
                "frequency: support divided by number of finished games",
            ]
            header = ["sequence", "support", "frequency"]
            rows = [[p.sequence, p.support, round(p.frequency, 4)] for p in self.get_opening_patterns()]
            default_name = "opening_patterns.csv"
        else:
            raise ValueError(f"unknown analysis type: {analysis_type}")

        if file_path is None:
            file_path = os.path.join(EXPORT_DIR, default_name)
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return ExportFile(os.path.abspath(file_path), "csv", True, int(time.time()))
