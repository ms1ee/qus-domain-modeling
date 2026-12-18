"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import re
import time
from collections import Counter, deque

from data.database import GAME_TYPES

DAY_SECONDS = 86400
BOARD_LETTERS = "ABCDEFGHIJKLMNO"
COORD_PATTERN = re.compile(r"([A-O])(\d{1,2})")


def _opponent_level(games_count):
    if games_count < 5:
        return "新手"
    if games_count < 20:
        return "中级"
    return "高手"


def prefixspan(sequences, min_support, max_length):
    """Mine frequent sequential patterns (PrefixSpan projected-database algorithm).

    Returns a dict mapping pattern tuples to their support (number of sequences containing them).
    """
    results = {}

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        counts = {}
        proj = {}
        for seq_idx, start in projected:
            seq = sequences[seq_idx]
            first = {}
            for k in range(start, len(seq)):
                if seq[k] not in first:
                    first[seq[k]] = k
            for item, k in first.items():
                counts[item] = counts.get(item, 0) + 1
                proj.setdefault(item, []).append((seq_idx, k + 1))
        for item, support in counts.items():
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results[new_prefix] = support
            mine(new_prefix, proj[item])

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


def render_heatmap(grid):
    """Render a 2D count grid as an ASCII heatmap."""
    size = len(grid)
    peak = max((max(row) for row in grid), default=0)
    letters = BOARD_LETTERS[:size]
    lines = ["开局热力图（前10手落子位置频次）", "    " + " ".join(letters)]
    for r in range(size):
        cells = []
        for v in grid[r]:
            if v == 0 or peak == 0:
                cells.append(".")
            else:
                cells.append(str(max(1, min(9, -(-v * 9 // peak)))))
        lines.append(f"{r + 1:>3} " + " ".join(cells))
    lines.append(f"图例: . = 未出现, 1-9 = 相对频次(9为最高), 峰值 = {peak}")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from finished and ongoing battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------ helpers
    def _finished_games(self, game_type=None):
        sql = ("SELECT game_id, game_type, player1_id, player2_id, start_time, end_time, "
               "winner_id, move_sequence FROM games WHERE status = 'finished'")
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.query(sql, params)

    def _player_names(self):
        return {r["player_id"]: r["name"] for r in self.db.query("SELECT player_id, name FROM players")}

    # ------------------------------------------------------------------ activity
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking over the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if now is None:
            now = time.time()
        window_seconds = days * DAY_SECONDS
        events = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time >= ? AND start_time <= ? ORDER BY start_time, game_id",
            (now - window_seconds, now),
        )
        names = self._player_names()
        window = deque()
        counts = Counter()
        for ev in events:
            t = ev["start_time"]
            while window and window[0][0] < t - window_seconds:
                _, p1, p2 = window.popleft()
                counts[p1] -= 1
                counts[p2] -= 1
            window.append((t, ev["player1_id"], ev["player2_id"]))
            counts[ev["player1_id"]] += 1
            counts[ev["player2_id"]] += 1
        while window and window[0][0] < now - window_seconds:
            _, p1, p2 = window.popleft()
            counts[p1] -= 1
            counts[p2] -= 1
        ranking = [(names.get(pid, f"玩家{pid}"), c) for pid, c in counts.items() if c > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        games = [g for g in self._finished_games(game_type)
                 if player_id in (g["player1_id"], g["player2_id"])]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        stats = {}
        for g in self._finished_games(game_type):
            if player_id not in (g["player1_id"], g["player2_id"]):
                continue
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            wins, total = stats.get(key, (0, 0))
            stats[key] = (wins + (1 if g["winner_id"] == player_id else 0), total + 1)
        return {k: stats[k][0] / stats[k][1] for k in sorted(stats)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate}. Opponent level is based on finished-game experience:
        新手 (<5 games), 中级 (5-19 games), 高手 (>=20 games)."""
        games = self._finished_games(game_type)
        experience = Counter()
        for g in games:
            experience[g["player1_id"]] += 1
            experience[g["player2_id"]] += 1
        stats = {}
        for g in games:
            if player_id not in (g["player1_id"], g["player2_id"]):
                continue
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = _opponent_level(experience[opponent])
            wins, total = stats.get(level, (0, 0))
            stats[level] = (wins + (1 if g["winner_id"] == player_id else 0), total + 1)
        return {k: v[0] / v[1] for k, v in stats.items()}

    # ------------------------------------------------------------------ behaviour
    def get_opening_patterns(self, opening_moves=6, min_support=2, max_length=4,
                             game_type=None, top_n=20):
        """Mine high-frequency opening move sequences.

        Returns a list of (pattern tuple, support) sorted by support descending.
        """
        sequences = []
        for g in self._finished_games(game_type):
            moves = (g["move_sequence"] or "").split()[:opening_moves]
            if moves:
                sequences.append(tuple(moves))
        if not sequences:
            return []
        patterns = prefixspan(sequences, min_support, max_length)
        ranked = sorted(patterns.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))
        return ranked[:top_n]

    def get_opening_heatmap(self, opening_moves=10, game_type="gomoku"):
        """Return a 15x15 grid counting how often each point is played in the first moves."""
        size = len(BOARD_LETTERS)
        grid = [[0] * size for _ in range(size)]
        for g in self._finished_games(game_type) + self.db.query(
            "SELECT game_id, game_type, player1_id, player2_id, start_time, end_time, "
            "winner_id, move_sequence FROM games WHERE status = 'ongoing'"
        ) if game_type is None else self._all_games_of_type(game_type):
            for token in (g["move_sequence"] or "").split()[:opening_moves]:
                m = COORD_PATTERN.fullmatch(token.upper())
                if not m:
                    continue
                col = BOARD_LETTERS.index(m.group(1))
                row = int(m.group(2)) - 1
                if 0 <= row < size and 0 <= col < size:
                    grid[row][col] += 1
        return grid

    def _all_games_of_type(self, game_type):
        return self.db.query(
            "SELECT game_id, game_type, player1_id, player2_id, start_time, end_time, "
            "winner_id, move_sequence FROM games WHERE game_type = ? ORDER BY game_id",
            (game_type,),
        )

    def render_heatmap(self, grid):
        return render_heatmap(grid)

    # ------------------------------------------------------------------ export
    def export_report_csv(self, file_path, days=7):
        """Export all analysis results to CSV with a field description header. Returns row count."""
        rows = []
        for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
            rows.append(["activity_ranking", name, count,
                         f"最近{days}天对局次数，排名第{rank}"])

        for p in self.db.list_players():
            pid, name = p["player_id"], p["name"]
            rows.append(["win_rate", name, f"{self.get_win_rate(pid):.4f}",
                         "总胜率 = 获胜局数 / 已完成对局数"])
            for gt in GAME_TYPES:
                rate = self.get_win_rate(pid, gt)
                rows.append([f"win_rate_{gt}", name, f"{rate:.4f}",
                             f"{gt} 类型胜率 = 获胜局数 / 该类型已完成对局数"])

        for pattern, support in self.get_opening_patterns():
            rows.append(["opening_pattern", " -> ".join(pattern), support,
                         "开局前6手中的频繁序列模式，value为支持对局数"])

        grid = self.get_opening_heatmap(opening_moves=10)
        for r, line in enumerate(grid):
            for c, v in enumerate(line):
                if v > 0:
                    rows.append(["opening_heatmap", f"{BOARD_LETTERS[c]}{r + 1}", v,
                                 "前10手中该位置被落子的次数"])

        with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["# 棋类对战数据分析报告"])
            writer.writerow(["# 字段说明: metric=指标类别; key=对象(玩家/序列/坐标); "
                             "value=指标数值; description=指标含义"])
            writer.writerow(["metric", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
