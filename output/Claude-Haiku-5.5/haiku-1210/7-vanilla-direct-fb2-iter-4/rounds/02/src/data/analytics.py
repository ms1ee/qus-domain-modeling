"""Data analysis center: activity ranking, win rates, opening mining, heatmap, CSV export."""
import csv
import os
import re
import time
from collections import Counter, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GRID_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_CHARS = " .:-=+*#%@"
_GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
_XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def _pid(value):
    """Accept a plain player_id or a Player-like object."""
    if value is None:
        return None
    return int(getattr(value, "player_id", value))


def _sliding_window_counts(events, window_seconds, end_time):
    """Count player appearances inside the window (end_time - window_seconds, end_time].

    events: iterable of (timestamp, player_id_tuple) sorted by timestamp.
    """
    window_start = end_time - window_seconds
    counts = Counter()
    window = deque()
    for timestamp, players in events:
        if timestamp > end_time:
            break
        window.append((timestamp, players))
        for pid in players:
            counts[pid] += 1
        while window and window[0][0] < window_start:
            _, expired = window.popleft()
            for pid in expired:
                counts[pid] -= 1
    return counts


def _destination(game_type, token):
    """Return the (row, col) a move token places a piece on, or None."""
    if game_type == "gomoku":
        match = _GOMOKU_TOKEN.match(token.upper())
        if not match:
            return None
        return int(match.group(2)) - 1, ord(match.group(1)) - 65
    match = _XIANGQI_TOKEN.match(token.lower())
    if not match:
        return None
    return int(match.group(4)), ord(match.group(3)) - 97


def _opponent_level(rate):
    if rate >= 0.6:
        return "strong"
    if rate >= 0.4:
        return "medium"
    return "weak"


