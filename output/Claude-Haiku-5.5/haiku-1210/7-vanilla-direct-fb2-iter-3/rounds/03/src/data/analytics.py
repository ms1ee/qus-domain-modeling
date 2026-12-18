"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
HEAT_SHADES = " .:-=+*#%@"
TOKEN_PATTERN = re.compile(r"^([A-O])(\d{1,2})$")


def parse_gomoku_token(token):
    """Convert a gomoku move token such as 'H8' into a 0-based (row, col) pair."""
    match = TOKEN_PATTERN.match(token.strip().upper())
    if not match:
        return None
    row = int(match.group(2)) - 1
    col = COLUMN_LABELS.index(match.group(1))
    if 0 <= row < BOARD_SIZE:
        return row, col
    return None


def _pid(player):
    """Accept either a Player object or a raw player id."""
    return getattr(player, "player_id", player)


class AnalyticsCenter:
    """Statistics over stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -----
    def _games(self, game_type=None):
        return self.db_manager.list_games(game_type=game_type)

    def _participated(self, player_id, game_type=None):
        pid = _pid(player_id)
        return [g for g in self._games(game_type)
                if pid in (g["player1_id"], g["player2_id"])]

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles started in the last `days` days.

        Uses a sliding time window over battles sorted by start time.
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        games = sorted(self._games(), key=lambda g: (g["start_time"], g["game_id"]))
        counts = Counter()
        names = {}
        window = deque()

        def expire():
            while window and window[0]["start_time"] < window_start:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1

        for g in games:
            names[g["player1_id"]] = g["player1_name"] or f"玩家{g['player1_id']}"
            names[g["player2_id"]] = g["player2_name"] or f"玩家{g['player2_id']}"
            if g["start_time"] > now:
                continue
            window.append(g)
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
            expire()
        expire()

        result = [(names[pid], n) for pid, n in counts.items() if n > 0 and pid in names]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all recorded battles of the player (0.0 if none)."""
        pid = _pid(player_id)
        games = self._participated(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Return {period_key: win_rate}. period is 'week' or 'month'."""
        if period not in ("week", "month"):
            raise ValueError("period must be 'week' or 'month'")
        pid = _pid(player_id)
        fmt = "%Y-W%W" if period == "week" else "%Y-%m"
        buckets = {}
        for g in self._participated(pid, game_type):
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            stat = buckets.setdefault(key, [0, 0])
            stat[1] += 1
            if g["winner_id"] == pid:
                stat[0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return win rates grouped by opponent level: 'high', 'medium', 'low'.

        Opponent level is derived from the opponent's overall win rate:
        >= 0.6 high, >= 0.4 medium, otherwise low (no history counts as medium).
        """
        overall = {}
        for g in self._games(game_type):
            for pid in (g["player1_id"], g["player2_id"]):
                stat = overall.setdefault(pid, [0, 0])
                stat[1] += 1
                if g["winner_id"] == pid:
                    stat[0] += 1

        def level_of(pid):
            wins, total = overall.get(pid, [0, 0])
            if total == 0:
                return "medium"
            rate = wins / total
            if rate >= 0.6:
                return "high"
            if rate >= 0.4:
                return "medium"
            return "low"

        pid = _pid(player_id)
        result = {"high": [0, 0], "medium": [0, 0], "low": [0, 0]}
        for g in self._participated(pid, game_type):
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            stat = result[level_of(opponent)]
            stat[1] += 1
            if g["winner_id"] == pid:
                stat[0] += 1
        return {level: (wins / total if total else 0.0)
                for level, (wins, total) in result.items()}

    # ----- behaviour analysis -----
    def get_frequent_sequences(self, game_type="gomoku", length=2, min_support=2,
                               top_k=10, opening_moves=None):
        """Mine frequent contiguous move patterns (sequence pattern mining).

        Support is the number of games containing the pattern. Returns a list of
        (tuple_of_moves, support) sorted by support, then length.
        """
        support = Counter()
        for g in self.db_manager.list_games(game_type=game_type):
            tokens = g["move_sequence"].split()
            if opening_moves:
                tokens = tokens[:opening_moves]
            seen = set()
            for n in range(2, length + 1):
                for i in range(len(tokens) - n + 1):
                    seen.add(tuple(tokens[i:i + n]))
            support.update(seen)
        items = [(seq, cnt) for seq, cnt in support.items() if cnt >= min_support]
        items.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return items[:top_k]

    def get_opening_heatmap(self, opening_moves=10):
        """Count how often each gomoku intersection is used in the first moves of games."""
        matrix = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for g in self.db_manager.list_games(game_type="gomoku"):
            tokens = g["move_sequence"].split()[:opening_moves]
            for token in tokens:
                pos = parse_gomoku_token(token)
                if pos is not None:
                    matrix[pos[0]][pos[1]] += 1
        return matrix

    @staticmethod
    def render_heatmap(matrix):
        """Render a count matrix as an ASCII heatmap string."""
        max_value = max((max(row) for row in matrix), default=0)
        lines = ["    " + "".join(f"{ch:>2}" for ch in COLUMN_LABELS)]
        levels = len(HEAT_SHADES) - 1
        for r, row in enumerate(matrix):
            cells = []
            for value in row:
                if max_value == 0 or value == 0:
                    shade = HEAT_SHADES[0]
                else:
                    shade = HEAT_SHADES[min(levels, 1 + int((value / max_value) * (levels - 1)))]
                cells.append(shade * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        lines.append(f"图例: '{HEAT_SHADES[0]}'=0 ... '{HEAT_SHADES[-1]}'=最高频次({max_value})")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, days=7, game_type=None):
        """Export analysis results to CSV. Returns the number of data rows written."""
        rows = []
        for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
            rows.append(["activity_ranking", f"rank_{rank}:{name}", count,
                         f"最近{days}天内参与对局次数（滑动窗口统计）"])
        for player in self.db_manager.list_players():
            pid, name = player["player_id"], player["name"]
            rate = self.get_win_rate(pid, game_type)
            rows.append(["win_rate", name, f"{rate:.4f}",
                         "胜率 = 胜场 / 对局总数（0~1）"])
            for level, level_rate in self.get_win_rate_by_opponent_level(pid, game_type).items():
                rows.append(["win_rate_by_opponent_level", f"{name}|{level}",
                             f"{level_rate:.4f}", "按对手水平分组的胜率"])
        for seq, support in self.get_frequent_sequences(game_type or "gomoku"):
            rows.append(["frequent_sequence", " ".join(seq), support,
                         "高频连续走法模式，value 为出现的对局数（支持度）"])

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["metric", "dimension", "value", "description"])
            writer.writerows(rows)
        return len(rows)
