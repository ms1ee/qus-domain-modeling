"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and export."""
import csv
import os
import re
import time
from collections import defaultdict, deque

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_SCALE = " .:-=+*#%@"
_GOMOKU_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


def prefixspan(sequences, min_support, max_len):
    """PrefixSpan-style sequential pattern mining.

    Returns a list of (pattern_tuple, support) where support is the number of
    sequences containing the pattern as a (not necessarily contiguous) subsequence.
    """
    results = []

    def grow(prefix, projected):
        if len(prefix) >= max_len:
            return
        candidates = {}
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            first_seen = {}
            for j in range(pos, len(seq)):
                item = seq[j]
                if item not in first_seen:
                    first_seen[item] = j
            for item, j in first_seen.items():
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item in sorted(candidates):
            projection = candidates[item]
            if len(projection) >= min_support:
                new_prefix = prefix + (item,)
                results.append((new_prefix, len(projection)))
                grow(new_prefix, projection)

    grow((), [(i, 0) for i in range(len(sequences))])
    return results


def _parse_gomoku_token(token):
    match = _GOMOKU_RE.match(token)
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
        return row, col
    return None


def _level_of(rate):
    if rate >= 0.6:
        return "strong"
    if rate >= 0.4:
        return "medium"
    return "weak"


def render_heatmap(matrix):
    """Render a count matrix as an ASCII heatmap."""
    size = len(matrix)
    peak = max((max(row) for row in matrix), default=0) or 1
    top = len(HEAT_SCALE) - 1
    lines = ["Opening Heatmap (darker = more frequent, scale: '%s')" % HEAT_SCALE]
    lines.append("   " + " ".join(COLUMN_LETTERS[:size]))
    for r in range(size):
        cells = []
        for c in range(size):
            value = matrix[r][c]
            idx = int(round(value / peak * top)) if value else 0
            cells.append(HEAT_SCALE[idx])
        lines.append("%2d %s" % (r + 1, " ".join(cells)))
    return "\n".join(lines)


def _add_pair(counts, event, delta):
    counts[event["player1_id"]] += delta
    counts[event["player2_id"]] += delta


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity ----------------------------------------------------------
    def _sliding_window_counts(self, end_time, days):
        """Two-pointer sliding window over battle start times ending at end_time."""
        span = days * SECONDS_PER_DAY
        start_bound = end_time - span
        events = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time <= ? ORDER BY start_time ASC",
            (end_time,),
        )
        counts = defaultdict(int)
        window = deque()
        for event in events:
            window.append(event)
            _add_pair(counts, event, 1)
            while window and window[0]["start_time"] < start_bound:
                _add_pair(counts, window.popleft(), -1)
        while window and window[0]["start_time"] < start_bound:
            _add_pair(counts, window.popleft(), -1)
        return counts

    def _activity(self, days, now=None):
        if now is None:
            now = int(time.time())
        names = {r["player_id"]: r["name"]
                 for r in self.db.fetch_all("SELECT player_id, name FROM players")}
        counts = self._sliding_window_counts(now, days)
        rows = [(pid, names.get(pid, "Player#%s" % pid), cnt)
                for pid, cnt in counts.items() if cnt > 0]
        rows.sort(key=lambda x: (-x[2], x[1]))
        return rows

    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for the last `days` days, most active first."""
        return [(name, cnt) for _, name, cnt in self._activity(days, now)]

    # ----- win rates ---------------------------------------------------------
    def _finished_games(self, player_id, game_type=None):
        sql = ("SELECT * FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.fetch_all(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for g in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            buckets[key][1] += 1
            if g["winner_id"] == player_id:
                buckets[key][0] += 1
        return {k: (w / t if t else 0.0) for k, (w, t) in sorted(buckets.items())}

    def _all_win_rates(self):
        stats = defaultdict(lambda: [0, 0])
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id, winner_id FROM games WHERE status = 'finished'")
        for g in rows:
            for pid in (g["player1_id"], g["player2_id"]):
                stats[pid][1] += 1
                if g["winner_id"] == pid:
                    stats[pid][0] += 1
        return {pid: (w, t) for pid, (w, t) in stats.items()}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate split by opponent level (strong/medium/weak, based on opponent's overall win rate)."""
        overall = self._all_win_rates()
        buckets = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        for g in self._finished_games(player_id, game_type):
            opp = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            w, t = overall.get(opp, (0, 0))
            level = _level_of(w / t if t else 0.0)
            buckets[level][1] += 1
            if g["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: {"games": t, "win_rate": (w / t if t else 0.0)}
                for lvl, (w, t) in buckets.items()}

    # ----- behaviour analysis ------------------------------------------------
    def _move_lists(self, game_type):
        rows = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,))
        return [r["move_sequence"].split() for r in rows]

    def get_opening_sequences(self, game_type="gomoku", opening_moves=10, min_support=2, max_len=3):
        """Mine frequent opening move patterns. Returns [(pattern tuple, support)]."""
        sequences = [seq[:opening_moves] for seq in self._move_lists(game_type)]
        sequences = [s for s in sequences if s]
        if not sequences:
            return []
        patterns = prefixspan(sequences, min_support, max_len)
        patterns.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
        return patterns

    def get_opening_matrix(self, game_type="gomoku", opening_moves=5, size=BOARD_SIZE):
        matrix = [[0] * size for _ in range(size)]
        for seq in self._move_lists(game_type):
            for token in seq[:opening_moves]:
                pos = _parse_gomoku_token(token)
                if pos is not None:
                    matrix[pos[0]][pos[1]] += 1
        return matrix

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=5, size=BOARD_SIZE):
        return render_heatmap(self.get_opening_matrix(game_type, opening_moves, size))

    # ----- export ------------------------------------------------------------
    def export_csv(self, file_path, days=7):
        """Export activity ranking and win rates to CSV with a field description header."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        activity = self._activity(days)
        overall = self._all_win_rates()
        names = {r["player_id"]: r["name"]
                 for r in self.db.fetch_all("SELECT player_id, name FROM players")}
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# Field descriptions:"])
            writer.writerow(["# section: activity_ranking = %d-day sliding window battle frequency; "
                             "win_rate = overall win rate of finished battles" % days])
            writer.writerow(["# rank: position in ranking; player_name: player name; "
                             "recent_battles: battles in window; total_finished: finished battles; "
                             "win_rate: wins / finished battles; description: meaning of the row"])
            writer.writerow(["section", "rank", "player_name", "recent_battles",
                             "total_finished", "win_rate", "description"])
            for idx, (pid, name, cnt) in enumerate(activity, 1):
                wins, total = overall.get(pid, (0, 0))
                writer.writerow(["activity_ranking", idx, name, cnt, total,
                                 "%.4f" % (wins / total if total else 0.0),
                                 "battles in last %d days" % days])
            for pid in sorted(overall, key=lambda p: names.get(p, "")):
                wins, total = overall[pid]
                writer.writerow(["win_rate", "", names.get(pid, "Player#%s" % pid), "",
                                 total, "%.4f" % (wins / total if total else 0.0),
                                 "overall win rate"])
        return file_path
