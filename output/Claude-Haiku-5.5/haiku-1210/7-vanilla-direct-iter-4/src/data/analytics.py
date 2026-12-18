"""Analytics: activity ranking, win rates, opening heatmap, sequence mining, CSV export."""
import collections
import csv
import itertools
import re
import time

DAY_SECONDS = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
MOVE_PATTERNS = {
    "gomoku": re.compile(r"^([A-O])(\d{1,2})$"),
    "xiangqi": re.compile(r"^([A-I])(\d)([A-I])(\d)$"),
}
SHADES = " .:-=+*#%@"


class AnalyticsCenter:
    OPENING_MOVES = 10

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -----
    def _player_names(self):
        rows = self.db_manager.query("SELECT player_id, name FROM players ORDER BY player_id")
        return {row["player_id"]: row["name"] for row in rows}

    @staticmethod
    def _check_game_type(game_type):
        if game_type is not None and game_type not in BOARD_SHAPES:
            raise ValueError(f"unsupported game type: {game_type}")

    def _finished_games(self, game_type=None, player_id=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db_manager.query(sql, params)

    # ----- activity -----
    @staticmethod
    def _expire(window, counts, threshold):
        while window and window[0]["start_time"] < threshold:
            row = window.popleft()
            counts[row["player1_id"]] -= 1
            counts[row["player2_id"]] -= 1

    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking within a sliding time window of `days` days."""
        if days <= 0:
            return []
        now = time.time() if now is None else float(now)
        window_seconds = days * DAY_SECONDS
        rows = self.db_manager.query(
            "SELECT game_id, player1_id, player2_id, start_time "
            "FROM games ORDER BY start_time, game_id"
        )
        names = self._player_names()
        counts = collections.Counter()
        window = collections.deque()
        for row in rows:
            if row["start_time"] > now:
                break
            window.append(row)
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
            self._expire(window, counts, now - window_seconds)
        self._expire(window, counts, now - window_seconds)
        ranking = [
            (names.get(pid, str(pid)), count)
            for pid, count in counts.items()
            if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        self._check_game_type(game_type)
        rows = self._finished_games(game_type, player_id)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns {period_key: win_rate}; weekly keys like 2024-W05, monthly like 2024-02."""
        self._check_game_type(game_type)
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        stats = {}
        for row in self._finished_games(game_type, player_id):
            key = time.strftime(fmt, time.localtime(row["start_time"]))
            wins, total = stats.get(key, (0, 0))
            stats[key] = (wins + (1 if row["winner_id"] == player_id else 0), total + 1)
        return {key: wins / total for key, (wins, total) in sorted(stats.items())}

    @staticmethod
    def _opponent_level(rate):
        if rate >= 0.6:
            return "strong"
        if rate >= 0.4:
            return "medium"
        return "weak"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: win_rate}; level is based on the opponent's overall win rate."""
        self._check_game_type(game_type)
        opponent_rates = {}
        stats = {}
        for row in self._finished_games(game_type, player_id):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            if opponent not in opponent_rates:
                opponent_rates[opponent] = self.get_win_rate(opponent)
            level = self._opponent_level(opponent_rates[opponent])
            wins, total = stats.get(level, (0, 0))
            stats[level] = (wins + (1 if row["winner_id"] == player_id else 0), total + 1)
        return {level: wins / total for level, (wins, total) in stats.items()}

    # ----- opening analysis -----
    @staticmethod
    def _destination(game_type, text):
        pattern = MOVE_PATTERNS[game_type]
        match = pattern.match(text)
        if not match:
            return None
        if game_type == "gomoku":
            row = int(match.group(2)) - 1
            col = ord(match.group(1)) - ord("A")
        else:
            row = int(match.group(4))
            col = ord(match.group(3)) - ord("A")
        rows, cols = BOARD_SHAPES[game_type]
        if 0 <= row < rows and 0 <= col < cols:
            return row, col
        return None

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=None):
        """Counts destination squares of the first N moves across finished games."""
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"unsupported game type: {game_type}")
        limit = opening_moves or self.OPENING_MOVES
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self._finished_games(game_type):
            for text in game["move_sequence"].split()[:limit]:
                cell = self._destination(game_type, text)
                if cell is not None:
                    grid[cell[0]][cell[1]] += 1
        return grid

    def get_frequent_sequences(self, game_type="gomoku", length=2, min_support=2,
                               top_n=10, opening_moves=None):
        """Mines frequent ordered move subsequences (sequential pattern mining over openings).

        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"unsupported game type: {game_type}")
        if length < 1:
            raise ValueError("length must be >= 1")
        limit = opening_moves or self.OPENING_MOVES
        counter = collections.Counter()
        for game in self._finished_games(game_type):
            moves = game["move_sequence"].split()[:limit]
            patterns = set(itertools.combinations(moves, length))
            counter.update(patterns)
        result = [(seq, support) for seq, support in counter.items() if support >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result[:top_n]

    @staticmethod
    def render_heatmap(grid):
        """Renders an ASCII heatmap. Rows are labelled 1..N, columns A..; denser = more moves."""
        if not grid or not grid[0]:
            return "(no data)"
        cols = len(grid[0])
        max_value = max(max(row) for row in grid)
        lines = ["   " + "".join(f"{chr(ord('A') + c)} " for c in range(cols))]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value <= 0 or max_value == 0:
                    char = SHADES[0]
                else:
                    level = 1 + int(value * 8 / max_value)
                    char = SHADES[min(level, len(SHADES) - 1)]
                cells.append(char + " ")
            lines.append(f"{r + 1:>2} " + "".join(cells))
        lines.append(f"Legend: '{SHADES[0]}'=0 ... '{SHADES[-1]}'=max ({max_value} moves)")
        return "\n".join(lines)

    # ----- export -----
    def export_analysis_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            handle.write(f"# 模块: 玩家活跃度排名 (最近 {days} 天滑动窗口)\n")
            handle.write("# 字段说明: player_name=玩家名称; battle_count=窗口内参与的对局数\n")
            writer.writerow(["player_name", "battle_count"])
            for name, count in ranking:
                writer.writerow([name, count])
            writer.writerow([])

            handle.write("# 模块: 胜率统计\n")
            handle.write("# 字段说明: player_id=玩家ID; player_name=玩家名称; "
                         "game_type=对局类型(all为全部); win_rate=胜率(0-1)\n")
            writer.writerow(["player_id", "player_name", "game_type", "win_rate"])
            for pid, name in names.items():
                for game_type in (None, "gomoku", "xiangqi"):
                    rate = self.get_win_rate(pid, game_type)
                    writer.writerow([pid, name, game_type or "all", f"{rate:.4f}"])
            writer.writerow([])

            handle.write("# 模块: 高频走法序列 (五子棋, 开局前10手, 长度2)\n")
            handle.write("# 字段说明: sequence=走法序列; support=出现的对局数\n")
            writer.writerow(["sequence", "support"])
            for seq, support in self.get_frequent_sequences("gomoku", length=2):
                writer.writerow([" -> ".join(seq), support])
            writer.writerow([])

            handle.write("# 模块: 开局热力图 (五子棋, 落子次数)\n")
            handle.write("# 字段说明: row=行号(1-15); column=列字母(A-O); count=落子次数\n")
            writer.writerow(["row", "column", "count"])
            grid = self.get_opening_heatmap("gomoku")
            for r, row in enumerate(grid):
                for c, value in enumerate(row):
                    if value > 0:
                        writer.writerow([r + 1, chr(ord("A") + c), value])
        return file_path
