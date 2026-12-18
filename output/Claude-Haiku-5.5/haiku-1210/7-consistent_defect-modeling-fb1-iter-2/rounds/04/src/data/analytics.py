"""Data analysis center: activity ranking, win rates, opening heatmap,
sequence pattern mining and CSV export."""

import bisect
import collections
import csv
import re
import time

SECONDS_PER_DAY = 86400
HEAT_RAMP = " .:-=+*#%@"
FINISHED_STATUSES = ("finished", "forfeited")
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
MAX_LEVEL = 10

_GOMOKU_RE = re.compile(r"\s*([A-Oa-o])\s*(\d{1,2})\s*")
_XIANGQI_RE = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-,\s]*\s*([a-iA-I])\s*(\d)\s*")


def parse_destination(game_type, notation):
    """Return (row, col) of the square a move places a piece on, or None."""
    if game_type == "gomoku":
        m = _GOMOKU_RE.fullmatch(notation or "")
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        row = int(m.group(2)) - 1
        rows, cols = BOARD_SHAPES["gomoku"]
    elif game_type == "xiangqi":
        m = _XIANGQI_RE.fullmatch(notation or "")
        if not m:
            return None
        col = ord(m.group(3).lower()) - ord("a")
        row = int(m.group(4))
        rows, cols = BOARD_SHAPES["xiangqi"]
    else:
        return None
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games(self, player_id=None, game_type=None):
        clauses = ["status IN ('finished', 'forfeited')"]
        params = []
        if player_id is not None:
            clauses.append("(player1_id = ? OR player2_id = ?)")
            params += [player_id, player_id]
        if game_type is not None:
            clauses.append("game_type = ?")
            params.append(game_type)
        sql = "SELECT * FROM games WHERE " + " AND ".join(clauses) + " ORDER BY start_time"
        return self.db.query(sql, tuple(params))

    def _all_win_counts(self):
        return collections.Counter(
            g["winner_id"] for g in self._finished_games() if g["winner_id"])

    # ---------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7):
        """Sliding-window frequency ranking: list of (player name, battle count)
        over all registered players, for battles that started within the last
        `days` days, most active first (players with zero battles included)."""
        if days <= 0:
            raise ValueError("days must be positive")
        cutoff = time.time() - days * SECONDS_PER_DAY
        names = self._name_map()
        timeline = collections.defaultdict(list)
        for g in self.db.query("SELECT player1_id, player2_id, start_time FROM games"):
            for pid in (g["player1_id"], g["player2_id"]):
                timeline[pid].append(g["start_time"])
        ranking = []
        for pid in set(names) | set(timeline):
            times = timeline.get(pid, [])
            times.sort()
            # Window [cutoff, now]: every timestamp at/after the left edge is inside.
            count = len(times) - bisect.bisect_left(times, cutoff)
            ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rate
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="monthly", game_type=None):
        """Return {period label: win rate}; period_type is 'weekly' or 'monthly'."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period_type == "weekly" else "%Y-%m"
        stats = collections.defaultdict(lambda: [0, 0])
        for g in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            stats[key][1] += 1
            if g["winner_id"] == player_id:
                stats[key][0] += 1
        return {k: w / t for k, (w, t) in sorted(stats.items())}

    def get_player_level(self, player_id):
        """Level derived from career wins: 1 + wins // 3, capped at MAX_LEVEL."""
        wins = self._all_win_counts()[player_id]
        return min(MAX_LEVEL, 1 + wins // 3)

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level: win rate} for the given player."""
        win_counts = self._all_win_counts()
        buckets = collections.defaultdict(lambda: [0, 0])
        for g in self._finished_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = min(MAX_LEVEL, 1 + win_counts[opponent] // 3)
            buckets[level][1] += 1
            if g["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: w / t for lvl, (w, t) in sorted(buckets.items())}

    # ---------------------------------------------------- opening heatmap
    def get_opening_heatmap(self, game_type):
        """Count how often each square is played across all games of a type.
        Returns (rows, cols, grid) where grid[row][col] is the count."""
        if game_type not in BOARD_SHAPES:
            raise ValueError("unknown game type")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        games = self.db.query("SELECT game_id FROM games WHERE game_type = ?", (game_type,))
        for g in games:
            for move in self.db.get_moves(g["game_id"]):
                pos = parse_destination(game_type, move["notation"])
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return rows, cols, grid

    def render_heatmap(self, game_type):
        """ASCII visual heatmap of the opening / move distribution."""
        rows, cols, grid = self.get_opening_heatmap(game_type)
        max_value = max((max(r) for r in grid), default=0)
        if game_type == "gomoku":
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(ord("a") + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]
        lines = [f"Opening Heatmap [{game_type}]  (max count = {max_value})",
                 "Legend: ' ' = 0, '.' low ... '@' = max"]
        lines.append("    " + " ".join(f"{c:>3}" for c in col_labels))
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if max_value == 0 or value == 0:
                    ch = HEAT_RAMP[0]
                else:
                    idx = 1 + (value * (len(HEAT_RAMP) - 2)) // max_value
                    ch = HEAT_RAMP[min(idx, len(HEAT_RAMP) - 1)]
                cells.append(f"{ch * 1}{value:>2}" if value else f"{ch}{'0':>2}")
            lines.append(f"{row_labels[r]:>3} " + " ".join(f"{x:>3}" for x in cells))
        return "\n".join(lines)

    # ------------------------------------------------- sequence mining
    def mine_move_sequences(self, game_type, opening_moves=12, min_support=2, max_length=3):
        """SPMF-style frequent contiguous move-sequence mining over opening moves.
        Returns a list of (sequence, support) sorted by support descending."""
        counter = collections.Counter()
        for g in self.db.query("SELECT game_id FROM games WHERE game_type = ?", (game_type,)):
            notations = [m["notation"] for m in self.db.get_moves(g["game_id"])][:opening_moves]
            seen = set()
            for length in range(2, max_length + 1):
                for i in range(len(notations) - length + 1):
                    seen.add(" -> ".join(notations[i:i + length]))
            counter.update(seen)
        patterns = [(seq, sup) for seq, sup in counter.items() if sup >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns

    # ------------------------------------------------------------ export
    def export_csv(self, file_path, game_type="gomoku"):
        """Export analysis results to CSV with a field description header.
        Returns the written file path."""
        names = self._name_map()
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# Board game battle analysis export\n")
            fh.write(f"# generated_at: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            fh.write("# category: activity_7d | win_rate | sequence_pattern | opening_heatmap\n")
            fh.write("# key: rank/player/sequence/coordinate depending on category\n")
            fh.write("# value: battle count, win rate (0-1), support count, or move count\n")
            fh.write("# description: human readable meaning of the row\n")
            writer = csv.writer(fh)
            writer.writerow(["category", "key", "value", "description"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(7), start=1):
                writer.writerow(["activity_7d", f"rank{rank}:{name}", count,
                                 "Battles started in the last 7 days (sliding window)"])
            for pid, name in names.items():
                if not self._finished_games(pid):
                    continue
                writer.writerow(["win_rate", f"{pid}:{name}", f"{self.get_win_rate(pid):.4f}",
                                 "Overall win rate of the player"])
            for seq, sup in self.mine_move_sequences(game_type):
                writer.writerow(["sequence_pattern", seq, sup,
                                 f"Frequent move sequence in {game_type} openings (support)"])
            rows, cols, grid = self.get_opening_heatmap(game_type)
            for r in range(rows):
                for c in range(cols):
                    if grid[r][c]:
                        writer.writerow(["opening_heatmap", f"{r},{c}", grid[r][c],
                                         "Number of times this square was played"])
        return file_path
