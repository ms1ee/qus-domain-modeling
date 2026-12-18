"""Analysis center: activity ranking, win rates, move pattern mining, heatmaps, CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

DAY_SECONDS = 86400
DEFAULT_WINDOW_DAYS = 7
HEAT_SHADES = " .:-=+*#%@"
GAME_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
_GOMOKU_NOTATION = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_NOTATION = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def destination_cell(game_type, token):
    """Return (row, col) of the square a move lands on, or None if unparsable."""
    if game_type == "gomoku":
        match = _GOMOKU_NOTATION.match(token)
        if not match:
            return None
        return int(match.group(2)) - 1, ord(match.group(1).upper()) - ord("A")
    if game_type == "xiangqi":
        match = _XIANGQI_NOTATION.match(token)
        if not match:
            return None
        return int(match.group(4)), ord(match.group(3)) - ord("a")
    return None


def cell_label(game_type, row, col):
    if game_type == "gomoku":
        return f"{chr(ord('A') + col)}{row + 1}"
    return f"{chr(ord('a') + col)}{row}"


def render_heatmap(game_type, counts):
    """Build an ASCII heatmap from a matrix of move counts."""
    rows_n = len(counts)
    cols_n = len(counts[0]) if counts else 0
    max_value = max((max(row) for row in counts), default=0)
    lines = [f"Opening heatmap ({game_type}): moves landing on each square"]
    if game_type == "gomoku":
        header_labels = [chr(ord("A") + c) for c in range(cols_n)]
    else:
        header_labels = [chr(ord("a") + c) for c in range(cols_n)]
    lines.append("    " + "".join(f"{label:<2}" for label in header_labels))
    for r in range(rows_n):
        cells = []
        for c in range(cols_n):
            value = counts[r][c]
            if max_value == 0 or value == 0:
                shade = HEAT_SHADES[0]
            else:
                index = 1 + int((value / max_value) * (len(HEAT_SHADES) - 2))
                shade = HEAT_SHADES[min(index, len(HEAT_SHADES) - 1)]
            cells.append(shade * 2)
        lines.append(f"{r + 1:>3} " + "".join(cells))
    lines.append(f"Legend: ' '=0, '.'=few ... '@'=most (max {max_value})")
    return "\n".join(lines)


def _period_label(timestamp, period):
    moment = datetime.fromtimestamp(timestamp)
    if period == "week":
        iso = moment.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    return moment.strftime("%Y-%m")


def mine_sequences(move_rows, lengths=(2, 3), min_support=2, top_k=10, opening_moves=20):
    """Frequent contiguous move-sequence mining over opening segments.

    move_rows: iterable of move sequence strings (space separated notations).
    Support is the number of games containing the sequence.
    """
    support = Counter()
    for sequence in move_rows:
        tokens = (sequence or "").split()[:opening_moves]
        seen = set()
        for length in lengths:
            for start in range(len(tokens) - length + 1):
                seen.add(" ".join(tokens[start:start + length]))
        support.update(seen)
    patterns = [(seq, count) for seq, count in support.items() if count >= min_support]
    patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
    return patterns[:top_k]


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.last_run_time = None

    def _touch(self):
        self.last_run_time = datetime.now()

    def _names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_player_rows()}

    def _levels(self):
        return {row["player_id"]: row["level"] for row in self.db.list_player_rows()}

    def get_activity_ranking(self, days=DEFAULT_WINDOW_DAYS, now=None):
        """Sliding-window frequency ranking: list of (player name, battle count)."""
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        rows = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time >= ?",
            (window_start,),
        )
        counts = Counter()
        for row in rows:
            if window_start <= row["start_time"] <= now + DAY_SECONDS:
                for player_id in {row["player1_id"], row["player2_id"]}:
                    counts[player_id] += 1
        names = self._names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self._touch()
        return ranking

    def get_win_rate(self, player_id, game_type=None):
        sql = (
            "SELECT winner_id FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db.query(sql, tuple(params))
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, game_type=None, period="week"):
        """Returns list of (period label, player name, win rate)."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db.query(sql, tuple(params))
        stats = defaultdict(lambda: [0, 0])
        for row in rows:
            timestamp = row["end_time"] or row["start_time"]
            label = _period_label(timestamp, period)
            for player_id in {row["player1_id"], row["player2_id"]}:
                entry = stats[(label, player_id)]
                entry[0] += 1
                if row["winner_id"] == player_id:
                    entry[1] += 1
        names = self._names()
        result = []
        for (label, player_id), (games, wins) in sorted(stats.items()):
            result.append((label, names.get(player_id, player_id), wins / games))
        self._touch()
        return result

    def get_win_rate_by_opponent_level(self, player_id, level, game_type=None):
        sql = (
            "SELECT * FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db.query(sql, tuple(params))
        levels = self._levels()
        matched = 0
        wins = 0
        for row in rows:
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            if levels.get(opponent) == level:
                matched += 1
                if row["winner_id"] == player_id:
                    wins += 1
        return wins / matched if matched else 0.0

    def get_opening_heatmap(self, game_type):
        if game_type not in GAME_DIMENSIONS:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        rows_n, cols_n = GAME_DIMENSIONS[game_type]
        counts = [[0] * cols_n for _ in range(rows_n)]
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ?", (game_type,)
        )
        total = 0
        for row in rows:
            for token in (row["move_sequence"] or "").split():
                cell = destination_cell(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows_n and 0 <= c < cols_n:
                    counts[r][c] += 1
                    total += 1
        self._touch()
        return {
            "game_type": game_type,
            "cell_counts": counts,
            "total_moves": total,
            "ascii_rendering": render_heatmap(game_type, counts),
        }

    def mine_move_patterns(self, game_type=None, min_support=2, top_k=10):
        sql = "SELECT move_sequence FROM games"
        params = ()
        if game_type is not None:
            sql += " WHERE game_type = ?"
            params = (game_type,)
        rows = self.db.query(sql, params)
        self._touch()
        return mine_sequences(
            (row["move_sequence"] for row in rows), min_support=min_support, top_k=top_k
        )

    def export_csv(self, file_path, days=DEFAULT_WINDOW_DAYS, game_type=None):
        """Export analysis results to CSV. Returns CSV export metadata."""
        header = ("section", "item", "value", "field_description")
        rows = [header]
        for name, count in self.get_activity_ranking(days):
            rows.append(("activity_ranking", name, count,
                         f"battle count in the last {days} days"))
        for player_id, name in self._names().items():
            rate = self.get_win_rate(player_id, game_type)
            rows.append(("win_rate", name, f"{rate:.4f}",
                         "fraction of finished battles won (0-1)"))
        for sequence, support in self.mine_move_patterns(game_type):
            rows.append(("move_pattern", sequence, support,
                         "number of games containing this move sequence"))
        game_types = [game_type] if game_type else list(GAME_DIMENSIONS)
        for gt in game_types:
            heatmap = self.get_opening_heatmap(gt)
            for r, line in enumerate(heatmap["cell_counts"]):
                for c, value in enumerate(line):
                    if value:
                        rows.append(("opening_heatmap", f"{gt}:{cell_label(gt, r, c)}", value,
                                     "number of moves landing on this square"))
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows(rows)
        exported_at = time.time()
        self._touch()
        description = ("section=analysis category; item=player/pattern/square; "
                       "value=metric; field_description=meaning of the row")
        return {
            "filePath": os.path.abspath(file_path),
            "headerDescription": description,
            "exportedAt": exported_at,
        }
