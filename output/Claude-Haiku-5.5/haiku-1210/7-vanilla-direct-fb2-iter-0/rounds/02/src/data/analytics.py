"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import os
import time
from collections import Counter, defaultdict, deque

from game.gomoku import GOMOKU_COLS, GOMOKU_SIZE, parse_gomoku_position
from game.xiangqi import XIANGQI_COLS, XIANGQI_FILES, XIANGQI_ROWS, parse_xiangqi_move

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ":-=+*#%@"
EMPTY_HEAT = "."
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
    "all": None,
    "全部": None,
}


def normalize_player_id(value):
    """Accept a player ID or any object exposing a player_id attribute."""
    if value is None:
        return None
    if hasattr(value, "player_id"):
        return int(value.player_id)
    return int(value)


def normalize_game_type(value):
    """Return 'gomoku', 'xiangqi' or None (all types)."""
    if value is None:
        return None
    if hasattr(value, "game_type"):
        value = value.game_type
    key = str(value).strip().lower() if not isinstance(value, str) or value.isascii() else value.strip()
    if key in GAME_TYPE_ALIASES:
        return GAME_TYPE_ALIASES[key]
    if isinstance(value, str) and value.strip() in GAME_TYPE_ALIASES:
        return GAME_TYPE_ALIASES[value.strip()]
    raise ValueError(f"unknown game type: {value!r}")


def opponent_level(finished_games):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "expert"


def sliding_window_count(timestamps, window_seconds, end_time):
    """Count timestamps inside the window (end_time - window_seconds, end_time].

    A deque-based sliding window: timestamps are scanned in ascending order,
    entries that fall out of the window are evicted from the front.
    """
    window = deque()
    for ts in sorted(timestamps):
        if ts > end_time:
            break
        window.append(ts)
    cutoff = end_time - window_seconds
    while window and window[0] <= cutoff:
        window.popleft()
    return len(window)


