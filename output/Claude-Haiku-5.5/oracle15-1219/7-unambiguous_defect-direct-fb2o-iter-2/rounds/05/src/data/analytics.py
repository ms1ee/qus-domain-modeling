"""Data analysis center: activity ranking, win rates, opening heatmap,
sequence pattern mining and CSV export."""

import csv
import os
import re
import time
from collections import Counter, defaultdict, deque

SECONDS_PER_DAY = 86400
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"
HEAT_LEVELS = " .:-=+*#%@"
_GOMOKU_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_RE = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")


def _as_player_id(value):
    """Accept either a player ID or a Player-like object."""
    return getattr(value, "player_id", value)


class AnalyticsCenter:
    """Read-only analytics over the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _games_for(self, player_id, game_type=None):
        """All battles the player took part in (optionally of one game type)."""
        pid = _as_player_id(player_id)
        sql = ("SELECT game_id, game_type, player1_id, player2_id, winner_id, status, start_time "
               "FROM games WHERE (player1_id = ? OR player2_id = ?)")
        params = [pid, pid]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db.fetch_all(sql, tuple(params))

    def _all_games(self, game_type=None):
        sql = ("SELECT game_id, game_type, player1_id, player2_id, winner_id, status, "
               "start_time, move_sequence FROM games")
        params = ()
        if game_type:
            sql += " WHERE game_type = ?"
            params = (game_type,)
        return self.db.fetch_all(sql, params)

    @staticmethod
    def _parse_destination(game_type, token):
        """Return the destination square (row, col) of a stored move token, or None."""
        if game_type == "gomoku":
            match = _GOMOKU_RE.match(token)
            if not match:
                return None
            col = GOMOKU_COLUMNS.index(match.group(1).upper())
            row = int(match.group(2)) - 1
            if 0 <= row < 15:
                return (row, col)
            return None
        match = _XIANGQI_RE.match(token)
        if not match:
            return None
        col = XIANGQI_COLUMNS.index(match.group(3).lower())
        row = int(match.group(4))
        if 0 <= row < 10:
            return (row, col)
        return None

    # ----- activity -----
    def get_activity_ranking(self, days):
        """Battle frequency ranking over a sliding window of `days` days.

        The window ends at the most recent battle recorded (or the current time
        when no battle exists) and spans `days` days. Battles are processed in
        start-time order; a deque holds the battles inside the window and expired
        battles are evicted from the left.
        """
        days = max(1, int(days))
        rows = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games ORDER BY start_time"
        )
        if rows:
            anchor = max(row["start_time"] for row in rows)
        else:
            anchor = time.time()
        cutoff = anchor - days * SECONDS_PER_DAY

        window = deque()
        counts = Counter()

        def evict():
            while window and window[0][0] < cutoff:
                _, p1, p2 = window.popleft()
                counts[p1] -= 1
                counts[p2] -= 1

        for row in rows:
            if row["start_time"] < cutoff:
                continue
            window.append((row["start_time"], row["player1_id"], row["player2_id"]))
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
            evict()
        evict()

        names = self._player_names()
        entries = [(pid, count) for pid, count in counts.items() if count > 0]
        entries.sort(key=lambda item: (-item[1], item[0]))
        return [(names.get(pid, f"Player#{pid}"), count) for pid, count in entries]

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        pid = _as_player_id(player_id)
        games = self._games_for(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_label: win_rate}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _as_player_id(player_id)
        pattern = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games_for(pid, game_type):
            label = time.strftime(pattern, time.localtime(game["start_time"]))
            buckets[label][0] += 1
            if game["winner_id"] == pid:
                buckets[label][1] += 1
        return {label: wins / total for label, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate}. Opponent level is based on the opponent's overall
        win rate: high (>=0.6), medium (>=0.4), low (<0.4)."""
        pid = _as_player_id(player_id)
        buckets = {"high": [0, 0], "medium": [0, 0], "low": [0, 0]}
        cache = {}
        for game in self._games_for(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            if opponent not in cache:
                cache[opponent] = self.get_win_rate(opponent)
            rate = cache[opponent]
            if rate >= 0.6:
                level = "high"
            elif rate >= 0.4:
                level = "medium"
            else:
                level = "low"
            buckets[level][0] += 1
            if game["winner_id"] == pid:
                buckets[level][1] += 1
        return {level: (wins / total if total else 0.0)
                for level, (total, wins) in buckets.items()}

    # ----- behaviour analysis -----
    def get_opening_heatmap(self, game_type="gomoku", opening_moves=5):
        """Count how often each square is reached within the first `opening_moves` moves."""
        rows, cols = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for game in self._all_games(game_type):
            for token in (game["move_sequence"] or "").split()[:opening_moves]:
                position = self._parse_destination(game_type, token)
                if position is not None:
                    counts[position[0]][position[1]] += 1
        return counts

    def render_heatmap(self, game_type, counts):
        """Render an ASCII heatmap: denser characters mean more frequent openings."""
        rows = len(counts)
        cols = len(counts[0]) if rows else 0
        peak = max((max(row) for row in counts), default=0)
        if game_type == "gomoku":
            column_labels = GOMOKU_COLUMNS
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            column_labels = XIANGQI_COLUMNS
            row_labels = [str(r) for r in range(rows)]
        lines = ["Opening Heatmap (' ' = none, '@' = most frequent)"]
        lines.append("    " + "".join(f"{label} " for label in column_labels[:cols]))
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    char = HEAT_LEVELS[0]
                else:
                    index = max(1, round(value / peak * (len(HEAT_LEVELS) - 1)))
                    char = HEAT_LEVELS[index]
                cells.append(char * 2)
            lines.append(f"{row_labels[r]:>3} " + "".join(cells))
        return "\n".join(lines)

    def mine_sequence_patterns(self, game_type="gomoku", min_support=2, max_length=3,
                               top_k=10, opening_moves=10):
        """Simplified SPMF-style frequent sequence mining.

        Enumerates contiguous move subsequences of length 2..max_length in the
        opening phase of every battle and counts in how many battles each
        pattern occurs (support). Returns [(pattern_tuple, support)].
        """
        support = Counter()
        for game in self._all_games(game_type):
            moves = (game["move_sequence"] or "").split()[:opening_moves]
            found = set()
            for length in range(2, max_length + 1):
                for start in range(len(moves) - length + 1):
                    found.add(tuple(moves[start:start + length]))
            support.update(found)
        frequent = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        frequent.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return frequent[:top_k]

    # ----- export -----
    def _write_csv(self, path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            for line in description:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_activity_ranking_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            path,
            [
                "Activity ranking based on a sliding-window battle frequency (RFM Frequency).",
                "Field rank: ranking position, 1 = most active.",
                "Field player_name: name of the player.",
                f"Field battle_count: battles started within the last {days} day(s).",
            ],
            ["rank", "player_name", "battle_count"],
            rows,
        )

    def export_win_rate_csv(self, path):
        rows = []
        for pid, name in sorted(self._player_names().items()):
            for game_type in (None, "gomoku", "xiangqi"):
                games = self._games_for(pid, game_type)
                wins = sum(1 for game in games if game["winner_id"] == pid)
                rate = wins / len(games) if games else 0.0
                rows.append((pid, name, game_type or "all", len(games), wins, f"{rate:.4f}"))
        return self._write_csv(
            path,
            [
                "Win rate statistics per player and game type.",
                "Field player_id: unique player identifier.",
                "Field player_name: name of the player.",
                "Field game_type: gomoku, xiangqi or all.",
                "Field battles: number of battles the player took part in.",
                "Field wins: number of battles won.",
                "Field win_rate: wins divided by battles (0-1).",
            ],
            ["player_id", "player_name", "game_type", "battles", "wins", "win_rate"],
            rows,
        )

    def export_patterns_csv(self, path, game_type="gomoku"):
        patterns = self.mine_sequence_patterns(game_type=game_type, top_k=50)
        rows = [(index, " -> ".join(pattern), support)
                for index, (pattern, support) in enumerate(patterns, 1)]
        return self._write_csv(
            path,
            [
                f"High-frequency opening move sequences for {game_type}.",
                "Field rank: ranking position of the pattern.",
                "Field pattern: consecutive moves (opening phase).",
                "Field support: number of battles containing the pattern.",
            ],
            ["rank", "pattern", "support"],
            rows,
        )
