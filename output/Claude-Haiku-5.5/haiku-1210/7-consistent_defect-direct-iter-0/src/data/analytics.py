"""Battle data analytics: activity ranking, win rates, move heatmap, sequence mining and CSV export."""

import csv
import math
import os
import re
import time
from collections import Counter, defaultdict, deque

from data.database import GAME_STATUS_FINISHED

DAY_SECONDS = 24 * 60 * 60
PERIOD_WINDOWS = {"weekly": 7 * DAY_SECONDS, "monthly": 30 * DAY_SECONDS}
OPPONENT_LEVELS = ("high", "medium", "low")
HEAT_SHADES = " .:-=+*#%@"
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
_GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")


def split_moves(sequence):
    """Split a stored move sequence (comma separated tokens) into a list."""
    return [token.strip() for token in (sequence or "").split(",") if token.strip()]


def move_to_cell(game_type, token):
    """Map a move token to a (row, col) cell. Gomoku: the placed cell. Xiangqi: the destination."""
    if game_type == "gomoku":
        match = _GOMOKU_TOKEN.match(token.strip().upper())
        if not match:
            return None
        return int(match.group(2)) - 1, ord(match.group(1)) - ord("A")
    if game_type == "xiangqi":
        token = token.strip()
        if len(token) != 4 or not token.isdigit():
            return None
        return int(token[2]), int(token[3])
    return None


