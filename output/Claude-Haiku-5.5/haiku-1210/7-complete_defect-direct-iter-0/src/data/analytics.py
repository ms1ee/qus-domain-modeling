"""Data analysis center: activity ranking, win rates, sequence mining, CSV export."""

import csv
import datetime
import os

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_position

SECONDS_PER_DAY = 86400
OPENING_LENGTH = 6
HEATMAP_RAMP = " .:-=+*#%@"
LEVEL_STRONG = "强"
LEVEL_MEDIUM = "中"
LEVEL_WEAK = "弱"
LEVEL_UNRATED = "未评级"


def mine_frequent_sequences(sequences, min_support, max_length=3):
    """Mine frequent sequential patterns (SPMF-style, Apriori over subsequences).

    sequences: iterable of item lists. Support of a pattern is the number of
    sequences containing it as a (not necessarily contiguous) subsequence.
    Returns dict: pattern tuple -> support.
    """
    seqs = [tuple(s) for s in sequences if s]

    def support(pattern):
        count = 0
        for seq in seqs:
            it = iter(seq)
            if all(item in it for item in pattern):
                count += 1
        return count

    all_items = sorted({item for seq in seqs for item in seq})
    result = {}
    frontier = []
    for item in all_items:
        sup = support((item,))
        if sup >= min_support:
            result[(item,)] = sup
            frontier.append((item,))

    length = 1
    while frontier and length < max_length:
        next_frontier = []
        for pattern in frontier:
            for item in all_items:
                candidate = pattern + (item,)
                sup = support(candidate)
                if sup >= min_support:
                    result[candidate] = sup
                    next_frontier.append(candidate)
        frontier = next_frontier
        length += 1
    return result


def _level_of(rate):
    if rate >= 0.6:
        return LEVEL_STRONG
    if rate >= 0.4:
        return LEVEL_MEDIUM
    return LEVEL_WEAK


