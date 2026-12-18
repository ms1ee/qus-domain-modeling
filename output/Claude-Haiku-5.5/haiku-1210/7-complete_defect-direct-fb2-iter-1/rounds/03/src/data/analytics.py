"""Data analysis center: activity ranking, win rates, opening heatmap, sequence mining and CSV export."""
import csv
import os
import time
from collections import Counter

SECONDS_PER_DAY = 86400
HEAT_CHARS = ".:-=+*#%@"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LETTERS = {"gomoku": "ABCDEFGHIJKLMNO", "xiangqi": "ABCDEFGHI"}


def _split_moves(sequence):
    return [token for token in (sequence or "").split(";") if token]


def _to_id(player):
    """Accept a player id, numeric string, or Player-like object."""
    if hasattr(player, "player_id"):
        player = player.player_id
    return int(player)


def _row_label(game_type, row, rows):
    if game_type == "gomoku":
        return str(rows - row)
    return str(row)


def render_heatmap(game_type, grid):
    """Render an ASCII heatmap of placement counts; denser characters mean more frequent."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    max_value = max((value for row in grid for value in row), default=0)
    letters = COLUMN_LETTERS.get(game_type, "")[:cols]
    lines = ["开局热力图 (颜色等级: '.' 最低 ... '@' 最高)"]
    lines.append("    " + " ".join(letters))
    for r in range(rows):
        cells = []
        for value in grid[r]:
            if value == 0 or max_value == 0:
                cells.append(HEAT_CHARS[0])
            else:
                index = max(1, round(value / max_value * (len(HEAT_CHARS) - 1)))
                cells.append(HEAT_CHARS[index])
        lines.append(f"{_row_label(game_type, r, rows):>3} " + " ".join(cells))
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # Player activity
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days, now=None):
        """Sliding window over the last `days` days (Frequency of RFM); returns [(name, count)]."""
        if now is None:
            now = time.time()
        window_start = now - float(days) * SECONDS_PER_DAY
        names = {row["player_id"]: row["name"] for row in self.db.query("SELECT player_id, name FROM players")}
        games = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time >= ?",
            (window_start,),
        )
        counts = Counter()
        for game in games:
            for pid in {game["player1_id"], game["player2_id"]}:
                counts[pid] += 1
        ranking = [(names.get(pid, str(pid)), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def _games_of(self, player_id, game_type=None, finished_only=True):
        pid = _to_id(player_id)
        sql = (
            "SELECT game_id, game_type, player1_id, player2_id, start_time, winner_id "
            "FROM games WHERE (player1_id = ? OR player2_id = ?)"
        )
        params = [pid, pid]
        if finished_only:
            sql += " AND status = 'finished'"
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.query(sql + " ORDER BY start_time", tuple(params))

    def _finished_games_of(self, player_id, game_type=None):
        return self._games_of(player_id, game_type, finished_only=True)

    def get_win_rate(self, player_id, game_type=None):
        pid = _to_id(player_id)
        games = self._games_of(pid, game_type, finished_only=False)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_label: win_rate}; period is 'weekly' or 'monthly'."""
        formats = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _to_id(player_id)
        buckets = {}
        for game in self._finished_games_of(pid, game_type):
            label = time.strftime(formats[period], time.localtime(game["start_time"]))
            wins_total = buckets.setdefault(label, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == pid:
                wins_total[0] += 1
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Opponent level: 'high' if the opponent's battle count >= median of all players, else 'low'."""
        pid = _to_id(player_id)
        counts = Counter()
        for row in self.db.query("SELECT player1_id, player2_id FROM games WHERE status = 'finished'"):
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
        result = {"high": None, "low": None}
        if not counts:
            return result
        values = sorted(counts.values())
        median = values[len(values) // 2]
        stats = {"high": [0, 0], "low": [0, 0]}
        for game in self._finished_games_of(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = "high" if counts.get(opponent, 0) >= median else "low"
            stats[level][1] += 1
            if game["winner_id"] == pid:
                stats[level][0] += 1
        for level, (wins, total) in stats.items():
            if total:
                result[level] = wins / total
        return result

    # ------------------------------------------------------------------
    # Behaviour analysis
    # ------------------------------------------------------------------
    def get_opening_heatmap(self, game_type, opening_moves=6):
        """Count placements (destination squares) over the first `opening_moves` moves."""
        rows_count, cols_count = BOARD_DIMENSIONS[game_type]
        grid = [[0] * cols_count for _ in range(rows_count)]
        for row in self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND status = 'finished'", (game_type,)
        ):
            for token in _split_moves(row["move_sequence"])[:opening_moves]:
                try:
                    parts = [int(x) for x in token.split(",")]
                except ValueError:
                    continue
                r, c = parts[-2], parts[-1]
                if 0 <= r < rows_count and 0 <= c < cols_count:
                    grid[r][c] += 1
        return grid

    def mine_frequent_sequences(self, game_type, length=2, min_support=2, top_n=10, opening_moves=10):
        """Contiguous frequent move-sequence mining over opening segments (SPMF-style support counting)."""
        support = Counter()
        for row in self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND status = 'finished'", (game_type,)
        ):
            tokens = _split_moves(row["move_sequence"])[:opening_moves]
            grams = {tuple(tokens[i:i + length]) for i in range(len(tokens) - length + 1)}
            support.update(grams)
        patterns = [(list(gram), count) for gram, count in support.items() if count >= min_support]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_n]

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def _write_csv(self, filepath, title, columns, descriptions, rows):
        directory = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(directory, exist_ok=True)
        with open(filepath, "w", newline="", encoding="utf-8") as handle:
            handle.write(f"# {title}\n")
            handle.write("# 字段说明:\n")
            for column in columns:
                handle.write(f"# {column}: {descriptions.get(column, '')}\n")
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(rows)
        return filepath

    def export_activity_csv(self, filepath, days=7):
        ranking = self.get_activity_ranking(days)
        columns = ["rank", "player_name", "battle_count"]
        descriptions = {
            "rank": "排名（按近期对局次数降序）",
            "player_name": "玩家名称",
            "battle_count": f"近{days}天参与对局次数",
        }
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(filepath, f"近{days}天活跃度排行", columns, descriptions, rows)

    def export_win_rate_csv(self, filepath):
        columns = ["player_id", "player_name", "game_type", "battles", "wins", "win_rate"]
        descriptions = {
            "player_id": "玩家ID",
            "player_name": "玩家名称",
            "game_type": "对局类型 (all/gomoku/xiangqi)",
            "battles": "对局总数",
            "wins": "胜场数",
            "win_rate": "胜率 (0-1)",
        }
        rows = []
        for player in self.db.query("SELECT player_id, name FROM players ORDER BY player_id"):
            for game_type in (None, "gomoku", "xiangqi"):
                games = self._games_of(player["player_id"], game_type, finished_only=False)
                wins = sum(1 for g in games if g["winner_id"] == player["player_id"])
                rate = wins / len(games) if games else 0.0
                rows.append((player["player_id"], player["name"], game_type or "all",
                             len(games), wins, round(rate, 4)))
        return self._write_csv(filepath, "玩家胜率统计", columns, descriptions, rows)

    def export_heatmap_csv(self, filepath, game_type):
        grid = self.get_opening_heatmap(game_type)
        rows_count = len(grid)
        letters = COLUMN_LETTERS[game_type]
        columns = ["position", "placement_count"]
        descriptions = {
            "position": "棋盘位置标签（列字母+行号）",
            "placement_count": "开局前6手中落子于该位置的次数",
        }
        rows = []
        for r, line in enumerate(grid):
            for c, value in enumerate(line):
                rows.append((f"{letters[c]}{_row_label(game_type, r, rows_count)}", value))
        return self._write_csv(filepath, f"{game_type} 开局热力图数据", columns, descriptions, rows)