def render_heatmap(grid, row_labels=None, col_labels=None):
    """Render a 2D count grid as an ASCII heatmap with a legend."""
    if not grid or not grid[0]:
        return "(empty)"
    rows = len(grid)
    cols = len(grid[0])
    row_labels = row_labels or [str(i + 1) for i in range(rows)]
    col_labels = col_labels or [chr(65 + i) for i in range(cols)]
    peak = max(max(row) for row in grid)
    levels = len(HEAT_SHADES) - 1
    lines = ["    " + "".join(f"{str(label)[:1]:<2}" for label in col_labels)]
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = grid[r][c]
            if value <= 0 or peak == 0:
                shade = " "
            else:
                index = min(levels, max(1, math.ceil(value * levels / peak)))
                shade = HEAT_SHADES[index]
            cells.append(shade * 2)
        lines.append(f"{str(row_labels[r]):>3} " + "".join(cells))
    lines.append(f"图例: 空白=0次, 字符越密集次数越多, 最大值={peak}")
    lines.append("刻度: " + " ".join(f"'{HEAT_SHADES[i]}'" for i in range(1, levels + 1)))
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes player activity, win rates, opening heatmaps and frequent move patterns."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------ activity
    @staticmethod
    def _sliding_window_count(timestamps, window_seconds, now):
        """Count timestamps inside the window (now - window_seconds, now] with a sliding window."""
        window = deque()
        for ts in sorted(timestamps):
            if ts > now:
                break
            window.append(ts)
            while window and window[0] < now - window_seconds:
                window.popleft()
        while window and window[0] < now - window_seconds:
            window.popleft()
        return len(window)

    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count within the last `days` days)] sorted by count."""
        now = time.time() if now is None else now
        window = days * DAY_SECONDS
        stamps = defaultdict(list)
        for game in self.db_manager.list_games():
            stamps[game["player1_id"]].append(game["start_time"])
            stamps[game["player2_id"]].append(game["start_time"])
        ranking = []
        for player in self.db_manager.list_players():
            count = self._sliding_window_count(stamps.get(player["player_id"], []), window, now)
            ranking.append((player["name"], count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------ win rate
    def _player_games(self, player_id, game_type=None, period=None, now=None):
        if period not in (None, "all") and period not in PERIOD_WINDOWS:
            raise ValueError(f"unsupported period: {period}")
        games = [
            g for g in self.db_manager.list_games(status=GAME_STATUS_FINISHED)
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if game_type:
            games = [g for g in games if g["game_type"] == game_type]
        if period in PERIOD_WINDOWS:
            now = time.time() if now is None else now
            cutoff = now - PERIOD_WINDOWS[period]
            games = [g for g in games if (g["end_time"] or g["start_time"]) >= cutoff]
        return games

    @staticmethod
    def _opponent_of(game, player_id):
        return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]

    def _opponent_level(self, opponent_id):
        rate = self.get_win_rate(opponent_id)
        if rate >= 0.6:
            return "high"
        if rate >= 0.4:
            return "medium"
        return "low"

    def get_win_rate(self, player_id, game_type=None, period=None, opponent_level=None, now=None):
        """Win rate of a player over finished games.

        game_type: None | "gomoku" | "xiangqi".
        period: None/"all" | "weekly" (last 7 days) | "monthly" (last 30 days).
        opponent_level: None | "high" | "medium" | "low" (opponent's overall win rate tier).
        """
        if opponent_level is not None and opponent_level not in OPPONENT_LEVELS:
            raise ValueError(f"unsupported opponent level: {opponent_level}")
        games = self._player_games(player_id, game_type, period, now)
        if opponent_level is not None:
            games = [g for g in games
                     if self._opponent_level(self._opponent_of(g, player_id)) == opponent_level]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_game_count(self, player_id, game_type=None, period=None, now=None):
        return len(self._player_games(player_id, game_type, period, now))

    def get_win_rate_summary(self, now=None):
        rows = []
        for player in self.db_manager.list_players():
            pid = player["player_id"]
            rows.append({
                "player_id": pid,
                "player_name": player["name"],
                "games_total": self.get_game_count(pid, None, None, now),
                "overall": self.get_win_rate(pid, None, None, None, now),
                "gomoku": self.get_win_rate(pid, "gomoku", None, None, now),
                "xiangqi": self.get_win_rate(pid, "xiangqi", None, None, now),
                "weekly": self.get_win_rate(pid, None, "weekly", None, now),
                "monthly": self.get_win_rate(pid, None, "monthly", None, now),
            })
        return rows

    # ------------------------------------------------------------------ heatmap & sequences
    def get_move_heatmap(self, game_type="gomoku"):
        """Count every move played in all games of a type, per board cell."""
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        elif game_type == "xiangqi":
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
        else:
            raise ValueError(f"unsupported game type: {game_type}")
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.list_games():
            if game["game_type"] != game_type:
                continue
            for token in split_moves(game["move_sequence"]):
                cell = move_to_cell(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return grid

    def mine_frequent_sequences(self, game_type="gomoku", length=2, min_support=2, top_n=20):
        """Mine high-frequency contiguous move sequences (SPMF-style support counting).

        Support of a pattern is the number of distinct games containing it.
        Returns [(pattern tuple, support)] sorted by descending support.
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = Counter()
        for game in self.db_manager.list_games():
            if game["game_type"] != game_type:
                continue
            tokens = split_moves(game["move_sequence"])
            patterns = {tuple(tokens[i:i + length]) for i in range(len(tokens) - length + 1)}
            support.update(patterns)
        frequent = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        frequent.sort(key=lambda item: (-item[1], item[0]))
        return frequent[:top_n]

    # ------------------------------------------------------------------ export
    def export_csv(self, path, days=7, game_type="gomoku"):
        """Export analysis results to CSV; every section carries a field description header."""
        sections = []

        ranking = self.get_activity_ranking(days)
        sections.append((
            "ACTIVITY_RANKING",
            f"{days}-day battle frequency ranking (sliding window)",
            "rank: 排名; player_name: 玩家名称; battle_count: 窗口内对局次数",
            ["rank", "player_name", "battle_count"],
            [[index, name, count] for index, (name, count) in enumerate(ranking, start=1)],
        ))

        summary = self.get_win_rate_summary()
        sections.append((
            "WIN_RATE",
            "Win rate statistics over finished games",
            "player_name: 玩家名称; games_total: 已结束对局数; win_rate_overall: 总胜率; "
            "win_rate_gomoku: 五子棋胜率; win_rate_xiangqi: 象棋胜率; "
            "win_rate_weekly: 近7日胜率; win_rate_monthly: 近30日胜率",
            ["player_name", "games_total", "win_rate_overall", "win_rate_gomoku",
             "win_rate_xiangqi", "win_rate_weekly", "win_rate_monthly"],
            [[row["player_name"], row["games_total"], round(row["overall"], 4),
              round(row["gomoku"], 4), round(row["xiangqi"], 4), round(row["weekly"], 4),
              round(row["monthly"], 4)] for row in summary],
        ))

        patterns = self.mine_frequent_sequences(game_type, length=2, min_support=2, top_n=50)
        sections.append((
            "FREQUENT_SEQUENCES",
            f"High-frequency consecutive move sequences ({game_type})",
            "pattern: 连续走法序列; support_games: 出现该序列的对局数",
            ["pattern", "support_games"],
            [[" -> ".join(pattern), count] for pattern, count in patterns],
        ))

        grid = self.get_move_heatmap(game_type)
        heat_rows = []
        for r, row in enumerate(grid):
            for c, value in enumerate(row):
                heat_rows.append([r, c, value])
        sections.append((
            "OPENING_HEATMAP",
            f"Move count per board cell ({game_type}); row/col are 0-based indices",
            "row: 行索引(0起); col: 列索引(0起); move_count: 该位置被落子/走到的次数",
            ["row", "col", "move_count"],
            heat_rows,
        ))

        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            for title, description, field_description, header, rows in sections:
                writer.writerow(["#SECTION", title])
                writer.writerow(["#DESCRIPTION", description])
                writer.writerow(["#FIELDS", field_description])
                writer.writerow(header)
                writer.writerows(rows)
                writer.writerow([])
        return path