def render_heatmap(grid, game_type="gomoku"):
    """Render a count grid as an ASCII heatmap."""
    max_value = max((max(row) for row in grid if row), default=0)
    if max_value == 0:
        return "(暂无开局数据)"
    rows, cols = len(grid), len(grid[0])
    if game_type == "gomoku":
        col_labels = [chr(65 + c) for c in range(cols)]
        row_labels = [str(r + 1) for r in range(rows)]
    else:
        col_labels = [chr(97 + c) for c in range(cols)]
        row_labels = [str(r) for r in range(rows)]
    top_level = len(HEAT_CHARS) - 1
    label_width = max(len(label) for label in row_labels)
    lines = [" " * (label_width + 1) + "".join(f"{label} " for label in col_labels)]
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = grid[r][c]
            if value <= 0:
                level = 0
            else:
                level = max(1, int(value * top_level / max_value))
            cells.append(HEAT_CHARS[level] * 1 + " ")
        lines.append(f"{row_labels[r]:>{label_width}} " + "".join(cells))
    lines.append(f"图例: '{HEAT_CHARS[0]}'=0 ... '{HEAT_CHARS[-1]}'=最高频 (最大值 {max_value})")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes player activity, win rates, opening behavior and exports."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ---- helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _played_games(self, player_id, game_type=None):
        """All non-abandoned battles the player took part in."""
        pid = _pid(player_id)
        sql = (
            "SELECT * FROM games WHERE status != 'abandoned' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [pid, pid]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db.fetchall(sql, tuple(params))

    def _finished_games(self, player_id, game_type=None):
        pid = _pid(player_id)
        sql = (
            "SELECT * FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [pid, pid]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time"
        return self.db.fetchall(sql, tuple(params))

    def _games_of_type(self, game_type):
        return self.db.fetchall(
            "SELECT * FROM games WHERE game_type = ? AND status != 'abandoned' "
            "ORDER BY start_time",
            (game_type,),
        )

    @staticmethod
    def _tokens(row):
        return [token for token in (row["move_sequence"] or "").split() if token]

    # ---- activity
    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the last `days` days, descending."""
        end_time = int(time.time())
        rows = self.db.fetchall(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE status != 'abandoned' ORDER BY start_time"
        )
        events = [
            (row["start_time"], (row["player1_id"], row["player2_id"])) for row in rows
        ]
        counts = _sliding_window_counts(events, int(days) * SECONDS_PER_DAY, end_time)
        ranking = [
            (name, max(0, counts.get(pid, 0))) for pid, name in self._player_names().items()
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---- win rates
    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = self._played_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period label: win rate}. period is 'weekly' or 'monthly'."""
        pid = _pid(player_id)
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = {}
        for game in self._finished_games(pid, game_type):
            timestamp = game["end_time"] or game["start_time"]
            label = datetime.fromtimestamp(timestamp).strftime(fmt)
            wins, total = stats.get(label, (0, 0))
            wins += 1 if game["winner_id"] == pid else 0
            stats[label] = (wins, total + 1)
        return {label: wins / total for label, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {'strong'|'medium'|'weak': win rate} grouped by opponent level."""
        pid = _pid(player_id)
        stats = {"strong": [0, 0], "medium": [0, 0], "weak": [0, 0]}
        for game in self._finished_games(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = _opponent_level(self.get_win_rate(opponent, game_type))
            stats[level][1] += 1
            if game["winner_id"] == pid:
                stats[level][0] += 1
        return {
            level: wins / total for level, (wins, total) in stats.items() if total > 0
        }

    def get_win_rate_summary(self):
        """Rows of dicts: player_id, player_name, game_type, total_games, wins, win_rate."""
        summary = []
        names = self._player_names()
        for pid, name in names.items():
            for game_type in (None, "gomoku", "xiangqi"):
                games = self._played_games(pid, game_type)
                wins = sum(1 for g in games if g["winner_id"] == pid)
                total = len(games)
                summary.append(
                    {
                        "player_id": pid,
                        "player_name": name,
                        "game_type": game_type or "all",
                        "total_games": total,
                        "wins": wins,
                        "win_rate": round(wins / total, 4) if total else 0.0,
                    }
                )
        return summary

    # ---- behavior analysis
    def get_opening_heatmap(self, game_type="gomoku", first_n=10):
        """Count how often each cell receives a move among the first `first_n` moves."""
        rows, cols = GRID_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self._games_of_type(game_type):
            for token in self._tokens(game)[:first_n]:
                cell = _destination(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return grid

    def get_opening_patterns(self, game_type="gomoku", min_support=2, max_len=3, prefix_moves=10):
        """Frequent move subsequences in openings (PrefixSpan-style).

        Returns [(pattern tuple, support)] where support is the number of games
        containing the pattern as a subsequence of the opening prefix.
        """
        sequences = [self._tokens(row)[:prefix_moves] for row in self._games_of_type(game_type)]
        sequences = [seq for seq in sequences if seq]
        results = []

        def grow(prefix, projected):
            if len(prefix) >= max_len:
                return
            counts = Counter()
            for seq_idx, pos in projected:
                for item in set(sequences[seq_idx][pos + 1:]):
                    counts[item] += 1
            for item in sorted(counts):
                support = counts[item]
                if support < min_support:
                    continue
                new_projected = []
                for seq_idx, pos in projected:
                    seq = sequences[seq_idx]
                    for j in range(pos + 1, len(seq)):
                        if seq[j] == item:
                            new_projected.append((seq_idx, j))
                            break
                pattern = prefix + (item,)
                results.append((pattern, support))
                grow(pattern, new_projected)

        grow((), [(i, -1) for i in range(len(sequences))])
        results.sort(key=lambda entry: (-entry[1], -len(entry[0]), entry[0]))
        return results

    # ---- export
    def export_csv(self, path, days=7):
        """Export ranking, win rates and opening patterns to CSV with field descriptions."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            handle.write("# Section 1: 活跃度排行（滑动窗口）\n")
            handle.write(
                "# 字段说明: player_name=玩家名称; battle_count=最近%d天参与对局次数\n" % int(days)
            )
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow([name, count])
            handle.write("\n")

            handle.write("# Section 2: 胜率统计\n")
            handle.write(
                "# 字段说明: player_id=玩家编号; player_name=玩家名称; game_type=游戏类型(all为全部); "
                "total_games=对局数; wins=获胜场次; win_rate=胜率(0-1)\n"
            )
            writer.writerow(["player_id", "player_name", "game_type", "total_games", "wins", "win_rate"])
            for item in self.get_win_rate_summary():
                writer.writerow(
                    [
                        item["player_id"],
                        item["player_name"],
                        item["game_type"],
                        item["total_games"],
                        item["wins"],
                        "%.4f" % item["win_rate"],
                    ]
                )
            handle.write("\n")

            handle.write("# Section 3: 开局高频走法序列\n")
            handle.write(
                "# 字段说明: game_type=游戏类型; pattern=按顺序出现的走法序列(以>分隔); "
                "support=包含该序列的对局数\n"
            )
            writer.writerow(["game_type", "pattern", "support"])
            for game_type in ("gomoku", "xiangqi"):
                for pattern, support in self.get_opening_patterns(game_type):
                    writer.writerow([game_type, ">".join(pattern), support])
        return path
