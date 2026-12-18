"""Data analysis center: activity ranking, win rates, opening mining and export."""

import collections
import csv
import re
import time

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_CHARS = ".:-=+*#%@"  # index 0 = no move, higher index = more moves
_POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def _parse_gomoku_move(text):
    match = _POSITION_PATTERN.match(text.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def prefixspan(sequences, min_support=2, max_length=3):
    """PrefixSpan-style sequential pattern mining.

    Returns a list of (pattern_tuple, support) sorted by support descending.
    Support counts the number of sequences that contain the pattern as an
    ordered (not necessarily contiguous) subsequence.
    """
    seqs = [list(s) for s in sequences]
    patterns = {}

    def grow(prefix, projections):
        if len(prefix) >= max_length:
            return
        counts = collections.Counter()
        for si, pos in projections:
            seen = set()
            seq = seqs[si]
            for j in range(pos, len(seq)):
                item = seq[j]
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_projections = []
            for si, pos in projections:
                seq = seqs[si]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projections.append((si, j + 1))
                        break
            pattern = prefix + (item,)
            patterns[pattern] = support
            grow(pattern, new_projections)

    grow((), [(i, 0) for i in range(len(seqs))])
    return sorted(patterns.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    OPPONENT_LEVELS = (
        ("beginner", 0, 5),
        ("intermediate", 5, 20),
        ("advanced", 20, float("inf")),
    )

    def __init__(self, db_manager):
        self.db = db_manager

    # ---------------- helpers ----------------
    def _player_names(self):
        rows = self.db.query("SELECT player_id, name FROM players")
        return {r["player_id"]: r["name"] for r in rows}

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params += [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db.query(sql, params)

    @staticmethod
    def _evict(events, counts, threshold):
        while events and events[0][0] < threshold:
            _, p1, p2 = events.popleft()
            counts[p1] -= 1
            counts[p2] -= 1

    def _battle_counts(self):
        counts = collections.Counter()
        for r in self.db.query("SELECT player1_id, player2_id FROM games"):
            counts[r["player1_id"]] += 1
            counts[r["player2_id"]] += 1
        return counts

    def _level_of(self, battle_count):
        for name, low, high in self.OPPONENT_LEVELS:
            if low <= battle_count < high:
                return name
        return "advanced"

    # ---------------- activity ----------------
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for battles within the last `days` days.

        Uses a sliding time window over battles ordered by start time.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY
        rows = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time <= ? ORDER BY start_time",
            (now,),
        )
        counts = collections.Counter()
        events = collections.deque()
        for row in rows:
            t = row["start_time"]
            events.append((t, row["player1_id"], row["player2_id"]))
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
            self._evict(events, counts, t - window)
        self._evict(events, counts, now - window)

        names = self._player_names()
        result = [(name, max(0, counts.get(pid, 0))) for pid, name in names.items()]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ---------------- win rates ----------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_game_type(self, player_id):
        return {gt: self.get_win_rate(player_id, gt) for gt in ("gomoku", "xiangqi")}

    def get_win_rate_by_period(self, player_id, period="month", game_type=None):
        """period: 'week' (ISO week) or 'month'. Returns {period_key: win_rate}."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        fmt = "%G-W%V" if period == "week" else "%Y-%m"
        wins = collections.Counter()
        totals = collections.Counter()
        for g in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            totals[key] += 1
            if g["winner_id"] == player_id:
                wins[key] += 1
        return {k: wins[k] / totals[k] for k in sorted(totals)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Opponent level is based on the opponent's total battle count.

        Levels: beginner (<5 battles), intermediate (5-19), advanced (>=20).
        Returns {level_name: win_rate}.
        """
        battle_counts = self._battle_counts()
        wins = collections.Counter()
        totals = collections.Counter()
        for g in self._finished_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self._level_of(battle_counts[opponent])
            totals[level] += 1
            if g["winner_id"] == player_id:
                wins[level] += 1
        return {lvl: wins[lvl] / totals[lvl] for lvl in totals}

    # ---------------- opening analysis ----------------
    def get_opening_sequences(self, game_type="gomoku", opening_length=10):
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence != ''",
            (game_type,),
        )
        return [r["move_sequence"].split()[:opening_length] for r in rows]

    def get_opening_heatmap(self, game_type="gomoku", opening_length=10):
        """Return a 15x15 matrix of how often each cell was played in openings."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for seq in self.get_opening_sequences(game_type, opening_length):
            for text in seq:
                pos = _parse_gomoku_move(text)
                if pos:
                    counts[pos[0]][pos[1]] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        """Render the heatmap matrix as ASCII art."""
        max_value = max((max(row) for row in counts), default=0)
        levels = len(HEAT_CHARS) - 1
        lines = ["Opening Heatmap (move frequency)"]
        lines.append("   " + "".join(c + " " for c in COLUMN_LETTERS).rstrip())
        for r, row in enumerate(counts):
            cells = []
            for v in row:
                if v == 0 or max_value == 0:
                    idx = 0
                else:
                    idx = 1 + int((v * (levels - 1)) / max_value)
                    idx = min(idx, levels)
                cells.append(HEAT_CHARS[idx] + " ")
            lines.append(f"{r + 1:>2} " + "".join(cells).rstrip())
        lines.append(f"Legend: '{HEAT_CHARS[0]}'=0 ... '{HEAT_CHARS[-1]}'=max({max_value})")
        return "\n".join(lines)

    def mine_frequent_openings(self, game_type="gomoku", opening_length=10,
                               min_support=2, max_length=3):
        sequences = self.get_opening_sequences(game_type, opening_length)
        return prefixspan(sequences, min_support=min_support, max_length=max_length)

    # ---------------- export ----------------
    def export_csv(self, path, days=7, game_type="gomoku"):
        """Export analysis results to CSV. Returns the written path."""
        rows = [
            ["# field description",
             "section=analysis category; item=analysed object; value=statistic; description=meaning"],
            ["section", "item", "value", "description"],
        ]
        for name, count in self.get_activity_ranking(days):
            rows.append(["activity_ranking", name, count,
                         f"battles in the last {days} days (sliding window)"])
        for pid, name in self._player_names().items():
            rows.append(["win_rate", name, f"{self.get_win_rate(pid):.4f}",
                         "overall win rate = wins / finished battles"])
            for gt, rate in self.get_win_rate_by_game_type(pid).items():
                rows.append([f"win_rate_{gt}", name, f"{rate:.4f}",
                             f"win rate in {gt} battles"])
        for pattern, support in self.mine_frequent_openings(game_type):
            rows.append(["frequent_opening", " -> ".join(pattern), support,
                         "number of games where this ordered move pattern appears in the opening"])
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerows(rows)
        return path