def prefixspan(sequences, min_support, max_length):
    """Mine frequent (not necessarily contiguous) sub-sequences with PrefixSpan.

    Returns a list of (pattern_tuple, support) tuples.
    """
    results = []

    def mine(prefix, projected):
        counts = Counter()
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item, support in counts.items():
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) < max_length:
                new_projected = []
                for seq_index, pos in projected:
                    seq = sequences[seq_index]
                    for j in range(pos, len(seq)):
                        if seq[j] == item:
                            new_projected.append((seq_index, j + 1))
                            break
                mine(pattern, new_projected)

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Provides statistical analysis over the battle records stored in the database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.fetch_all(
            "SELECT player_id, name FROM players ORDER BY player_id")}

    def _finished_games(self, player_id=None, game_type=None):
        """Completed battles: status 'finished' or a recorded winner."""
        pid = normalize_player_id(player_id)
        gt = normalize_game_type(game_type)
        sql = "SELECT * FROM games WHERE (status = 'finished' OR winner_id IS NOT NULL)"
        params = []
        if pid is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([pid, pid])
        if gt:
            sql += " AND game_type = ?"
            params.append(gt)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    @staticmethod
    def _summarize(rows, player_id):
        pid = normalize_player_id(player_id)
        games = len(rows)
        wins = sum(1 for row in rows if row["winner_id"] == pid)
        rate = wins / games if games else 0.0
        return {"games": games, "wins": wins, "win_rate": rate}

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for the last `days` days, sorted descending.

        When `now` is not given, the window is anchored to the most recent battle
        recorded in the database (falling back to the current time if none exist).
        Every registered player is listed, including players with zero battles.
        """
        names = self._player_names()
        all_rows = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games"
        )
        if now is None:
            if all_rows:
                now = max(int(row["start_time"]) for row in all_rows)
            else:
                now = int(time.time())
        now = int(now)
        timestamps = defaultdict(list)
        for row in all_rows:
            if row["start_time"] > now:
                continue
            timestamps[row["player1_id"]].append(row["start_time"])
            if row["player2_id"] != row["player1_id"]:
                timestamps[row["player2_id"]].append(row["start_time"])
        ranking = []
        for pid, name in names.items():
            count = sliding_window_count(timestamps.get(pid, []), days * SECONDS_PER_DAY, now)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        return self._summarize(self._finished_games(player_id, game_type), player_id)["win_rate"]

    def get_win_rate_summary(self, player_id, game_type=None):
        return self._summarize(self._finished_games(player_id, game_type), player_id)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: {"games", "wins", "win_rate"}} for weekly or monthly buckets."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = normalize_player_id(player_id)
        buckets = defaultdict(list)
        for row in self._finished_games(pid, game_type):
            ts = row["end_time"] or row["start_time"]
            if period == "weekly":
                key = time.strftime("%Y-W%W", time.localtime(ts))
            else:
                key = time.strftime("%Y-%m", time.localtime(ts))
            buckets[key].append(row)
        return {key: self._summarize(rows, pid) for key, rows in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: {"games", "wins", "win_rate"}} grouped by opponent experience."""
        pid = normalize_player_id(player_id)
        counts = Counter()
        for row in self._finished_games(None, None):
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
        buckets = defaultdict(list)
        for row in self._finished_games(pid, game_type):
            opponent = row["player2_id"] if row["player1_id"] == pid else row["player1_id"]
            buckets[opponent_level(counts[opponent])].append(row)
        return {level: self._summarize(buckets[level], pid)
                for level in OPPONENT_LEVELS if level in buckets}

    # ----- sequence mining -----
    def get_frequent_move_sequences(self, game_type, opening_length=8, min_support=2, max_length=3):
        """Mine frequent move patterns from the openings of finished battles."""
        sequences = []
        for row in self._finished_games(None, game_type):
            tokens = (row["move_sequence"] or "").split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        patterns = prefixspan(sequences, min_support, max_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    # ----- heatmap -----
    @staticmethod
    def _board_dims(game_type):
        if game_type == "gomoku":
            return GOMOKU_SIZE, GOMOKU_SIZE
        return XIANGQI_ROWS, XIANGQI_COLS

    @staticmethod
    def _token_to_square(game_type, token):
        try:
            if game_type == "gomoku":
                return parse_gomoku_position(token)
            parsed = parse_xiangqi_move(token)
            return parsed[1] if parsed else None
        except (ValueError, IndexError):
            return None

    def get_opening_heatmap(self, game_type, opening_moves=10):
        """Count how often each square is played within the first moves of finished games."""
        gt = normalize_game_type(game_type) or "gomoku"
        rows, cols = self._board_dims(gt)
        counts = [[0] * cols for _ in range(rows)]
        for row in self._finished_games(None, gt):
            for token in (row["move_sequence"] or "").split()[:opening_moves]:
                square = self._token_to_square(gt, token)
                if square is not None:
                    r, c = square
                    if 0 <= r < rows and 0 <= c < cols:
                        counts[r][c] += 1
        return counts

    def render_opening_heatmap(self, game_type, opening_moves=10):
        gt = normalize_game_type(game_type) or "gomoku"
        counts = self.get_opening_heatmap(gt, opening_moves)
        max_count = max(max(row) for row in counts)
        if max_count == 0:
            return "暂无足够的已完成对局数据生成开局热力图。"
        if gt == "gomoku":
            letters = list(GOMOKU_COLS)
            labels = [str(i + 1) for i in range(len(counts))]
            title = "五子棋"
        else:
            letters = list(XIANGQI_FILES)
            labels = [str(i) for i in range(len(counts))]
            title = "中国象棋"
        label_width = max(len(label) for label in labels)
        levels = len(HEAT_LEVELS)
        lines = [f"开局热力图（{title}，前{opening_moves}手落点）"]
        lines.append(" " * (label_width + 1) + " ".join(letters))
        for i, row in enumerate(counts):
            cells = []
            for count in row:
                if count == 0:
                    cells.append(EMPTY_HEAT)
                else:
                    index = min(levels - 1, count * levels // (max_count + 1))
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{labels[i].rjust(label_width)} " + " ".join(cells))
        lines.append(f"图例: '.'=0次  ':' 低频 ... '@' 高频 (最大次数={max_count})")
        return "\n".join(lines)

    # ----- export -----
    REPORT_DESCRIPTIONS = {
        "activity": [
            ("rank", "排名（按统计窗口内对局数降序）"),
            ("player_name", "玩家名称"),
            ("battle_count", "窗口内参与的对局数"),
        ],
        "win_rate": [
            ("player_id", "玩家ID"),
            ("player_name", "玩家名称"),
            ("game_type", "对局类型（all/gomoku/xiangqi）"),
            ("finished_games", "已完成对局数"),
            ("wins", "胜场数"),
            ("win_rate", "胜率（0-1）"),
        ],
        "openings": [
            ("pattern", "高频走法序列（以 -> 连接）"),
            ("support", "出现的对局数"),
            ("length", "序列长度"),
        ],
        "heatmap": [
            ("row", "行号（五子棋为1-15，象棋为0-9）"),
            ("columns", "各列的落点次数"),
        ],
    }

    def export_csv(self, file_path, report="activity", days=7, player_id=None,
                   game_type=None, opening_moves=10, opening_length=8):
        """Export an analysis report to CSV with a field description header. Returns row count."""
        names = self._player_names()
        gt = normalize_game_type(game_type)
        rows = []
        if report == "activity":
            header = ["rank", "player_name", "battle_count"]
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), start=1):
                rows.append([rank, name, count])
        elif report == "win_rate":
            header = ["player_id", "player_name", "game_type", "finished_games", "wins", "win_rate"]
            pid_filter = normalize_player_id(player_id)
            pids = [pid_filter] if pid_filter is not None else list(names.keys())
            for pid in pids:
                summary = self.get_win_rate_summary(pid, gt)
                rows.append([pid, names.get(pid, ""), gt or "all",
                             summary["games"], summary["wins"], round(summary["win_rate"], 4)])
        elif report == "openings":
            if gt not in ("gomoku", "xiangqi"):
                raise ValueError("openings report requires game_type")
            header = ["pattern", "support", "length"]
            for pattern, support in self.get_frequent_move_sequences(
                    gt, opening_length=opening_length):
                rows.append([" -> ".join(pattern), support, len(pattern)])
        elif report == "heatmap":
            if gt not in ("gomoku", "xiangqi"):
                raise ValueError("heatmap report requires game_type")
            counts = self.get_opening_heatmap(gt, opening_moves)
            letters = GOMOKU_COLS if gt == "gomoku" else XIANGQI_FILES
            header = ["row"] + [f"col_{ch}" for ch in letters]
            for i, row in enumerate(counts):
                label = i + 1 if gt == "gomoku" else i
                rows.append([label] + row)
        else:
            raise ValueError(f"unknown report: {report}")

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(f"# Report: {report}\n")
            handle.write("# Field descriptions:\n")
            for field, description in self.REPORT_DESCRIPTIONS[report]:
                handle.write(f"# {field}: {description}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return len(rows)
