"""Data analysis center: activity ranking, win rates, opening patterns and export."""

import csv
import re
import time
from datetime import datetime

BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
HEAT_SCALE = ":-=+*#%@"
SECONDS_PER_DAY = 86400
_POS_RE = re.compile(r"^([A-O])(\d{1,2})$")
OPPONENT_LEVEL_ORDER = ("新手", "进阶", "高手")


def _pid(value):
    """Normalise a Player object, numeric string or int into an int player id."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return value


def opponent_level(finished_count):
    """Classify an opponent by the number of completed battles."""
    if finished_count < 5:
        return "新手"
    if finished_count < 20:
        return "进阶"
    return "高手"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ---------------------------------------------------- activity (RFM-F)
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking.

        Returns a list of (player name, battle count) sorted by count descending,
        counting games whose start time lies within the last `days` days.
        """
        now = int(time.time()) if now is None else int(now)
        since = now - int(days) * SECONDS_PER_DAY
        rows = self.db.query(
            """SELECT p.name AS name, COUNT(*) AS cnt FROM (
                   SELECT player1_id AS pid FROM games
                   WHERE start_time >= ?
                   UNION ALL
                   SELECT player2_id AS pid FROM games
                   WHERE start_time >= ?
               ) AS a
               JOIN players p ON p.player_id = a.pid
               GROUP BY a.pid
               ORDER BY cnt DESC, p.name ASC""",
            (since, since),
        )
        return [(r["name"], r["cnt"]) for r in rows]

    # ------------------------------------------------------------ win rate
    def _finished_games(self, player_id=None, game_type=None):
        return self.db.list_games(status="finished", game_type=game_type, player_id=_pid(player_id))

    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = self._finished_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return a list of (period label, win rate, total games) for weekly/monthly buckets."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _pid(player_id)
        buckets = {}
        for g in self._finished_games(pid, game_type):
            dt = datetime.fromtimestamp(g["start_time"])
            if period == "weekly":
                iso = dt.isocalendar()
                label = f"{iso[0]}-W{iso[1]:02d}"
            else:
                label = f"{dt.year}-{dt.month:02d}"
            total, wins = buckets.get(label, (0, 0))
            won = 1 if g["winner_id"] == pid else 0
            buckets[label] = (total + 1, wins + won)
        return [
            (label, wins / total, total)
            for label, (total, wins) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return a list of (opponent level, total games, win rate)."""
        pid = _pid(player_id)
        level_cache = {}
        buckets = {}
        for g in self._finished_games(pid, game_type):
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            if opponent not in level_cache:
                count = len(self._finished_games(opponent))
                level_cache[opponent] = opponent_level(count)
            level = level_cache[opponent]
            total, wins = buckets.get(level, (0, 0))
            won = 1 if g["winner_id"] == pid else 0
            buckets[level] = (total + 1, wins + won)
        result = []
        for level in OPPONENT_LEVEL_ORDER:
            if level in buckets:
                total, wins = buckets[level]
                result.append((level, total, wins / total))
        return result

    # ----------------------------------------------------- behaviour mining
    def get_opening_patterns(self, game_type="gomoku", length=3, min_support=2, opening_moves=8):
        """Mine frequent contiguous move sequences inside the opening phase.

        Each game contributes at most once per distinct pattern (sequence support).
        Returns a list of (pattern text, support) sorted by support descending.
        """
        support = {}
        for g in self.db.list_games(game_type=game_type):
            tokens = [t for t in g["move_sequence"].split(",") if t][:opening_moves]
            seen = set()
            for n in range(2, length + 1):
                for i in range(len(tokens) - n + 1):
                    seen.add(tuple(tokens[i:i + n]))
            for pattern in seen:
                support[pattern] = support.get(pattern, 0) + 1
        result = [
            (" > ".join(pattern), count)
            for pattern, count in support.items()
            if count >= min_support
        ]
        result.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return result

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Count stone placements in the first `opening_moves` moves (15x15 grid)."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for g in self.db.list_games(game_type=game_type):
            tokens = [t for t in g["move_sequence"].split(",") if t][:opening_moves]
            for token in tokens:
                match = _POS_RE.match(token)
                if not match:
                    continue
                col = COLUMN_LABELS.index(match.group(1))
                row = int(match.group(2)) - 1
                if 0 <= row < BOARD_SIZE:
                    grid[row][col] += 1
        return grid

    def render_heatmap(self, grid):
        """Render a count grid as an ASCII heatmap."""
        max_value = max((max(row) for row in grid), default=0)
        lines = ["   " + " ".join(COLUMN_LABELS)]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value <= 0 or max_value == 0:
                    cells.append(".")
                else:
                    index = int(round(value * (len(HEAT_SCALE) - 1) / max_value))
                    cells.append(HEAT_SCALE[max(0, min(index, len(HEAT_SCALE) - 1))])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        lines.append(f"图例: . 无落子  {HEAT_SCALE} 由低到高  (最大值 = {max_value})")
        return "\n".join(lines)

    # --------------------------------------------------------------- export
    def export_analysis_csv(self, file_path, days=7, now=None):
        """Export all analysis results to CSV. Returns the number of data rows written."""
        rows = []
        for name, count in self.get_activity_ranking(days, now):
            rows.append(("activity_ranking", name, count,
                         f"最近{days}天内参与的对局次数（滑动窗口频率）"))
        for player in self.db.get_players():
            pid = player["player_id"]
            for game_type, label in ((None, "全部"), ("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
                finished = len(self._finished_games(pid, game_type))
                rate = self.get_win_rate(pid, game_type)
                rows.append(("win_rate", f"{player['name']}|{label}", f"{rate:.4f}",
                             f"胜率=胜场/已完成对局数；已完成对局数={finished}"))
        for pattern, support in self.get_opening_patterns("gomoku"):
            rows.append(("opening_pattern", pattern, support,
                         "开局连续走法模式的支持度（包含该模式的对局数）"))
        grid = self.get_opening_heatmap("gomoku", 10)
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                rows.append(("opening_heatmap", f"{COLUMN_LABELS[c]}{r + 1}", grid[r][c],
                             "前10步中该位置被落子的次数"))
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# 字段说明: category=分析类别; item=分析对象; "
                         "value=统计数值; description=指标含义\n")
            writer = csv.writer(handle)
            writer.writerow(["category", "item", "value", "description"])
            writer.writerows(rows)
        return len(rows)
