"""Data analysis center: activity ranking, win rates, sequence mining, heatmap, CSV export."""
from __future__ import annotations

import csv
import os
import re
import time
from collections import Counter
from datetime import datetime

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
HEAT_LEVELS = ":-=+*#%@"
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def opponent_level(games_played):
    """Classify an opponent by how many finished battles they have played."""
    if games_played < 5:
        return "新手(<5局)"
    if games_played < 20:
        return "中级(5-19局)"
    return "高手(>=20局)"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers ---------------------------------------------------------
    def _player_names(self):
        return {r["player_id"]: r["name"] for r in self.db.query("SELECT player_id, name FROM players")}

    @staticmethod
    def _name_of(names, player_id):
        return names.get(player_id, f"未知玩家{player_id}")

    def _finished_games(self, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.query(sql, params)

    def _player_finished_games(self, player_id, game_type=None):
        sql = ("SELECT * FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.query(sql, params)

    # ----- activity -------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency per player in the last `days` days (sliding window).

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            return []
        now = int(time.time()) if now is None else int(now)
        lower = now - days * SECONDS_PER_DAY
        events = []
        rows = self.db.query("SELECT start_time, player1_id, player2_id FROM games "
                             "WHERE start_time <= ? ORDER BY start_time", (now,))
        for row in rows:
            events.append((row["start_time"], row["player1_id"]))
            events.append((row["start_time"], row["player2_id"]))
        events.sort()

        counts = Counter()
        left = 0
        # Sliding window: the right edge advances over time-ordered events,
        # the left edge drops events that fall before the window start.
        for right, (timestamp, player_id) in enumerate(events):
            counts[player_id] += 1
            while left <= right and events[left][0] < lower:
                counts[events[left][1]] -= 1
                left += 1

        names = self._player_names()
        ranking = [(self._name_of(names, pid), cnt) for pid, cnt in counts.items() if cnt > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        rows = self._player_finished_games(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="monthly"):
        """Win rate grouped by 'weekly' (%Y-W%W) or 'monthly' (%Y-%m) period."""
        fmt = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = {}
        for row in self._player_finished_games(player_id):
            key = datetime.fromtimestamp(row["start_time"]).strftime(fmt)
            wins, total = stats.get(key, (0, 0))
            stats[key] = (wins + (1 if row["winner_id"] == player_id else 0), total + 1)
        return {key: wins / total for key, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id):
        """Win rate grouped by the opponent's experience level."""
        games_played = Counter()
        for row in self._finished_games():
            games_played[row["player1_id"]] += 1
            games_played[row["player2_id"]] += 1

        stats = {}
        for row in self._player_finished_games(player_id):
            opp = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level(games_played.get(opp, 0))
            wins, total = stats.get(level, (0, 0))
            stats[level] = (wins + (1 if row["winner_id"] == player_id else 0), total + 1)
        return {level: wins / total for level, (wins, total) in stats.items()}

    # ----- behaviour analysis ---------------------------------------------
    def get_frequent_sequences(self, game_type="gomoku", length=3, min_support=2, max_moves=12):
        """Mine frequent contiguous move sequences in the opening of finished games.

        Support is the number of games containing the pattern. Returns a list of
        (tuple_of_moves, support) sorted by support descending.
        """
        support = Counter()
        for game in self._finished_games(game_type):
            tokens = [t for t in game["move_sequence"].split(",") if t][:max_moves]
            seen = set()
            for k in range(2, length + 1):
                for i in range(len(tokens) - k + 1):
                    seen.add(tuple(tokens[i:i + k]))
            support.update(seen)
        result = [(pattern, cnt) for pattern, cnt in support.items() if cnt >= min_support]
        result.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return result

    @staticmethod
    def _token_cell(game_type, token):
        """Return (row, col) of the cell a move token lands on, or None."""
        if game_type == "gomoku":
            m = GOMOKU_TOKEN.match(token)
            if not m:
                return None
            col = ord(m.group(1).upper()) - ord("A")
            row = int(m.group(2)) - 1
            if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                return row, col
            return None
        m = XIANGQI_TOKEN.match(token)
        if not m:
            return None
        col = ord(m.group(3).lower()) - ord("a")
        row = int(m.group(4))
        if 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS:
            return row, col
        return None

    def get_opening_heatmap(self, game_type="gomoku", first_moves=10):
        """Build an ASCII heatmap of how often each cell is used in the opening."""
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        elif game_type == "xiangqi":
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
        else:
            raise ValueError("unknown game type")
        grid = [[0] * cols for _ in range(rows)]
        for game in self._finished_games(game_type):
            tokens = [t for t in game["move_sequence"].split(",") if t][:first_moves]
            for token in tokens:
                cell = self._token_cell(game_type, token)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        return self._render_heatmap(grid, game_type)

    @staticmethod
    def _render_heatmap(grid, game_type):
        rows = len(grid)
        cols = len(grid[0])
        letters = "ABCDEFGHIJKLMNO" if game_type == "gomoku" else "abcdefghi"
        max_val = max((v for row in grid for v in row), default=0)
        lines = [f"Opening heatmap - {GAME_NAMES.get(game_type, game_type)} "
                 f"(first moves, darker = more frequent)"]
        lines.append("    " + " ".join(letters[:cols]))
        for r in range(rows):
            cells = []
            for c in range(cols):
                v = grid[r][c]
                if v == 0:
                    cells.append(".")
                else:
                    idx = min(len(HEAT_LEVELS) - 1, v * len(HEAT_LEVELS) // (max_val + 1))
                    cells.append(HEAT_LEVELS[idx])
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        lines.append(f"Legend: . = 0, '{HEAT_LEVELS[0]}' = low ... '{HEAT_LEVELS[-1]}' = high, max = {max_val}")
        return "\n".join(lines)

    # ----- export ----------------------------------------------------------
    def export_csv(self, file_path, days=7):
        """Export analysis results to CSV with a field description header."""
        rows = []
        for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
            rows.append(["activity_ranking", str(rank), name, str(count),
                         f"Battles in the last {days} days (sliding window frequency)"])

        players = self._player_names()
        for pid, name in sorted(players.items()):
            rows.append(["win_rate", str(pid), name, f"{self.get_win_rate(pid):.4f}",
                         "Wins divided by finished battles (all game types)"])
            for game_type in ("gomoku", "xiangqi"):
                rows.append([f"win_rate_{game_type}", str(pid), name,
                             f"{self.get_win_rate(pid, game_type):.4f}",
                             f"Win rate for {GAME_NAMES[game_type]}"])
            for period in ("weekly", "monthly"):
                for label, rate in self.get_win_rate_by_period(pid, period).items():
                    rows.append([f"win_rate_{period}", str(pid), f"{name}@{label}", f"{rate:.4f}",
                                 f"{period} win rate for the period shown in name"])

        for pattern, support in self.get_frequent_sequences("gomoku"):
            rows.append(["frequent_sequence", "gomoku", ",".join(pattern), str(support),
                         "Number of finished games containing this opening move pattern"])
        for pattern, support in self.get_frequent_sequences("xiangqi"):
            rows.append(["frequent_sequence", "xiangqi", ",".join(pattern), str(support),
                         "Number of finished games containing this opening move pattern"])

        folder = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(folder, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# Field description: section = analysis category; key = rank / player id / "
                     "game type; name = player name, period label or move pattern; value = count, "
                     "win rate (0-1) or support; description = meaning of the value\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "key", "name", "value", "description"])
            writer.writerows(rows)
        return file_path
