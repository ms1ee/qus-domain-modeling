"""Data analysis center: activity ranking, win rates, sequence mining and exports."""

import csv
import itertools
import time
from collections import Counter

from game.gomoku import BOARD_SIZE, COL_LETTERS, parse_gomoku_position

SECONDS_PER_DAY = 86400
HEATMAP_CHARS = " .:-=+*#%@"
MAX_SEQUENCE_PREFIX = 12
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
OPPONENT_LEVEL_LABELS = {
    "novice": "新手(<5局)",
    "intermediate": "进阶(5-19局)",
    "expert": "高手(>=20局)",
}


def classify_opponent_level(game_count):
    if game_count < 5:
        return "novice"
    if game_count < 20:
        return "intermediate"
    return "expert"


def export_csv(path, header, rows, descriptions=None):
    """Write CSV with optional '#' description lines before the header row."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        for line in descriptions or []:
            handle.write(f"# {line}\n")
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.get_players()}

    def _finished_games(self, player_id=None, game_type=None):
        return self.db_manager.query_games(
            statuses=("finished",), game_type=game_type, player_id=player_id
        )

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Battle counts per player inside the sliding window [now - days, now]."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        names = self._player_names()
        counts = Counter()
        for game in self.db_manager.query_games(statuses=None, since=window_start):
            if game["start_time"] > now:
                continue
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        ranking = [
            (names.get(pid, f"Player#{pid}"), count)
            for pid, count in counts.items()
            if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            total, wins = buckets.get(key, (0, 0))
            total += 1
            if game["winner_id"] == player_id:
                wins += 1
            buckets[key] = (total, wins)
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        played = Counter()
        for game in self._finished_games(game_type=game_type):
            played[game["player1_id"]] += 1
            played[game["player2_id"]] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        for game in self._finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = classify_opponent_level(played[opponent])
            stats[level][0] += 1
            if game["winner_id"] == player_id:
                stats[level][1] += 1
        return {
            level: (wins / total if total else 0.0)
            for level, (total, wins) in stats.items()
        }

    # ----- behaviour analysis -----
    def get_frequent_sequences(self, game_type="gomoku", length=2, min_support=2, top_k=10):
        """Frequent ordered move subsequences (SPMF-style sequential pattern mining)."""
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for game in self._finished_games(game_type=game_type):
            moves = game["move_sequence"].split()[:MAX_SEQUENCE_PREFIX]
            support.update(set(itertools.combinations(moves, length)))
        results = [
            (pattern, count)
            for pattern, count in support.items()
            if count >= min_support
        ]
        results.sort(key=lambda item: (-item[1], item[0]))
        return results[:top_k]

    def get_opening_heatmap(self, first_n=10):
        """Count how often each gomoku intersection is used in the first N moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._finished_games(game_type="gomoku"):
            for token in game["move_sequence"].split()[:first_n]:
                position = parse_gomoku_position(token)
                if position is not None:
                    row, col = position
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        maximum = max((max(row) for row in grid), default=0)
        size = len(grid)
        lines = ["Opening Heatmap (gomoku, first moves)"]
        lines.append("   " + "".join(f"{letter} " for letter in COL_LETTERS[:size]))
        for index, row in enumerate(grid, start=1):
            chars = []
            for value in row:
                if maximum == 0:
                    level = 0
                else:
                    level = round(value / maximum * (len(HEATMAP_CHARS) - 1))
                chars.append(HEATMAP_CHARS[level] + " ")
            lines.append(f"{index:>2} " + "".join(chars))
        legend = " ".join(f"'{ch}'" for ch in HEATMAP_CHARS)
        lines.append(f"Legend (low -> high): {legend}")
        return "\n".join(lines)

    # ----- export -----
    def export_activity_ranking_csv(self, path, days=7, now=None):
        ranking = self.get_activity_ranking(days, now)
        rows = [[rank, name, count] for rank, (name, count) in enumerate(ranking, start=1)]
        return export_csv(
            path,
            ["rank", "player_name", "battle_count"],
            rows,
            descriptions=[
                f"activity_ranking: battles in the last {days} days (sliding window)",
                "rank: position in the ranking (1 = most active)",
                "player_name: display name of the player",
                "battle_count: number of battles started in the window",
            ],
        )

    def export_win_rate_csv(self, path, game_type=None):
        rows = []
        for player in self.db_manager.get_players():
            pid = player["player_id"]
            games = self._finished_games(pid, game_type)
            wins = sum(1 for game in games if game["winner_id"] == pid)
            rate = wins / len(games) if games else 0.0
            rows.append([pid, player["name"], len(games), wins, f"{rate:.4f}"])
        return export_csv(
            path,
            ["player_id", "player_name", "finished_games", "wins", "win_rate"],
            rows,
            descriptions=[
                f"win_rate: finished games ({game_type or 'all game types'})",
                "player_id: unique player identifier",
                "player_name: display name of the player",
                "finished_games: completed battles involving the player",
                "wins: battles won by the player",
                "win_rate: wins / finished_games (0 if no games)",
            ],
        )