class AnalyticsCenter:
    """Computes statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _finished_games(self, player_id, game_type=None):
        sql = ("SELECT id, game_type, player1_id, player2_id, start_time, end_time, "
               "winner_id FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, id"
        return self.db_manager.fetch_all(sql, tuple(params))

    def get_win_stats(self, player_id, game_type=None):
        """Return (wins, total_finished_games)."""
        rows = self._finished_games(player_id, game_type)
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return wins, len(rows)

    # ------------------------------------------------------------------
    # Player activity (sliding window over the last `days` days)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for battles inside the sliding window
        [now - days, now], sorted by count descending."""
        window_start = int(__import__("time").time()) - int(days) * SECONDS_PER_DAY
        rows = self.db_manager.fetch_all(
            """SELECT p.name AS name, COUNT(*) AS cnt
               FROM (SELECT player1_id AS pid FROM games WHERE start_time >= ?
                     UNION ALL
                     SELECT player2_id AS pid FROM games WHERE start_time >= ?) AS t
               JOIN players p ON p.id = t.pid
               GROUP BY p.id
               ORDER BY cnt DESC, p.name ASC""",
            (window_start, window_start),
        )
        return [(r["name"], r["cnt"]) for r in rows]

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        wins, total = self.get_win_stats(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Return {period label: win rate}. period is 'week' or 'month'."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        buckets = {}
        for row in self._finished_games(player_id, game_type):
            ts = row["end_time"] or row["start_time"]
            dt = datetime.datetime.fromtimestamp(ts)
            if period == "week":
                iso = dt.isocalendar()
                key = f"{iso[0]}-W{iso[1]:02d}"
            else:
                key = dt.strftime("%Y-%m")
            wins, total = buckets.get(key, (0, 0))
            won = 1 if row["winner_id"] == player_id else 0
            buckets[key] = (wins + won, total + 1)
        return {k: (w / t if t else 0.0) for k, (w, t) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win rate}. Opponent level is based on the opponent's overall
        win rate: strong >= 60%, medium 40%-60%, weak < 40%, unrated if no history."""
        buckets = {LEVEL_STRONG: [0, 0], LEVEL_MEDIUM: [0, 0],
                   LEVEL_WEAK: [0, 0], LEVEL_UNRATED: [0, 0]}
        for row in self._finished_games(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            opp_wins, opp_total = self.get_win_stats(opponent)
            level = _level_of(opp_wins / opp_total) if opp_total else LEVEL_UNRATED
            buckets[level][1] += 1
            if row["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: (w / t if t else 0.0) for lvl, (w, t) in buckets.items()}

    # ------------------------------------------------------------------
    # Game behaviour: opening sequence mining and heatmap
    # ------------------------------------------------------------------
    def _move_token_lists(self, game_type, length):
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        result = []
        for row in rows:
            tokens = [t.strip() for t in row["move_sequence"].split(";") if t.strip()]
            if tokens:
                result.append(tokens[:length])
        return result

    def get_opening_sequences(self, game_type="gomoku", length=OPENING_LENGTH,
                              min_support=2, max_length=3):
        """Return frequent opening move patterns {tuple of moves: support}."""
        return mine_frequent_sequences(
            self._move_token_lists(game_type, length), min_support, max_length
        )

    def build_opening_heatmap(self, game_type="gomoku", length=OPENING_LENGTH):
        """Return a BOARD_SIZE x BOARD_SIZE count grid of opening move positions."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        if game_type != "gomoku":
            return grid
        for tokens in self._move_token_lists(game_type, length):
            for token in tokens:
                pos = parse_gomoku_position(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """Render a count grid as an ASCII heatmap string."""
        size = len(grid)
        peak = max((max(row) for row in grid), default=0)
        levels = len(HEATMAP_RAMP) - 2
        lines = ["   " + "".join(f"{L} " for L in COLUMN_LETTERS[:size])]
        for r in range(size):
            cells = []
            for c in range(size):
                value = grid[r][c]
                if value <= 0 or peak == 0:
                    idx = 0
                else:
                    idx = 1 + min(levels, int((value - 1) * levels / max(peak - 1, 1)))
                cells.append(HEATMAP_RAMP[idx] * 2)
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append(f"图例: '{HEATMAP_RAMP[0]}'=无  '{HEATMAP_RAMP[1]}'=低  "
                     f"'{HEATMAP_RAMP[-1]}'=高  (峰值={peak})")
        return "\n".join(lines)

    def get_opening_report(self, game_type="gomoku", length=OPENING_LENGTH, min_support=2):
        """Return the opening heatmap and top frequent patterns as text."""
        grid = self.build_opening_heatmap(game_type, length)
        patterns = self.get_opening_sequences(game_type, length, min_support)
        lines = [f"开局热力图（前 {length} 手）", self.render_heatmap(grid), "",
                 "高频开局序列:"]
        if not patterns:
            lines.append("  暂无满足最小支持度的序列。")
        for pattern, support in sorted(patterns.items(),
                                       key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))[:10]:
            lines.append(f"  {' -> '.join(pattern)}  (支持度 {support})")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    @staticmethod
    def _write_csv(path, descriptions, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            for line in descriptions:
                fh.write("# " + line + "\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return len(rows)

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i, name, count, days) for i, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            path,
            ["字段说明:",
             "rank = 排名（按窗口内对局次数降序）",
             "player = 玩家名称",
             "battle_count = 滑动窗口内参与的对局次数",
             "window_days = 滑动窗口天数"],
            ["rank", "player", "battle_count", "window_days"],
            rows,
        )

    def export_win_rate_csv(self, path):
        rows = []
        for row in self.db_manager.list_players():
            for game_type in (None, "gomoku", "xiangqi"):
                wins, total = self.get_win_stats(row["id"], game_type)
                rate = wins / total if total else 0.0
                rows.append((row["name"], game_type or "all", total, wins, f"{rate:.4f}"))
        return self._write_csv(
            path,
            ["字段说明:",
             "player = 玩家名称",
             "game_type = 游戏类型（all/gomoku/xiangqi）",
             "total_games = 已结束对局数",
             "wins = 胜利场次",
             "win_rate = 胜率（0-1）"],
            ["player", "game_type", "total_games", "wins", "win_rate"],
            rows,
        )

    def export_opening_csv(self, path, game_type="gomoku", min_support=2):
        patterns = self.get_opening_sequences(game_type, OPENING_LENGTH, min_support)
        rows = [(" -> ".join(p), len(p), s) for p, s in
                sorted(patterns.items(), key=lambda kv: (-kv[1], kv[0]))]
        return self._write_csv(
            path,
            ["字段说明:",
             "pattern = 高频开局走法序列（按落子顺序，位置如 H8）",
             "length = 序列长度",
             "support = 支持度（包含该序列的对局数）"],
            ["pattern", "length", "support"],
            rows,
        )
