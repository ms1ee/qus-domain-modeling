"""Data analysis center: activity ranking, win rates, sequence mining, heatmap, CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEATMAP_RAMP = ".:-=+*#%@"
OPPONENT_LEVELS = (
    ("新手(<5局)", 0, 4),
    ("进阶(5-19局)", 5, 19),
    ("高手(20局以上)", 20, float("inf")),
)
GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([A-I])(\d)>([A-I])(\d)$")


def parse_heatmap_position(game_type, token):
    """Return (row, col) for the destination of a move token, or None."""
    if game_type == "gomoku":
        match = GOMOKU_TOKEN.match(token)
        if not match:
            return None
        return int(match.group(2)) - 1, COLUMN_LETTERS.index(match.group(1))
    match = XIANGQI_TOKEN.match(token)
    if not match:
        return None
    return int(match.group(4)), COLUMN_LETTERS.index(match.group(3))


def prefixspan(sequences, min_support=2, max_length=3):
    """Mine frequent sequential patterns (PrefixSpan, SPMF-style).

    Returns a list of (pattern_tuple, support) sorted by support descending.
    """
    if min_support < 1:
        raise ValueError("min_support must be >= 1")
    results = []

    def grow(projections, prefix):
        counts = Counter()
        for seq, start in projections:
            counts.update(set(seq[start:]))
        for token, support in counts.items():
            if support < min_support:
                continue
            pattern = prefix + (token,)
            results.append((pattern, support))
            if len(pattern) >= max_length:
                continue
            new_projections = []
            for seq, start in projections:
                for idx in range(start, len(seq)):
                    if seq[idx] == token:
                        new_projections.append((seq, idx + 1))
                        break
            grow(new_projections, pattern)

    grow([(tuple(seq), 0) for seq in sequences if seq], ())
    results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
    return results


def render_heatmap(grid, game_type="gomoku"):
    """Render a 2D count grid as an ASCII heatmap."""
    if not grid or not grid[0]:
        return "(暂无数据)"
    peak = max(max(row) for row in grid)
    cols = len(grid[0])
    letters = COLUMN_LETTERS[:cols]

    def level(value):
        if value <= 0 or peak <= 0:
            return HEATMAP_RAMP[0]
        idx = 1 + min(len(HEATMAP_RAMP) - 2, int(value / peak * (len(HEATMAP_RAMP) - 1)))
        return HEATMAP_RAMP[min(idx, len(HEATMAP_RAMP) - 1)]

    lines = ["开局热力图（落点频次，字符越密集出现越频繁）", "    " + " ".join(letters)]
    for r, row in enumerate(grid):
        label = r + 1 if game_type == "gomoku" else r
        cells = " ".join(level(value) for value in row)
        lines.append(f"{label:>3} {cells}")
    lines.append(f"图例: '.'=0次, 最高频='@' (峰值 {peak} 次)")
    return "\n".join(lines)


def export_csv(path, title, columns, rows):
    """Export rows to CSV with a field-description header.

    columns: list of (field_name, description). rows: iterable of sequences.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        fh.write(f"# {title}\n")
        fh.write("# 字段说明:\n")
        for name, description in columns:
            fh.write(f"# {name}: {description}\n")
        writer = csv.writer(fh)
        writer.writerow([name for name, _ in columns])
        for row in rows:
            writer.writerow(row)
    return path


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----------------------------------------------------------
    def _player_names(self):
        return {p["id"]: p["name"] for p in self.db.list_players()}

    def _finished_games_for(self, player_id, game_type=None):
        return [
            g for g in self.db.list_games(game_type=game_type, status="finished")
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _opponent_of(game, player_id):
        return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]

    @staticmethod
    def _opponent_level(battle_count):
        for label, low, high in OPPONENT_LEVELS:
            if low <= battle_count <= high:
                return label
        return OPPONENT_LEVELS[-1][0]

    # ----- activity ranking (sliding window) ---------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle count per player within the last `days` days.

        Uses a sliding window over battle start times (Frequency of RFM).
        Every recorded battle is considered; the window end is the later of
        `now` and the latest recorded start time, so no recent battle is lost.
        Returns a list of (player name, battle count), most active first.
        """
        now = time.time() if now is None else float(now)
        window = days * SECONDS_PER_DAY
        events = []
        for game in self.db.list_games():
            ts = game["start_time"]
            events.append((ts, game["player1_id"]))
            events.append((ts, game["player2_id"]))
        events.sort()
        window_end = max([now] + [ts for ts, _ in events])

        window_queue = deque()
        counts = Counter()
        for ts, pid in events:
            window_queue.append((ts, pid))
            counts[pid] += 1
            while window_queue and window_queue[0][0] < ts - window:
                _, old_pid = window_queue.popleft()
                counts[old_pid] -= 1
        while window_queue and window_queue[0][0] < window_end - window:
            _, old_pid = window_queue.popleft()
            counts[old_pid] -= 1

        names = self._player_names()
        ranking = [
            (names.get(pid, f"玩家#{pid}"), count)
            for pid, count in counts.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ---------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Win rate per week ('%G-W%V') or month ('%Y-%m')."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = defaultdict(lambda: [0, 0])
        for game in self._finished_games_for(player_id, game_type):
            ts = game["end_time"] or game["start_time"]
            dt = datetime.fromtimestamp(ts)
            key = dt.strftime("%G-W%V") if period == "weekly" else dt.strftime("%Y-%m")
            stats[key][1] += 1
            if game["winner_id"] == player_id:
                stats[key][0] += 1
        return {key: (wins / total if total else 0.0) for key, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent experience level (finished battles)."""
        battles = Counter()
        for game in self.db.list_games(status="finished"):
            battles[game["player1_id"]] += 1
            battles[game["player2_id"]] += 1
        stats = {label: [0, 0] for label, _, _ in OPPONENT_LEVELS}
        for game in self._finished_games_for(player_id, game_type):
            opponent = self._opponent_of(game, player_id)
            label = self._opponent_level(battles[opponent])
            stats[label][1] += 1
            if game["winner_id"] == player_id:
                stats[label][0] += 1
        return {label: (wins / total if total else 0.0) for label, (wins, total) in stats.items()}

    # ----- sequence mining & heatmap -----------------------------------------
    def get_opening_sequences(self, game_type=None, prefix_len=10):
        sequences = []
        for game in self.db.list_games(game_type=game_type, status="finished"):
            tokens = [t for t in game["move_sequence"].split(";") if t][:prefix_len]
            if tokens:
                sequences.append(tokens)
        return sequences

    def mine_frequent_sequences(self, game_type=None, min_support=2, max_length=3, prefix_len=10):
        return prefixspan(
            self.get_opening_sequences(game_type, prefix_len),
            min_support=min_support,
            max_length=max_length,
        )

    def get_opening_heatmap(self, game_type="gomoku", prefix_len=10):
        if game_type not in BOARD_SHAPES:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        rows, cols = BOARD_SHAPES[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for sequence in self.get_opening_sequences(game_type, prefix_len):
            for token in sequence:
                pos = parse_heatmap_position(game_type, token)
                if pos is not None:
                    r, c = pos
                    if 0 <= r < rows and 0 <= c < cols:
                        grid[r][c] += 1
        return grid

    # ----- CSV exports -------------------------------------------------------
    def player_summary(self):
        """One dict per player with overall and per-game-type statistics."""
        summary = []
        for player in self.db.list_players():
            pid = player["id"]
            games = self._finished_games_for(pid)
            battles = len(games)
            wins = sum(1 for g in games if g["winner_id"] == pid)
            summary.append({
                "player_id": pid,
                "player_name": player["name"],
                "battles": battles,
                "wins": wins,
                "win_rate": round(wins / battles, 4) if battles else 0.0,
                "gomoku_win_rate": round(self.get_win_rate(pid, "gomoku"), 4),
                "xiangqi_win_rate": round(self.get_win_rate(pid, "xiangqi"), 4),
            })
        return summary

    def export_player_summary(self, path):
        columns = [
            ("player_id", "玩家ID"),
            ("player_name", "玩家名称"),
            ("battles", "已完成对局数"),
            ("wins", "胜场数"),
            ("win_rate", "总胜率(0-1)"),
            ("gomoku_win_rate", "五子棋胜率(0-1)"),
            ("xiangqi_win_rate", "象棋胜率(0-1)"),
        ]
        rows = [
            [s["player_id"], s["player_name"], s["battles"], s["wins"],
             s["win_rate"], s["gomoku_win_rate"], s["xiangqi_win_rate"]]
            for s in self.player_summary()
        ]
        return export_csv(path, "玩家胜率汇总", columns, rows)

    def export_activity_ranking(self, path, days=7):
        columns = [
            ("rank", "排名"),
            ("player_name", "玩家名称"),
            ("battle_count", f"最近{days}天对局次数"),
        ]
        rows = [
            [index + 1, name, count]
            for index, (name, count) in enumerate(self.get_activity_ranking(days))
        ]
        return export_csv(path, f"最近{days}天活跃度排行", columns, rows)
