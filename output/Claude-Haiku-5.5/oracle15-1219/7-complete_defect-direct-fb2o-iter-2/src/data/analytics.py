"""Data analysis center: activity ranking, win rates, opening analysis and CSV export."""
import csv
import re
import time
from collections import defaultdict, deque

SECONDS_PER_DAY = 86400
HEAT_SHADES = " .:-=+*#%@"
BOARD_LAYOUT = {"gomoku": (15, 15), "xiangqi": (10, 9)}
OPPONENT_LEVELS = ("高手", "中等", "新手", "未知")

_GOMOKU_MOVE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_MOVE = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")


def move_target(game_type, token):
    """Return (row, col) of the destination square of a stored move token, or None."""
    rows, cols = BOARD_LAYOUT.get(game_type, (0, 0))
    if game_type == "gomoku":
        m = _GOMOKU_MOVE.match(token)
        if not m:
            return None
        col = ord(m.group(1).upper()) - ord("A")
        row = int(m.group(2)) - 1
    elif game_type == "xiangqi":
        m = _XIANGQI_MOVE.match(token)
        if not m:
            return None
        col = ord(m.group(3).lower()) - ord("a")
        row = int(m.group(4))
    else:
        return None
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


class AnalyticsCenter:
    """Computes statistics over stored battle records."""

    def __init__(self, db_manager, clock=None):
        self.db = db_manager
        self._clock = clock or time.time

    def now(self):
        return int(self._clock())

    def _names(self):
        return {pid: name for pid, name in self.db.list_players()}

    # ----- activity ranking (sliding window) -----
    def get_activity_ranking(self, days=7):
        """Return list of (player name, battle count) within the last `days` days, sorted descending.

        Uses a sliding time window over battle start times: games enter the window
        as the right edge reaches them and leave once they fall behind the left edge.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = self.now()
        lower = now - days * SECONDS_PER_DAY
        games = sorted(self.db.query_games(), key=lambda g: (g.start_time, g.game_id))
        counts = defaultdict(int)
        window = deque()

        def add(game):
            counts[game.player1_id] += 1
            counts[game.player2_id] += 1

        def remove(game):
            counts[game.player1_id] -= 1
            counts[game.player2_id] -= 1

        for game in games:
            if game.start_time > now:
                break
            window.append(game)
            add(game)
            while window and window[0].start_time <= lower:
                remove(window.popleft())
        while window and window[0].start_time <= lower:
            remove(window.popleft())

        names = self._names()
        result = []
        for pid, count in counts.items():
            if count > 0:
                result.append((names.get(pid, f"玩家#{pid}"), count))
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ----- win rates -----
    def _stats(self, player_id, game_type=None):
        games = self.db.query_games(status="finished", game_type=game_type, player_id=player_id)
        wins = sum(1 for g in games if g.winner_id == player_id)
        return games, len(games), wins

    def get_win_rate(self, player_id, game_type=None):
        _, total, wins = self._stats(player_id, game_type)
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Return list of (period label, games, wins, win_rate) for 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        games, _, _ = self._stats(player_id, game_type)
        buckets = defaultdict(lambda: [0, 0])
        for g in games:
            key = time.strftime(fmt, time.localtime(g.start_time))
            buckets[key][0] += 1
            if g.winner_id == player_id:
                buckets[key][1] += 1
        return [(k, v[0], v[1], v[1] / v[0]) for k, v in sorted(buckets.items())]

    def _opponent_level(self, opponent_id):
        _, total, wins = self._stats(opponent_id)
        if total == 0:
            return "未知"
        rate = wins / total
        if rate >= 0.6:
            return "高手"
        if rate >= 0.4:
            return "中等"
        return "新手"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return dict level -> (games, wins, win_rate). Level is derived from the opponent's overall win rate."""
        games, _, _ = self._stats(player_id, game_type)
        cache = {}
        buckets = {lvl: [0, 0] for lvl in OPPONENT_LEVELS}
        for g in games:
            opponent = g.player2_id if g.player1_id == player_id else g.player1_id
            if opponent not in cache:
                cache[opponent] = self._opponent_level(opponent)
            level = cache[opponent]
            buckets[level][0] += 1
            if g.winner_id == player_id:
                buckets[level][1] += 1
        return {
            lvl: (v[0], v[1], (v[1] / v[0]) if v[0] else 0.0)
            for lvl, v in buckets.items()
        }

    # ----- opening analysis -----
    def get_opening_heatmap(self, game_type="gomoku", depth=6):
        """Count destination squares of the first `depth` moves of every game."""
        if game_type not in BOARD_LAYOUT:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_LAYOUT[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db.query_games(game_type=game_type):
            for token in game.moves_list()[:depth]:
                pos = move_target(game_type, token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return grid

    def mine_frequent_sequences(self, game_type="gomoku", depth=6, min_length=2,
                                max_length=4, min_support=2, top_k=10):
        """Mine high-frequency contiguous move sequences from the opening phase.

        A pure-Python sequential pattern miner (GSP-style, contiguous patterns over
        the first `depth` moves). Each game contributes at most once per pattern.
        Returns list of (tuple_of_moves, support) sorted by support descending.
        """
        support = defaultdict(int)
        for game in self.db.query_games(game_type=game_type):
            tokens = game.moves_list()[:depth]
            seen = set()
            for length in range(min_length, max_length + 1):
                for start in range(0, len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            for seq in seen:
                support[seq] += 1
        frequent = [(seq, cnt) for seq, cnt in support.items() if cnt >= min_support]
        frequent.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return frequent[:top_k]

    @staticmethod
    def render_heatmap(grid, game_type="gomoku"):
        """Render a count grid as an ASCII heatmap string."""
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        if game_type == "gomoku":
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_labels = [str(r + 1) for r in range(rows)]
        else:
            col_labels = [chr(ord("a") + c) for c in range(cols)]
            row_labels = [str(r) for r in range(rows)]
        peak = max((max(row) for row in grid), default=0)
        lines = ["   " + "".join(f"{label:<2}" for label in col_labels)]
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if peak == 0 or value == 0:
                    shade = " "
                else:
                    idx = 1 + int(value / peak * (len(HEAT_SHADES) - 2))
                    shade = HEAT_SHADES[min(idx, len(HEAT_SHADES) - 1)]
                cells.append(shade * 2)
            lines.append(f"{row_labels[r]:>2} " + "".join(cells))
        lines.append("图例: 空白=0次, 由浅到深 '.:-=+*#%@' 表示次数由低到高")
        return "\n".join(lines)

    # ----- CSV export -----
    @staticmethod
    def _write_csv(path, description_lines, header, rows):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            for line in description_lines:
                fh.write("# " + line + "\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_ranking_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i, name, count, days) for i, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            path,
            [
                "活跃度排行（滑动窗口频次统计，类似RFM中的Frequency）",
                "rank: 排名; player_name: 玩家名称; battle_count: 窗口内对局次数; window_days: 统计窗口天数",
            ],
            ["rank", "player_name", "battle_count", "window_days"],
            rows,
        )

    def export_win_rate_csv(self, path):
        names = self._names()
        rows = []
        for pid, name in self.db.list_players():
            for game_type in (None, "gomoku", "xiangqi"):
                _, total, wins = self._stats(pid, game_type)
                rate = wins / total if total else 0.0
                rows.append((pid, names.get(pid, name), game_type or "all", total, wins, round(rate, 4)))
        return self._write_csv(
            path,
            [
                "玩家胜率统计",
                "player_id: 玩家编号; player_name: 玩家名称; game_type: 对战项目(all/gomoku/xiangqi); "
                "finished_games: 已完成对局数; wins: 胜场; win_rate: 胜率(0-1)",
            ],
            ["player_id", "player_name", "game_type", "finished_games", "wins", "win_rate"],
            rows,
        )

    def export_heatmap_csv(self, path, game_type="gomoku", depth=6):
        grid = self.get_opening_heatmap(game_type, depth)
        rows = []
        for r, row in enumerate(grid):
            for c, value in enumerate(row):
                if game_type == "gomoku":
                    label = f"{chr(ord('A') + c)}{r + 1}"
                else:
                    label = f"{chr(ord('a') + c)}{r}"
                rows.append((r, c, label, value))
        return self._write_csv(
            path,
            [
                f"开局热力图（{game_type}，前{depth}手落点次数）",
                "row/col: 棋盘下标; position: 棋盘坐标; move_count: 落点出现次数",
            ],
            ["row", "col", "position", "move_count"],
            rows,
        )

    def export_sequences_csv(self, path, game_type="gomoku", depth=6):
        sequences = self.mine_frequent_sequences(game_type, depth, top_k=50)
        rows = [(" ".join(seq), len(seq), support) for seq, support in sequences]
        return self._write_csv(
            path,
            [
                f"高频开局序列（{game_type}，前{depth}手，连续模式挖掘）",
                "sequence: 走法序列; length: 序列长度; support: 出现的对局数",
            ],
            ["sequence", "length", "support"],
            rows,
        )
