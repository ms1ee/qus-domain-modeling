"""Data analysis center: activity ranking, win rates, pattern mining, heatmap and CSV export."""

import csv
import itertools
import re
import time
from collections import Counter, defaultdict, deque

DAY_SECONDS = 24 * 60 * 60
BOARD_SIZE = 15
HEAT_LEVELS = ":-=+*#%@"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def _level_of(rate):
    if rate >= 0.6:
        return "高水平"
    if rate >= 0.4:
        return "中水平"
    return "低水平"


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ---------------- helpers ----------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _games(self, game_type=None):
        sql = "SELECT * FROM games"
        params = []
        if game_type:
            sql += " WHERE game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self.db_manager.fetch_all(sql, params)

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self.db_manager.fetch_all(sql, params)

    @staticmethod
    def _tokens(sequence):
        return [token.strip() for token in (sequence or "").split(",") if token.strip()]

    @staticmethod
    def _parse_gomoku_token(token):
        match = POSITION_PATTERN.match(token)
        if not match:
            return None
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
            return row, col
        return None

    # ---------------- activity ----------------
    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for the last `days` days."""
        return self._activity_ranking(days, time.time())

    def _activity_ranking(self, days, now):
        names = self._player_names()
        window_start = now - days * DAY_SECONDS
        windows = defaultdict(deque)
        # Games are scanned in ascending start time, so each deque stays sorted.
        for row in self._games():
            for pid in (row["player1_id"], row["player2_id"]):
                windows[pid].append(row["start_time"])
        ranking = []
        for pid, times in windows.items():
            # Sliding window: drop entries leaving the window on the left
            # and entries that are in the future on the right.
            while times and times[0] < window_start:
                times.popleft()
            while times and times[-1] > now:
                times.pop()
            if times:
                ranking.append((names.get(pid, f"玩家{pid}"), len(times)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------- win rates ----------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="month"):
        """Return {period label: win rate}; period is 'week' or 'month'."""
        formats = {"week": "%Y-W%W", "month": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'week' or 'month'")
        stats = defaultdict(lambda: [0, 0])
        for game in self._finished_games(player_id):
            key = time.strftime(formats[period], time.localtime(game["start_time"]))
            stats[key][1] += 1
            if game["winner_id"] == player_id:
                stats[key][0] += 1
        return {
            key: (wins / total if total else 0.0)
            for key, (wins, total) in sorted(stats.items())
        }

    def get_win_rate_by_opponent_level(self, player_id):
        """Return {level: win rate} where level is based on the opponent's overall win rate."""
        opponent_rates = {}
        levels = {"高水平": [0, 0], "中水平": [0, 0], "低水平": [0, 0]}
        for game in self._finished_games(player_id):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            if opponent not in opponent_rates:
                opponent_rates[opponent] = self.get_win_rate(opponent)
            level = _level_of(opponent_rates[opponent])
            levels[level][1] += 1
            if game["winner_id"] == player_id:
                levels[level][0] += 1
        return {
            level: (wins / total if total else 0.0)
            for level, (wins, total) in levels.items()
        }

    # ---------------- behaviour analysis ----------------
    def get_frequent_patterns(self, game_type="gomoku", length=2, min_support=2,
                              top_n=10, opening_moves=12):
        """Mine frequent ordered move subsequences from the opening of each game.

        Support is the number of distinct games containing the pattern.
        """
        support = Counter()
        for game in self._games(game_type):
            tokens = self._tokens(game["move_sequence"])[:opening_moves]
            seen = set()
            for combo in itertools.combinations(range(len(tokens)), length):
                seen.add(tuple(tokens[i] for i in combo))
            support.update(seen)
        patterns = [(pattern, count) for pattern, count in support.items()
                    if count >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_n]

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Return an ASCII heatmap of how often each cell is used in the opening."""
        if game_type != "gomoku":
            return "开局热力图目前仅支持五子棋。"
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._games(game_type):
            for token in self._tokens(game["move_sequence"])[:opening_moves]:
                pos = self._parse_gomoku_token(token)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        max_count = max(max(row) for row in counts)
        lines = [f"开局热力图（前 {opening_moves} 手）"]
        lines.append("   " + "".join(f"{chr(65 + c):>2}" for c in range(BOARD_SIZE)))
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                count = counts[r][c]
                if count == 0 or max_count == 0:
                    cells.append(f"{'.':>2}")
                else:
                    level = min(len(HEAT_LEVELS) - 1,
                                int((count - 1) * len(HEAT_LEVELS) / max_count))
                    cells.append(f"{HEAT_LEVELS[level]:>2}")
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append(f"图例: . = 0次, {HEAT_LEVELS[0]} = 少, {HEAT_LEVELS[-1]} = 最多({max_count}次)")
        return "\n".join(lines)

    # ---------------- export ----------------
    @staticmethod
    def _write_section(writer, title, fields, rows):
        writer.writerow(["section", title])
        writer.writerow(["field", "description"])
        for name, description in fields:
            writer.writerow([name, description])
        writer.writerow([name for name, _ in fields])
        for row in rows:
            writer.writerow(row)
        writer.writerow([])

    def export_csv(self, filepath, days=7):
        """Export analysis results to a CSV file with field description headers."""
        now = time.time()
        names = self._player_names()
        ranking = self._activity_ranking(days, now)
        with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["report", "Board game battle data analysis"])
            writer.writerow(["export_time", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))])
            writer.writerow([])
            self._write_section(
                writer,
                f"近{days}天对战频率排行（滑动窗口）",
                [("rank", "排名"), ("player_name", "玩家名称"), ("battle_count", f"近{days}天对战场次")],
                [(i, name, count) for i, (name, count) in enumerate(ranking, 1)],
            )
            win_rows = []
            for pid, name in names.items():
                win_rows.append((
                    pid, name,
                    round(self.get_win_rate(pid), 4),
                    round(self.get_win_rate(pid, "gomoku"), 4),
                    round(self.get_win_rate(pid, "xiangqi"), 4),
                ))
            self._write_section(
                writer,
                "玩家胜率统计",
                [("player_id", "玩家编号"), ("player_name", "玩家名称"),
                 ("overall_win_rate", "总胜率(0-1)"), ("gomoku_win_rate", "五子棋胜率(0-1)"),
                 ("xiangqi_win_rate", "象棋胜率(0-1)")],
                win_rows,
            )
            patterns = self.get_frequent_patterns("gomoku", length=2, min_support=2, top_n=20)
            self._write_section(
                writer,
                "五子棋高频开局走法序列",
                [("pattern", "有序走法序列(逗号分隔)"), ("support_games", "出现的对局数")],
                [(" -> ".join(pattern), count) for pattern, count in patterns],
            )
        return filepath
