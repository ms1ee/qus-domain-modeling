"""Data analysis center: sliding-window activity ranking, win rates, sequence mining, heatmap, CSV export."""
import csv
import time
from collections import Counter, deque

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_position

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ":-=+*#%@"
LEVEL_THRESHOLDS = ((0.6, "advanced"), (0.4, "intermediate"))


class AnalyticsCenter:
    """Computes statistics from the finished battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {int(row["player_id"]): row["name"] for row in rows}

    def _finished_games(self, game_type=None, player_id=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        sql += " ORDER BY start_time, game_id"
        return self.db_manager.fetch_all(sql, params)

    # ----- player activity -----------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days.

        A sliding window over time-ordered participation events is used: events
        older than the window are removed as the window advances.
        """
        if days <= 0:
            return []
        now = time.time() if now is None else float(now)
        window = days * SECONDS_PER_DAY
        rows = self.db_manager.fetch_all(
            "SELECT start_time, player1_id, player2_id FROM games "
            "WHERE start_time <= ? ORDER BY start_time",
            (int(now),),
        )
        events = []
        for row in rows:
            events.append((row["start_time"], row["player1_id"]))
            events.append((row["start_time"], row["player2_id"]))
        events.sort()

        names = self._player_names()
        window_events = deque()
        counts = Counter()
        for ts, pid in events:
            window_events.append((ts, pid))
            counts[pid] += 1
            while window_events and window_events[0][0] < now - window:
                _, old_pid = window_events.popleft()
                counts[old_pid] -= 1
        while window_events and window_events[0][0] < now - window:
            _, old_pid = window_events.popleft()
            counts[old_pid] -= 1

        ranking = []
        for pid, count in counts.items():
            if count > 0:
                ranking.append((names.get(int(pid), f"玩家{pid}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(game_type, player_id)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = {}
        for g in self._finished_games(game_type, player_id):
            key = time.strftime(formats[period], time.localtime(g["start_time"]))
            wins, total = buckets.get(key, (0, 0))
            wins += 1 if g["winner_id"] == player_id else 0
            buckets[key] = (wins, total + 1)
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate}; opponent level is based on the opponent's overall win rate.

        Levels: 'advanced' (>=0.6), 'intermediate' (>=0.4), 'beginner' (<0.4).
        """
        rate_cache = {}
        buckets = {"advanced": [0, 0], "intermediate": [0, 0], "beginner": [0, 0]}
        for g in self._finished_games(game_type, player_id):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            if opponent not in rate_cache:
                rate_cache[opponent] = self.get_win_rate(opponent)
            level = "beginner"
            for threshold, name in LEVEL_THRESHOLDS:
                if rate_cache[opponent] >= threshold:
                    level = name
                    break
            bucket = buckets[level]
            bucket[1] += 1
            if g["winner_id"] == player_id:
                bucket[0] += 1
        return {
            level: wins / total
            for level, (wins, total) in buckets.items()
            if total > 0
        }

    # ----- game behaviour ------------------------------------------------
    def get_opening_heatmap(self, game_type="gomoku", max_moves=None):
        """Count every move played in finished games per board cell (15x15 list of ints)."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for g in self._finished_games(game_type):
            tokens = g["move_sequence"].split()
            if max_moves is not None:
                tokens = tokens[:max_moves]
            for token in tokens:
                pos = parse_gomoku_position(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    @staticmethod
    def render_heatmap(counts):
        """Render a 2D count matrix as an ASCII heatmap string."""
        size = len(counts)
        maximum = max((max(row) for row in counts), default=0)
        lines = ["    " + "".join(f"{COLUMN_LETTERS[c]} " for c in range(size)).rstrip()]
        for r in range(size):
            cells = []
            for c in range(size):
                value = counts[r][c]
                if value == 0:
                    cells.append(". ")
                else:
                    idx = min(len(HEAT_LEVELS) - 1, int(value * len(HEAT_LEVELS) / (maximum + 1)))
                    cells.append(HEAT_LEVELS[idx] + " ")
            lines.append(f"{r + 1:>3} " + "".join(cells).rstrip())
        lines.append("图例: '.' 无落子, ':-=+*#%@' 落子次数由少到多")
        return "\n".join(lines)

    def get_high_frequency_sequences(self, game_type="gomoku", length=2, min_support=2, max_moves=10):
        """Mine frequent contiguous move sequences in the opening of each game.

        Returns a list of (tuple_of_moves, support) sorted by support descending,
        where support is the number of games containing the sequence.
        """
        if length <= 0:
            return []
        support = Counter()
        for g in self._finished_games(game_type):
            tokens = g["move_sequence"].split()[:max_moves]
            seen = set()
            for i in range(len(tokens) - length + 1):
                seen.add(tuple(tokens[i:i + length]))
            support.update(seen)
        result = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ----- export --------------------------------------------------------
    def export_csv(self, file_path, days=7):
        """Export activity ranking, win rates and opening heatmap to a CSV file."""
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)

            writer.writerow(["# SECTION", f"Activity ranking (last {days} days, sliding window)"])
            writer.writerow(["# FIELD", "player_name", "Display name of the player"])
            writer.writerow(["# FIELD", "battle_count", "Number of battles in the window"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# SECTION", "Win rates by player and game type"])
            writer.writerow(["# FIELD", "player_id", "Unique player ID"])
            writer.writerow(["# FIELD", "game_type", "all / gomoku / xiangqi"])
            writer.writerow(["# FIELD", "total_battles", "Finished battles"])
            writer.writerow(["# FIELD", "wins", "Battles won"])
            writer.writerow(["# FIELD", "win_rate", "wins divided by total_battles"])
            writer.writerow(["player_id", "player_name", "game_type", "total_battles", "wins", "win_rate"])
            for pid in sorted(names):
                for label, gtype in (("all", None), ("gomoku", "gomoku"), ("xiangqi", "xiangqi")):
                    games = self._finished_games(gtype, pid)
                    wins = sum(1 for g in games if g["winner_id"] == pid)
                    rate = wins / len(games) if games else 0.0
                    writer.writerow([pid, names[pid], label, len(games), wins, f"{rate:.4f}"])
            writer.writerow([])

            writer.writerow(["# SECTION", "Gomoku opening heatmap (move counts per cell)"])
            writer.writerow(["# FIELD", "position", "Board coordinate, e.g. H8"])
            writer.writerow(["# FIELD", "move_count", "Times this cell was played in finished games"])
            writer.writerow(["position", "move_count"])
            grid = self.get_opening_heatmap("gomoku")
            for r in range(BOARD_SIZE):
                for c in range(BOARD_SIZE):
                    if grid[r][c] > 0:
                        writer.writerow([f"{COLUMN_LETTERS[c]}{r + 1}", grid[r][c]])
        return file_path
