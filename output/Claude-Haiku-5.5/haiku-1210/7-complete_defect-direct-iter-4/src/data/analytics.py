"""Player activity, win-rate, opening pattern analysis and CSV export."""
import bisect
import time
from collections import defaultdict

from data.sequence_mining import prefixspan
from game.gomoku import BOARD_SIZE, parse_gomoku_position
from utils.export import write_csv

SECONDS_PER_DAY = 86400
HEAT_SHADES = " .:-=+*#%@"


def render_heatmap(grid):
    """Render a 2D count grid as an ASCII heatmap."""
    size = len(grid)
    max_value = max((max(row) for row in grid), default=0) or 1
    top_index = len(HEAT_SHADES) - 1
    lines = ["Opening Heatmap (move frequency per intersection)"]
    lines.append("   " + "".join(f"{chr(65 + c):<2}" for c in range(size)))
    for r in range(size):
        cells = []
        for c in range(size):
            level = round(grid[r][c] / max_value * top_index)
            cells.append(HEAT_SHADES[level] * 2)
        lines.append(f"{r + 1:>2} " + "".join(cells))
    lines.append(f"Legend: '{HEAT_SHADES[0]}' = 0 ... '{HEAT_SHADES[-1]}' = max ({max_value})")
    return "\n".join(lines)


def _count_in_window(times, days, now):
    """Sliding window count of timestamps in [now - days, now]."""
    window_start = now - int(days) * SECONDS_PER_DAY
    low = bisect.bisect_left(times, window_start)
    high = bisect.bisect_right(times, now)
    return high - low


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------ helpers
    def _player_name(self, player_id):
        player = self.db.get_player(player_id)
        return player["name"] if player else f"玩家#{player_id}"

    def _start_times_by_player(self):
        timeline = defaultdict(list)
        for game in sorted(self.db.list_games(), key=lambda g: g["start_time"]):
            for pid in (game["player1_id"], game["player2_id"]):
                timeline[pid].append(game["start_time"])
        return timeline

    def _finished_games(self, player_id, game_type=None):
        return [
            g
            for g in self.db.list_finished_games()
            if player_id in (g["player1_id"], g["player2_id"])
            and (game_type is None or g["game_type"] == game_type)
        ]

    @staticmethod
    def _wins(games, player_id):
        return sum(1 for g in games if g["winner_id"] == player_id)

    # ---------------------------------------------------------- activity
    def get_activity_ranking(self, days, now=None):
        """Return [(player name, battle count)] for battles within the last `days`."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = int(time.time()) if now is None else int(now)
        ranking = []
        for pid, times in self._start_times_by_player().items():
            count = _count_in_window(times, days, now)
            if count > 0:
                ranking.append((self._player_name(pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------------------------------------------------- win rate
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        return self._wins(games, player_id) / len(games)

    def get_win_rate_by_period(self, player_id, period, game_type=None):
        """Return {period_key: win_rate}; period is 'week' or 'month'."""
        if period == "week":
            fmt = "%G-W%V"
        elif period == "month":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'week' or 'month'")
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            wins_total = buckets.setdefault(key, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == player_id:
                wins_total[0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def _opponent_level(self, opponent_id):
        games = self._finished_games(opponent_id, None)
        if not games:
            return "未定级"
        rate = self._wins(games, opponent_id) / len(games)
        if rate >= 0.6:
            return "高级"
        if rate >= 0.4:
            return "中级"
        return "初级"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent_level: win_rate}; levels come from opponent's overall win rate."""
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            opponent = (
                game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            )
            level = self._opponent_level(opponent)
            wins_total = buckets.setdefault(level, [0, 0])
            wins_total[1] += 1
            if game["winner_id"] == player_id:
                wins_total[0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ---------------------------------------------------- opening analysis
    def get_opening_heatmap(self, game_type="gomoku", opening_length=3, min_support=2, top_k=10):
        """Mine frequent opening sequences and build an ASCII heatmap."""
        if game_type != "gomoku":
            raise ValueError("开局热力图目前仅支持五子棋")
        sequences = []
        for game in self.db.list_games():
            if game["game_type"] != game_type:
                continue
            moves = [m for m in game["move_sequence"].split(";") if m]
            if moves:
                sequences.append(tuple(moves[:opening_length]))

        patterns = prefixspan(sequences, min_support, max_length=opening_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        top = patterns[:top_k]

        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for sequence in sequences:
            for text in sequence:
                pos = parse_gomoku_position(text, BOARD_SIZE)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1

        return {
            "patterns": [(list(pattern), support) for pattern, support in top],
            "grid": grid,
            "ascii": render_heatmap(grid),
            "sequences_count": len(sequences),
        }

    # ------------------------------------------------------------- export
    def export_summary_csv(self, path, days=7, now=None):
        """Export per-player analysis results to CSV; returns the written path."""
        now = int(time.time()) if now is None else int(now)
        timeline = self._start_times_by_player()
        rows = []
        for player in self.db.list_players():
            pid = player["player_id"]
            times = timeline.get(pid, [])
            finished = self._finished_games(pid, None)
            wins = self._wins(finished, pid)
            rate = wins / len(finished) if finished else 0.0
            rows.append(
                [
                    pid,
                    player["name"],
                    len(times),
                    len(finished),
                    wins,
                    f"{rate:.4f}",
                    _count_in_window(times, days, now),
                ]
            )
        header = [
            "player_id",
            "player_name",
            "total_battles",
            "finished_battles",
            "wins",
            "win_rate",
            f"activity_{days}d",
        ]
        descriptions = [
            ("player_id", "玩家编号（数据库自增ID）"),
            ("player_name", "玩家名称"),
            ("total_battles", "总对局数（含未完成对局）"),
            ("finished_battles", "已完成对局数"),
            ("wins", "胜场数"),
            ("win_rate", "胜率，取值范围0到1"),
            (f"activity_{days}d", f"近{days}日对战次数（滑动窗口统计）"),
        ]
        return write_csv(path, header, rows, descriptions)
