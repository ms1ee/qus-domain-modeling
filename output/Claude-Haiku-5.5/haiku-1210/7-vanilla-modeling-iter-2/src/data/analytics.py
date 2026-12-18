"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import time
from collections import Counter, defaultdict, deque

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_position
from game.xiangqi import COL_LETTERS, COLS, ROWS, parse_move

SECONDS_PER_DAY = 86400
HEAT_CHARS = " .:-=+*#%@"


class AnalyticsCenter:
    """Read-only analytics over the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _games(self, game_type=None, player_id=None, finished_only=True):
        sql = ("SELECT game_id, game_type, player1_id, player2_id, start_time, "
               "winner_id, total_moves, move_sequence FROM games WHERE 1=1")
        params = []
        if finished_only:
            sql += " AND status = 'finished'"
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        sql += " ORDER BY game_id"
        return self.db.query(sql, tuple(params))

    def _player_levels(self):
        return {pid: level for pid, level in self.db.query("SELECT player_id, level FROM players")}

    @staticmethod
    def sliding_window_count(sorted_times, window_start, window_end):
        """Count timestamps inside [window_start, window_end] using a monotone sliding window."""
        window = deque()
        for t in sorted_times:
            if t > window_end:
                break
            window.append(t)
            while window and window[0] < window_start:
                window.popleft()
        return len(window)

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] ordered by frequency in the last `days` days."""
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        times = defaultdict(list)
        for p1, p2, start_time in self.db.query(
                "SELECT player1_id, player2_id, start_time FROM games ORDER BY start_time"):
            times[p1].append(start_time)
            times[p2].append(start_time)
        ranking = []
        for player_id, name in self.db.query(
                "SELECT player_id, name FROM players ORDER BY player_id"):
            count = self.sliding_window_count(times.get(player_id, []), window_start, now)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._games(game_type, player_id)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g[5] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="monthly", game_type=None):
        """Return {period_key: win_rate}; period_type is 'weekly' or 'monthly'."""
        fmt = "%G-W%V" if period_type == "weekly" else "%Y-%m"
        stats = defaultdict(lambda: [0, 0])
        for g in self._games(game_type, player_id):
            key = time.strftime(fmt, time.localtime(g[4]))
            stats[key][1] += 1
            if g[5] == player_id:
                stats[key][0] += 1
        return {k: (w / t if t else 0.0) for k, (w, t) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent_level: win_rate}."""
        levels = self._player_levels()
        stats = defaultdict(lambda: [0, 0])
        for g in self._games(game_type, player_id):
            opponent = g[3] if g[2] == player_id else g[2]
            level = levels.get(opponent, 1)
            stats[level][1] += 1
            if g[5] == player_id:
                stats[level][0] += 1
        return {k: (w / t if t else 0.0) for k, (w, t) in sorted(stats.items())}

    # ----- sequence mining -----
    def get_sequence_patterns(self, game_type=None, min_support=2, max_length=3,
                              opening_moves=10, top_n=20):
        """Mine frequent contiguous move subsequences in openings.

        Returns [(sequence text, support, length)] where support is the number of
        finished games containing the sequence within the first `opening_moves` moves.
        """
        support = Counter()
        for game in self._games(game_type):
            tokens = game[7].split()[:opening_moves]
            seen = set()
            for length in range(2, max_length + 1):
                for i in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[i:i + length]))
            for pattern in seen:
                support[pattern] += 1
        patterns = [(" ".join(p), cnt, len(p)) for p, cnt in support.items() if cnt >= min_support]
        patterns.sort(key=lambda item: (-item[1], -item[2], item[0]))
        return patterns[:top_n]

    @staticmethod
    def _destination_of(game_type, token):
        if game_type == "xiangqi":
            move = parse_move(token)
            return None if move is None else (move[2], move[3])
        return parse_position(token, BOARD_SIZE)

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Build an ASCII heatmap of opening placements."""
        if game_type == "xiangqi":
            rows, cols, letters = ROWS, COLS, COL_LETTERS
            label_of = lambda r: str(r)
            title = "Chinese Chess"
        else:
            game_type = "gomoku"
            rows, cols, letters = BOARD_SIZE, BOARD_SIZE, COLUMN_LETTERS
            label_of = lambda r: str(r + 1)
            title = "Gomoku"
        counts = [[0] * cols for _ in range(rows)]
        total = 0
        for game in self._games(game_type):
            for token in game[7].split()[:opening_moves]:
                cell = self._destination_of(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
                    total += 1
        peak = max((max(row) for row in counts), default=0)
        lines = ["Opening Heatmap - %s (first %d moves, %d placements)"
                 % (title, opening_moves, total),
                 "    " + " ".join(letters[:cols])]
        for r in range(rows):
            cells = []
            for c in range(cols):
                count = counts[r][c]
                if count == 0 or peak == 0:
                    cells.append(HEAT_CHARS[0])
                else:
                    idx = max(1, round(count / peak * (len(HEAT_CHARS) - 1)))
                    cells.append(HEAT_CHARS[idx])
            lines.append(f"{label_of(r):>3} " + " ".join(cells))
        lines.append("Legend: '%s' = 0 ... '%s' = peak (%d)" % (HEAT_CHARS[0], HEAT_CHARS[-1], peak))
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, game_type=None, days=7):
        rows = []
        for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
            rows.append(("activity_ranking", name, count,
                         f"rank={rank}; battles started in the last {days} days (sliding window)"))
        for player_id, name in self.db.query("SELECT player_id, name FROM players ORDER BY player_id"):
            rate = self.get_win_rate(player_id, game_type)
            rows.append(("win_rate", name, f"{rate:.4f}",
                         "win rate in [0,1] over finished games; game_type=%s" % (game_type or "all")))
        for sequence, support, length in self.get_sequence_patterns(game_type):
            rows.append(("sequence_pattern", sequence, support,
                         f"length={length}; support=number of games containing the opening sequence"))
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# Field description"])
            writer.writerow(["# section: analysis category (activity_ranking / win_rate / sequence_pattern)"])
            writer.writerow(["# key: player name or move sequence"])
            writer.writerow(["# value: battle count / win rate (0-1) / support count"])
            writer.writerow(["# description: explanation of the value"])
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return file_path
