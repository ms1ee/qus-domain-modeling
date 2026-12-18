"""Data analysis center: activity ranking, win rates, opening heatmap, sequence mining, CSV export."""
import re
import time
from collections import Counter
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
GOMOKU_POSITION = re.compile(r"^([A-O])(\d{1,2})$")
HEAT_RAMP = ":-=+*#%@"
OPPONENT_LEVEL_NAMES = ("新手", "进阶", "高手")


def _experience_level(finished_count):
    """Opponent level derived from the number of finished battles."""
    if finished_count >= 20:
        return "高手"
    if finished_count >= 5:
        return "进阶"
    return "新手"


def parse_gomoku_token(token):
    """Convert a move token such as 'H8' into a (row, col) tuple, or None."""
    match = GOMOKU_POSITION.match(token.strip().upper())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1))
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------ helpers
    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY COALESCE(end_time, start_time), game_id"
        return self.db.query(sql, params)

    def _finished_counts(self):
        rows = self.db.query(
            """SELECT pid, COUNT(*) AS cnt FROM (
                 SELECT player1_id AS pid FROM games WHERE status = 'finished'
                 UNION ALL
                 SELECT player2_id AS pid FROM games WHERE status = 'finished'
               ) GROUP BY pid"""
        )
        return {row["pid"]: row["cnt"] for row in rows}

    # ------------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking: list of (player name, battle count)."""
        now = time.time() if now is None else now
        cutoff = int(now - days * SECONDS_PER_DAY)
        rows = self.db.query(
            """SELECT p.name AS name, COUNT(*) AS cnt FROM (
                 SELECT player1_id AS pid, start_time FROM games
                 UNION ALL
                 SELECT player2_id AS pid, start_time FROM games
               ) AS e
               JOIN players p ON p.player_id = e.pid
               WHERE e.start_time >= ?
               GROUP BY p.player_id, p.name
               ORDER BY cnt DESC, p.name ASC""",
            (cutoff,),
        )
        return [(row["name"], row["cnt"]) for row in rows]

    # ------------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return a list of dicts: period, total, wins, win_rate (weekly or monthly buckets)."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pattern = "%G-W%V" if period == "weekly" else "%Y-%m"
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            timestamp = game["end_time"] or game["start_time"]
            key = datetime.fromtimestamp(timestamp).strftime(pattern)
            bucket = buckets.setdefault(key, {"period": key, "total": 0, "wins": 0})
            bucket["total"] += 1
            if game["winner_id"] == player_id:
                bucket["wins"] += 1
        result = []
        for key in sorted(buckets):
            bucket = buckets[key]
            bucket["win_rate"] = bucket["wins"] / bucket["total"] if bucket["total"] else 0.0
            result.append(bucket)
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent experience level (新手/进阶/高手)."""
        counts = self._finished_counts()
        stats = {name: {"level": name, "total": 0, "wins": 0, "win_rate": 0.0}
                 for name in OPPONENT_LEVEL_NAMES}
        for game in self._finished_games(player_id, game_type):
            if game["player1_id"] == player_id:
                opponent = game["player2_id"]
            else:
                opponent = game["player1_id"]
            level = _experience_level(counts.get(opponent, 0))
            stats[level]["total"] += 1
            if game["winner_id"] == player_id:
                stats[level]["wins"] += 1
        for entry in stats.values():
            if entry["total"]:
                entry["win_rate"] = entry["wins"] / entry["total"]
        return [stats[name] for name in OPPONENT_LEVEL_NAMES]

    # ------------------------------------------------------------------ behavior
    def get_opening_heatmap(self, opening_moves=6, game_type="gomoku"):
        """15x15 grid counting how often each point is played within the first N moves."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._finished_games(game_type=game_type):
            for token in game["move_sequence"].split()[:opening_moves]:
                position = parse_gomoku_token(token)
                if position is not None:
                    row, col = position
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """Render a counting grid as an ASCII heatmap string."""
        peak = max(max(row) for row in grid) if grid else 0
        lines = ["Opening Heatmap (first moves of finished Gomoku games)",
                 "   " + " ".join(COLUMN_LETTERS)]
        for index, row in enumerate(grid):
            cells = []
            for value in row:
                if value <= 0:
                    cells.append(".")
                else:
                    level = min(len(HEAT_RAMP) - 1, value * len(HEAT_RAMP) // (peak + 1))
                    cells.append(HEAT_RAMP[level])
            lines.append(f"{index + 1:>2} " + " ".join(cells))
        lines.append(f"Legend: '.' = 0, '{HEAT_RAMP}' = increasing frequency (max {peak})")
        return "\n".join(lines)

    def mine_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=4, opening_moves=10):
        """PrefixSpan-style sequential pattern mining over opening move sequences.

        Returns a list of (pattern tuple, support count) sorted by support then length.
        """
        sequences = []
        for game in self._finished_games(game_type=game_type):
            tokens = game["move_sequence"].split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        results = []
        initial = [(sid, 0) for sid in range(len(sequences))]
        self._prefixspan(sequences, initial, (), min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    def _prefixspan(self, sequences, projections, prefix, min_support, max_length, results):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for sid, start in projections:
            sequence = sequences[sid]
            first_seen = {}
            for index in range(start, len(sequence)):
                item = sequence[index]
                if item not in first_seen:
                    first_seen[item] = index
            for item, index in first_seen.items():
                candidates.setdefault(item, []).append((sid, index + 1))
        for item in sorted(candidates):
            projected = candidates[item]
            support = len(projected)
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            self._prefixspan(sequences, projected, new_prefix, min_support, max_length, results)

    # ------------------------------------------------------------------ export
    def export_csv(self, path, days=7, game_type="gomoku"):
        """Export analysis results to CSV with a field description header. Returns row count."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, count, f"battle count in last {days} days"])
        players = self.db.query("SELECT player_id, name FROM players ORDER BY player_id")
        for player in players:
            rate = self.get_win_rate(player["player_id"])
            rows.append(["win_rate", player["name"], f"{rate:.4f}", "wins / finished games (all types)"])
        for pattern, support in self.mine_frequent_sequences(game_type):
            rows.append(["move_pattern", " ".join(pattern), support, f"{game_type} opening sequence support"])

        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# Field descriptions\n")
            handle.write("# category: analysis type (activity_ranking / win_rate / move_pattern)\n")
            handle.write("# name: player name or move sequence\n")
            handle.write("# value: battle count / win rate (0-1) / support count\n")
            handle.write("# detail: description of the metric and window\n")
            import csv
            writer = csv.writer(handle)
            writer.writerow(["category", "name", "value", "detail"])
            writer.writerows(rows)
        return len(rows)
