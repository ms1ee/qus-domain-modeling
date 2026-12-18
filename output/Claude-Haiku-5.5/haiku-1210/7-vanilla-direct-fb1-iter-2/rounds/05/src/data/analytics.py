"""Data analysis center: activity ranking, win rates, opening mining and export."""
import csv
import os
import re
import time

GOMOKU_SIZE = 15
SECONDS_PER_DAY = 86400
HEAT_CHARS = " .:-=+*#%@"
_COORD_RE = re.compile(r"^([A-O])(\d{1,2})$")

FIELD_DESCRIPTIONS = [
    "metric: analysis category (activity_ranking / win_rate / opening_pattern)",
    "key: player name for ranking and win rate, or the move pattern for openings",
    "value: battle count (activity), win rate in 0-1 (win_rate), or support count (openings)",
    "description: explanation of the metric",
]


def opponent_level(finished_games):
    """Classify an opponent by the number of finished games they have played."""
    if finished_games < 5:
        return "新手"
    if finished_games < 20:
        return "进阶"
    return "高手"


def _first_match_end(sequence, prefix):
    """Index just after the greedy earliest match of prefix as a subsequence, or None."""
    index = 0
    for item in prefix:
        try:
            found = sequence.index(item, index)
        except ValueError:
            return None
        index = found + 1
    return index


def mine_sequential_patterns(sequences, min_support=2, max_length=3):
    """PrefixSpan-style sequential pattern mining.

    Returns a list of (pattern_tuple, support) sorted by support, then length.
    """
    results = []

    def grow(prefix):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for seq in sequences:
            pos = _first_match_end(seq, prefix)
            if pos is None:
                continue
            seen = set()
            for item in seq[pos:]:
                if item not in seen:
                    seen.add(item)
                    candidates[item] = candidates.get(item, 0) + 1
        for item, support in candidates.items():
            if support >= min_support:
                pattern = prefix + (item,)
                results.append((pattern, support))
                grow(pattern)

    grow(())
    results.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
    return results


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager
        self._finished_cache = {}

    # ----- activity -----
    def get_activity_ranking(self, days, now=None):
        """Sliding-window battle frequency ranking over the last `days` days.

        Only players who took part in at least one battle that started inside
        the window are listed. Returns (player name, battle count) sorted by
        count descending, then name.
        """
        now = time.time() if now is None else now
        window_start = int(now - days * SECONDS_PER_DAY)
        rows = self.db.query(
            "SELECT player1_id, player2_id FROM games WHERE start_time >= ?",
            (window_start,),
        )
        counts = {}
        for row in rows:
            for pid in (row["player1_id"], row["player2_id"]):
                counts[pid] = counts.get(pid, 0) + 1
        names = {r["player_id"]: r["name"] for r in self.db.get_players()}
        ranking = [(names[pid], n) for pid, n in counts.items() if pid in names]
        ranking.sort(key=lambda x: (-x[1], x[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        sql = ("SELECT winner_id FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db.query(sql, params)
        if not rows:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns a sorted list of (period_label, win_rate, games)."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        sql = ("SELECT start_time, winner_id FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        buckets = {}
        for row in self.db.query(sql, params):
            label = time.strftime(fmt, time.localtime(row["start_time"]))
            wins, total = buckets.get(label, (0, 0))
            buckets[label] = (wins + (1 if row["winner_id"] == player_id else 0), total + 1)
        result = [(label, wins / total, total) for label, (wins, total) in buckets.items()]
        result.sort(key=lambda x: x[0])
        return result

    def _finished_count(self, player_id):
        if player_id not in self._finished_cache:
            rows = self.db.query(
                "SELECT COUNT(*) AS n FROM games WHERE status = 'finished' "
                "AND (player1_id = ? OR player2_id = ?)",
                (player_id, player_id),
            )
            self._finished_cache[player_id] = rows[0]["n"]
        return self._finished_cache[player_id]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: (win_rate, games)} grouped by the opponent's experience level."""
        self._finished_cache = {}
        sql = ("SELECT player1_id, player2_id, winner_id FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        buckets = {}
        for row in self.db.query(sql, params):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level(self._finished_count(opponent))
            wins, total = buckets.get(level, (0, 0))
            buckets[level] = (wins + (1 if row["winner_id"] == player_id else 0), total + 1)
        return {lvl: (wins / total, total) for lvl, (wins, total) in buckets.items()}

    # ----- opening behaviour -----
    @staticmethod
    def _parse_coord(label):
        match = _COORD_RE.match(label.strip().upper())
        if not match:
            return None
        col = ord(match.group(1)) - ord("A")
        row = int(match.group(2)) - 1
        if not (0 <= row < GOMOKU_SIZE):
            return None
        return row, col

    def _gomoku_move_lists(self):
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = 'gomoku' "
            "AND move_sequence != '' ORDER BY game_id"
        )
        return [r["move_sequence"].split() for r in rows]

    def get_opening_sequences(self, window=6, min_support=2, max_length=3):
        """Mines frequent opening move sequences from the first `window` moves."""
        sequences = [tuple(moves[:window]) for moves in self._gomoku_move_lists()]
        return mine_sequential_patterns(sequences, min_support, max_length)

    def build_opening_heatmap(self, window=10):
        counts = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for moves in self._gomoku_move_lists():
            for label in moves[:window]:
                pos = self._parse_coord(label)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        return counts

    def render_opening_heatmap(self, window=10):
        counts = self.build_opening_heatmap(window)
        peak = max((max(row) for row in counts), default=0)
        lines = [f"开局热力图（前 {window} 手，五子棋）", "    " +
                 "".join(f"{chr(ord('A') + c)} " for c in range(GOMOKU_SIZE))]
        for r in range(GOMOKU_SIZE):
            cells = []
            for c in range(GOMOKU_SIZE):
                count = counts[r][c]
                if count == 0 or peak == 0:
                    idx = 0
                else:
                    idx = max(1, round(count / peak * (len(HEAT_CHARS) - 1)))
                cells.append(HEAT_CHARS[idx] * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        lines.append(f"图例: 空白=0次  '{HEAT_CHARS[1:]}' 由低到高  '@'=最高频")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, path, days=7, window=6, min_support=2):
        """Exports analysis results to CSV with a field-description header. Returns row count."""
        rows = []
        for name, count in self.get_activity_ranking(days):
            rows.append(("activity_ranking", name, count,
                         f"最近{days}天内参与的对局次数（滑动窗口）"))
        for player in self.db.get_players():
            rate = self.get_win_rate(player["player_id"])
            rows.append(("win_rate", player["name"], f"{rate:.4f}",
                         "所有已结束对局的胜率"))
        for pattern, support in self.get_opening_sequences(window, min_support):
            rows.append(("opening_pattern", " ".join(pattern), support,
                         f"前{window}手中出现的高频开局序列支持数"))
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            for line in FIELD_DESCRIPTIONS:
                f.write(f"# {line}\n")
            writer = csv.writer(f)
            writer.writerow(["metric", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
