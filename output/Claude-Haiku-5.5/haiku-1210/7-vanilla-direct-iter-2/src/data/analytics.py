"""Data analysis center: activity ranking, win rates, sequence mining and exports."""

import csv
import os
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ".:-=+*#%@"
OPENING_MOVE_LIMIT = 6
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
GOMOKU_SQUARE = re.compile(r"([A-Oa-o])(\d{1,2})")
XIANGQI_MOVE = re.compile(r"([a-iA-I])(\d)([a-iA-I])(\d)")
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def opponent_level(win_rate):
    """Map an opponent's overall win rate to a level label."""
    if win_rate >= 0.6:
        return "高手"
    if win_rate >= 0.4:
        return "中等"
    return "新手"


class AnalyticsCenter:
    """Computes statistics from the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _games(self, game_type=None, player_id=None, finished_only=False):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if finished_only:
            sql += " AND end_time IS NOT NULL"
        sql += " ORDER BY start_time, game_id"
        return self.db_manager.fetch_all(sql, tuple(params))

    @staticmethod
    def _parse_squares(game_type, token):
        """Convert one move token into a list of (row, col) board squares."""
        if game_type == "gomoku":
            match = GOMOKU_SQUARE.fullmatch(token)
            if not match:
                return []
            col = ord(match.group(1).upper()) - ord("A")
            number = int(match.group(2))
            if not (0 <= col < GOMOKU_SIZE and 1 <= number <= GOMOKU_SIZE):
                return []
            return [(GOMOKU_SIZE - number, col)]
        match = XIANGQI_MOVE.fullmatch(token)
        if not match:
            return []
        squares = []
        for letter, digit in ((match.group(1), match.group(2)),
                              (match.group(3), match.group(4))):
            col = ord(letter.lower()) - ord("a")
            row = int(digit)
            if 0 <= col < XIANGQI_COLS and 0 <= row < XIANGQI_ROWS:
                squares.append((row, col))
        return squares

    # ------------------------------------------------------------------
    # Player activity
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days, now=None):
        """Rank players by battle count inside a sliding time window.

        The window covers the last `days` days ending at `now` (Unix time).
        Returns a list of (player name, battle count) sorted by count desc.
        """
        if now is None:
            now = int(time.time())
        window_start = now - int(days) * SECONDS_PER_DAY
        rows = self.db_manager.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time >= ? AND start_time <= ? ORDER BY start_time",
            (window_start, now),
        )
        names = self._player_names()
        counter = Counter()
        for row in rows:
            counter[row["player1_id"]] += 1
            counter[row["player2_id"]] += 1
        ranking = [
            (names.get(pid, "未知玩家"), count) for pid, count in counter.items()
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Return wins / finished games for a player (0.0 when no games)."""
        games = self._games(game_type, player_id, finished_only=True)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_finished_stats(self, player_id, game_type=None):
        """Return (wins, finished_games) for a player."""
        games = self._games(game_type, player_id, finished_only=True)
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins, len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate} grouped by week or month of finish time."""
        fmt = PERIOD_FORMATS.get(period)
        if fmt is None:
            raise ValueError("period 必须为 weekly 或 monthly")
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games(game_type, player_id, finished_only=True):
            key = time.strftime(fmt, time.localtime(game["end_time"]))
            buckets[key][1] += 1
            if game["winner_id"] == player_id:
                buckets[key][0] += 1
        return {
            key: wins / total for key, (wins, total) in sorted(buckets.items())
        }

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate}; opponent level is based on opponent win rate."""
        buckets = defaultdict(lambda: [0, 0])
        for game in self._games(game_type, player_id, finished_only=True):
            opp_id = (game["player2_id"] if game["player1_id"] == player_id
                      else game["player1_id"])
            level = opponent_level(self.get_win_rate(opp_id))
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        result = {}
        for level in ("高手", "中等", "新手"):
            if level in buckets:
                wins, total = buckets[level]
                result[level] = wins / total
        return result

    # ------------------------------------------------------------------
    # Game behaviour analysis
    # ------------------------------------------------------------------
    def mine_frequent_sequences(self, game_type, max_len=3, min_support=2, top_n=20):
        """Mine frequent move sub-sequences (contiguous, length 1..max_len).

        Support is the number of battles in which a pattern appears at least
        once. Returns a list of (pattern text, support) sorted by support.
        """
        support = Counter()
        for game in self._games(game_type):
            tokens = (game["move_sequence"] or "").split()
            seen = set()
            for length in range(1, max_len + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            support.update(seen)
        patterns = [(p, s) for p, s in support.items() if s >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return [(" -> ".join(p), s) for p, s in patterns[:top_n]]

    def get_opening_heatmap(self, game_type="gomoku", move_limit=OPENING_MOVE_LIMIT):
        """Return an ASCII heatmap of squares used in the opening moves."""
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        else:
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
        grid = [[0] * cols for _ in range(rows)]
        for game in self._games(game_type):
            tokens = (game["move_sequence"] or "").split()
            for token in tokens[:move_limit]:
                for row, col in self._parse_squares(game_type, token):
                    grid[row][col] += 1
        return self._render_heatmap(grid, game_type, move_limit)

    @staticmethod
    def _render_heatmap(grid, game_type, move_limit):
        rows = len(grid)
        cols = len(grid[0])
        peak = max(max(row) for row in grid)
        if game_type == "gomoku":
            letters = "ABCDEFGHIJKLMNO"[:cols]
            label = lambda r: str(GOMOKU_SIZE - r)
            title_name = GAME_TYPE_LABELS["gomoku"]
        else:
            letters = "abcdefghi"[:cols]
            label = lambda r: str(r)
            title_name = GAME_TYPE_LABELS["xiangqi"]
        lines = [f"开局热力图 ({title_name}, 前{move_limit}手)"]
        lines.append("   " + " ".join(letters))
        levels = len(HEAT_LEVELS)
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or peak == 0:
                    cells.append(" ")
                else:
                    index = min(levels - 1, (value * (levels - 1)) // peak)
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{label(r):>2} " + " ".join(cells))
        lines.append(f"图例: 空白=未出现, '.'=低频 ... '@'=最高频 (峰值 {peak} 次)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    @staticmethod
    def _write_csv(path, title, fields, rows):
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", newline="", encoding="utf-8") as handle:
            handle.write(f"# {title}\n")
            for name, description in fields:
                handle.write(f"# {name}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow([name for name, _ in fields])
            writer.writerows(rows)
        return absolute

    def export_activity_csv(self, path, days=7):
        """Export the activity ranking to CSV with a field description header."""
        ranking = self.get_activity_ranking(days)
        fields = [
            ("rank", "排名"),
            ("player_name", "玩家名称"),
            ("battle_count", f"最近{days}天参与对局数"),
        ]
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(path, f"最近{days}天对局频率排名", fields, rows)

    def export_win_rate_csv(self, path):
        """Export win rates of every player for all games and each game type."""
        players = self.db_manager.fetch_all(
            "SELECT player_id, name FROM players ORDER BY player_id"
        )
        rows = []
        for player in players:
            for game_type in (None, "gomoku", "xiangqi"):
                wins, total = self.get_finished_stats(player["player_id"], game_type)
                rate = round(wins / total, 4) if total else 0.0
                rows.append((player["player_id"], player["name"],
                             game_type or "all", total, wins, rate))
        fields = [
            ("player_id", "玩家ID"),
            ("player_name", "玩家名称"),
            ("game_type", "游戏类型(gomoku/xiangqi, all表示全部)"),
            ("finished_games", "已完成对局数"),
            ("wins", "胜场数"),
            ("win_rate", "胜率(0-1)"),
        ]
        return self._write_csv(path, "玩家胜率统计", fields, rows)
