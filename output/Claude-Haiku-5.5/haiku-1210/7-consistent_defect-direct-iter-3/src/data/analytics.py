"""Data analysis center: activity ranking, win rates, opening heatmap, move patterns and CSV export."""

import bisect
import csv
import os
import time
from collections import Counter

from game.gomoku import BOARD_SIZE, COL_LETTERS, coordinate_name, parse_coordinate, split_move_sequence

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
OPPONENT_LEVEL_ORDER = ("novice", "regular", "expert")


def opponent_level(finished_games):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "regular"
    return "expert"


def render_heatmap(grid):
    """Render a 2D count grid as an ASCII heatmap with a legend."""
    size = len(grid)
    max_value = max((max(row) for row in grid), default=0)
    letters = COL_LETTERS[:size]
    lines = ["    " + "".join(f"{c} " for c in letters)]
    for r in range(size):
        cells = []
        for c in range(size):
            value = grid[r][c]
            if value <= 0 or max_value <= 0:
                ch = HEATMAP_SHADES[0]
            else:
                level = 1 + round((value / max_value) * (len(HEATMAP_SHADES) - 2))
                ch = HEATMAP_SHADES[min(level, len(HEATMAP_SHADES) - 1)]
            cells.append(ch * 2)
        lines.append(f"{r + 1:>3} " + "".join(cells))
    lines.append(
        f"Legend: ' ' = 0 plays, '{HEATMAP_SHADES[1:]}' = increasing frequency "
        f"(max {max_value} plays)"
    )
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics over stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- activity -------------------------------------------------------

    def get_activity_ranking(self, days=7, now=None):
        """Battle counts per player within a sliding window of the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else float(now)
        window_start = now - days * SECONDS_PER_DAY
        players = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        games = self.db_manager.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time <= ?",
            (now,),
        )
        timeline = {p["player_id"]: [] for p in players}
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                if pid in timeline:
                    timeline[pid].append(game["start_time"])
        ranking = []
        for player in players:
            times = sorted(timeline[player["player_id"]])
            # Sliding window: the left boundary moves forward as the window start advances.
            left = bisect.bisect_left(times, window_start)
            ranking.append((player["name"], len(times) - left))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------

    def _player_finished_games(self, player_id, game_type=None):
        sql = (
            "SELECT game_id, game_type, player1_id, player2_id, winner_id, start_time "
            "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        )
        params = [int(player_id), int(player_id)]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.fetch_all(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        rows = self._player_finished_games(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == int(player_id))
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="monthly"):
        """Win rate per week ('weekly', %Y-W%W) or month ('monthly', %Y-%m)."""
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        groups = {}
        for row in self._player_finished_games(player_id):
            key = time.strftime(fmt, time.localtime(row["start_time"]))
            wins, total = groups.get(key, (0, 0))
            groups[key] = (wins + (row["winner_id"] == int(player_id)), total + 1)
        return {key: wins / total for key, (wins, total) in sorted(groups.items())}

    def get_win_rate_by_opponent_level(self, player_id):
        """Win rate grouped by opponent level (novice / regular / expert)."""
        pid = int(player_id)
        counts = {
            r["pid"]: r["n"]
            for r in self.db_manager.fetch_all(
                "SELECT pid, COUNT(*) AS n FROM ("
                "SELECT player1_id AS pid FROM games WHERE status = 'finished' "
                "UNION ALL SELECT player2_id AS pid FROM games WHERE status = 'finished'"
                ") GROUP BY pid"
            )
        }
        buckets = {}
        for row in self._player_finished_games(pid):
            opponent = row["player2_id"] if row["player1_id"] == pid else row["player1_id"]
            level = opponent_level(counts.get(opponent, 0))
            wins, total = buckets.get(level, (0, 0))
            buckets[level] = (wins + (row["winner_id"] == pid), total + 1)
        return {
            level: buckets[level][0] / buckets[level][1]
            for level in OPPONENT_LEVEL_ORDER
            if level in buckets
        }

    # ----- behaviour analysis --------------------------------------------

    def get_opening_heatmap(self, game_type="gomoku"):
        """Count every move played across all recorded games of the given type."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ?", (game_type,)
        )
        for row in rows:
            for token in split_move_sequence(row["move_sequence"]):
                pos = parse_coordinate(token.lstrip("!"))
                if pos is not None:
                    r, c = pos
                    grid[r][c] += 1
        return grid

    def mine_sequences(self, min_support=2, max_length=3, game_type="gomoku", opening_length=None):
        """Mine frequent contiguous move sequences (length 2..max_length).

        Support is the number of games containing the sequence. This is a
        contiguous-subsequence approximation of the SPMF sequential pattern
        mining approach. Returns a list of (tuple_of_moves, support).
        """
        support = Counter()
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ?", (game_type,)
        )
        for row in rows:
            tokens = [t.lstrip("!") for t in split_move_sequence(row["move_sequence"])]
            if opening_length is not None:
                tokens = tokens[:opening_length]
            seen = set()
            for n in range(2, max_length + 1):
                for i in range(len(tokens) - n + 1):
                    seen.add(tuple(tokens[i:i + n]))
            support.update(seen)
        patterns = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    # ----- export ---------------------------------------------------------

    def export_analysis_csv(self, file_path, days=7):
        """Export analysis results to CSV with a field description header."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(("activity_ranking", name, count, f"Battles in the last {days} days"))
        for player in self.db_manager.list_players():
            rate = self.get_win_rate(player["player_id"])
            rows.append(("win_rate", player["name"], f"{rate:.4f}", "Overall win rate of the player"))
        grid = self.get_opening_heatmap("gomoku")
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if grid[r][c] > 0:
                    rows.append(
                        ("opening_heatmap", coordinate_name(r, c), grid[r][c],
                         "Number of times this intersection was played")
                    )
        for pattern, count in self.mine_sequences():
            rows.append(
                ("move_pattern", " -> ".join(pattern), count,
                 "Number of games containing this contiguous move sequence")
            )

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# section: analysis category of the record\n")
            fh.write("# key: player name, board coordinate or move pattern\n")
            fh.write("# value: numeric result (count, rate or support)\n")
            fh.write("# description: meaning of the record\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return file_path
