"""Analytics: sliding-window activity ranking, win rates, PrefixSpan-style sequence
mining, ASCII opening heatmaps and CSV export."""
import csv
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
OPENING_MOVE_LIMIT = 6
SHADES = " .:-=+*#%@"
STRONG_THRESHOLD = 0.6
WEAK_THRESHOLD = 0.4
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}


def prefixspan(sequences, min_support=2, max_length=3):
    """Mine frequent sequential patterns (PrefixSpan projected-database method).

    Returns a list of (pattern_tuple, support) where support counts sequences
    containing the pattern as a (not necessarily contiguous) subsequence.
    """
    results = []

    def grow(projected, prefix):
        counts = Counter()
        for seq_idx, pos in projected:
            seen = set()
            for item in sequences[seq_idx][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) >= max_length:
                continue
            next_projected = []
            for seq_idx, pos in projected:
                seq = sequences[seq_idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        next_projected.append((seq_idx, j + 1))
                        break
            grow(next_projected, pattern)

    grow([(i, 0) for i in range(len(sequences))], ())
    return results


def _destination_square(game_type, coord):
    """Return (row, col) of the square a move ends on, or None if unparsable."""
    try:
        if game_type == "gomoku":
            col = ord(coord[0].upper()) - ord("A")
            row = int(coord[1:]) - 1
        else:
            col = ord(coord[2]) - ord("a")
            row = int(coord[3])
    except (ValueError, IndexError, TypeError):
        return None
    return row, col


def _period_key(ts, period_type):
    dt = datetime.fromtimestamp(ts)
    if period_type == "weekly":
        year, week, _ = dt.isocalendar()
        return f"{year}-W{week:02d}"
    return dt.strftime("%Y-%m")


def render_heatmap(game_type, counts):
    rows = len(counts)
    cols = len(counts[0])
    peak = max(max(line) for line in counts)
    if game_type == "gomoku":
        col_labels = [chr(ord("A") + c) for c in range(cols)]
        row_order = list(range(rows - 1, -1, -1))
        row_label = lambda r: str(r + 1)  # noqa: E731
    else:
        col_labels = [chr(ord("a") + c) for c in range(cols)]
        row_order = list(range(rows))
        row_label = lambda r: str(r)  # noqa: E731

    def shade(value):
        if peak == 0 or value == 0:
            return SHADES[0]
        idx = 1 + round(value / peak * (len(SHADES) - 2))
        return SHADES[min(idx, len(SHADES) - 1)]

    lines = [f"Opening Heatmap ({game_type}, first {OPENING_MOVE_LIMIT} moves per battle, peak={peak})"]
    lines.append("   " + " ".join(col_labels))
    for r in row_order:
        lines.append(f"{row_label(r):>2} " + " ".join(shade(v) for v in counts[r]))
    lines.append(f"Legend: '{SHADES[0]}'=0 ... '{SHADES[-1]}'=peak ({peak} occurrences)")
    return "\n".join(lines)


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _player_names(self):
        return {r["player_id"]: r["name"] for r in self.db.fetch_all("SELECT player_id, name FROM players")}

    def _player_games(self, player_id, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    def _finished_games(self, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    # ------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns [(player name, battle count)]."""
        now = time.time() if now is None else now
        cutoff = now - days * SECONDS_PER_DAY
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id FROM games WHERE start_time >= ?", (cutoff,)
        )
        counts = Counter()
        for r in rows:
            for pid in {r["player1_id"], r["player2_id"]}:
                counts[pid] += 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), n) for pid, n in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="monthly", game_type=None):
        """Returns [(period label, win rate, battle count)] sorted by period."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])  # [games, wins]
        for g in self._player_games(player_id, game_type):
            key = _period_key(g["start_time"], period_type)
            buckets[key][0] += 1
            if g["winner_id"] == player_id:
                buckets[key][1] += 1
        return [(k, wins / games, games) for k, (games, wins) in sorted(buckets.items())]

    def opponent_level(self, opponent_id):
        games = self._player_games(opponent_id)
        if not games:
            return "medium"
        rate = self.get_win_rate(opponent_id)
        if rate >= STRONG_THRESHOLD:
            return "strong"
        if rate <= WEAK_THRESHOLD:
            return "weak"
        return "medium"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: (battle count, win rate)} where level is strong/medium/weak."""
        levels = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        for g in self._player_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self.opponent_level(opponent)
            levels[level][0] += 1
            if g["winner_id"] == player_id:
                levels[level][1] += 1
        return {k: (v[0], (v[1] / v[0]) if v[0] else 0.0) for k, v in levels.items()}

    # ------------------------------------------------------------ behaviour
    def mine_move_sequences(self, game_type, min_support=2, max_length=3):
        """Mine frequent opening move sequences. Returns [(sequence string, support)]."""
        sequences = []
        for g in self._finished_games(game_type):
            moves = [m for m in (g["move_sequence"] or "").split(";") if m]
            moves = moves[:OPENING_MOVE_LIMIT]
            if moves:
                sequences.append(moves)
        patterns = prefixspan(sequences, min_support, max_length)
        result = [(";".join(p), s) for p, s in patterns if len(p) >= 2]
        result.sort(key=lambda item: (-item[1], -len(item[0].split(";")), item[0]))
        return result

    def build_opening_heatmap(self, game_type):
        """Returns an ASCII heatmap of destination squares for opening moves."""
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        all_games = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ? ORDER BY start_time, game_id",
            (game_type,),
        )
        for g in all_games:
            moves = [m for m in (g["move_sequence"] or "").split(";") if m][:OPENING_MOVE_LIMIT]
            for coord in moves:
                square = _destination_square(game_type, coord)
                if square and 0 <= square[0] < rows and 0 <= square[1] < cols:
                    counts[square[0]][square[1]] += 1
        return render_heatmap(game_type, counts)

    # ------------------------------------------------------------ export
    def export_analysis_csv(self, file_path, days=7, game_type="gomoku"):
        """Exports activity, win-rate and sequence results to CSV with a description header.
        Returns the number of data rows written."""
        rows = []
        for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
            rows.append(("activity", name, count, f"Battles started in last {days} days (rank {rank})"))
        for pid, name in self._player_names().items():
            games = self._player_games(pid)
            if games:
                rate = self.get_win_rate(pid)
                rows.append(("win_rate", name, f"{rate:.4f}",
                             f"Overall win rate over {len(games)} finished battles"))
        for seq, support in self.mine_move_sequences(game_type):
            rows.append(("sequence", seq, support,
                         f"Number of {game_type} battles whose opening contains this sequence"))
        with open(file_path, "w", encoding="utf-8", newline="") as fh:
            fh.write("# Board Game Battle Analysis Export\n")
            fh.write("# Field descriptions:\n")
            fh.write("#   section: analysis category (activity | win_rate | sequence)\n")
            fh.write("#   key: player name or move sequence\n")
            fh.write("#   value: battle count, win rate (0-1) or support count\n")
            fh.write("#   description: meaning of the value\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
