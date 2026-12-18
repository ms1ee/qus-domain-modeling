"""Data analysis center: activity ranking, win rates, opening mining and CSV export."""
import csv
import os
import re
import time
from collections import Counter, defaultdict, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_SHADES = " .:-=+*#%@"
GAME_LABELS = {None: "全部", "gomoku": "五子棋", "xiangqi": "中国象棋"}
_GOMOKU_MOVE = re.compile(r"^([A-O])(\d{1,2})$")


def _parse_gomoku_move(text):
    match = _GOMOKU_MOVE.match(text.strip().upper())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1))
    row = int(match.group(2)) - 1
    if 0 <= row < BOARD_SIZE:
        return (row, col)
    return None


def _normalize_id(value):
    """Accepts an integer ID, a numeric string, or an object exposing player_id."""
    if hasattr(value, "player_id"):
        value = value.player_id
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value)
    return value


def _opponent_level(finished_count):
    if finished_count < 5:
        return "新手"
    if finished_count < 20:
        return "进阶"
    return "高手"


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _player_games(self, player_id, game_type=None):
        """All battles the player took part in (finished or not)."""
        return self.db.get_games(game_type=game_type, player_id=player_id)

    def get_move_sequences(self, game_type="gomoku"):
        sequences = []
        for game in self.db.get_games(game_type=game_type):
            moves = [m for m in (game["move_sequence"] or "").split(";") if m]
            if moves:
                sequences.append(moves)
        return sequences

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns [(player name, battle count)].

        Every registered player appears in the ranking; players with no battles in
        the window have a count of 0. When `now` is not given, the window is anchored
        at the most recent battle in the database (or the wall clock if none exist).
        """
        if days <= 0:
            raise ValueError("days must be positive")
        games = self.db.get_games()  # ordered by start_time ascending
        if now is None:
            if games:
                now = float(games[-1]["start_time"])
            else:
                now = time.time()
        now = float(now)
        window = days * SECONDS_PER_DAY
        windows = defaultdict(deque)
        for game in games:
            t = float(game["start_time"])
            if t > now:
                continue
            for pid in {game["player1_id"], game["player2_id"]}:
                dq = windows[pid]
                dq.append(t)
                while dq and dq[0] < t - window:
                    dq.popleft()
        players = self.db.list_players()
        ranking = []
        for player in players:
            pid = player["player_id"]
            dq = windows.get(pid, deque())
            while dq and dq[0] < now - window:
                dq.popleft()
            ranking.append((player["name"], len(dq)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        pid = _normalize_id(player_id)
        games = self._player_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _normalize_id(player_id)
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_games(pid, game_type):
            ts = game["end_time"] or game["start_time"]
            dt = datetime.fromtimestamp(ts)
            key = dt.strftime("%G-W%V") if period == "weekly" else dt.strftime("%Y-%m")
            buckets[key][0] += 1
            if game["winner_id"] == pid:
                buckets[key][1] += 1
        return {k: (wins / total if total else 0.0) for k, (total, wins) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        pid = _normalize_id(player_id)
        all_games = self.db.get_games()
        counts = Counter()
        for g in all_games:
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
        result = {"新手": [0, 0], "进阶": [0, 0], "高手": [0, 0]}
        for game in self._player_games(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = _opponent_level(counts[opponent])
            result[level][0] += 1
            if game["winner_id"] == pid:
                result[level][1] += 1
        return {k: (wins / total if total else 0.0) for k, (total, wins) in result.items()}

    # ----- behaviour mining -----
    def get_frequent_sequences(self, game_type="gomoku", opening_moves=6, min_support=2, max_length=3):
        """Mines frequent ordered move patterns in openings (PrefixSpan-style)."""
        sequences = [seq[:opening_moves] for seq in self.get_move_sequences(game_type)]
        patterns = self._prefixspan(sequences, min_support, max_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns

    def _prefixspan(self, sequences, min_support, max_length, prefix=(), results=None):
        if results is None:
            results = []
        counter = Counter()
        for seq in sequences:
            counter.update(set(seq))
        for item, cnt in sorted(counter.items()):
            if cnt < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, cnt))
            if len(pattern) < max_length:
                projected = []
                for seq in sequences:
                    if item in seq:
                        idx = seq.index(item)
                        projected.append(seq[idx + 1:])
                self._prefixspan(projected, min_support, max_length, pattern, results)
        return results

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Builds an ASCII heatmap of frequently played opening points."""
        sequences = self.get_move_sequences(game_type)
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        used = 0
        for seq in sequences:
            opening = seq[:opening_moves]
            if opening:
                used += 1
            for move in opening:
                pos = _parse_gomoku_move(move)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        peak = max(max(row) for row in counts)
        if peak == 0:
            return "暂无可用于分析的开局数据"
        lines = [
            "开局热力图（前%d手，统计%d局，图例由低到高: '%s'）" % (opening_moves, used, HEAT_SHADES),
            "   " + "".join(letter + " " for letter in COLUMN_LETTERS),
        ]
        top = len(HEAT_SHADES) - 1
        for r in range(BOARD_SIZE):
            cells = ""
            for c in range(BOARD_SIZE):
                v = counts[r][c]
                idx = 0 if v == 0 else max(1, round(v / peak * top))
                cells += HEAT_SHADES[idx] * 2
            lines.append("%2d %s" % (r + 1, cells))
        return "\n".join(lines)

    # ----- CSV export -----
    def _write_csv(self, path, description, header, rows):
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            for line in description:
                writer.writerow(["# " + line])
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [[i, name, count] for i, (name, count) in enumerate(ranking, start=1)]
        description = [
            "字段说明:",
            "rank: 排名",
            "player_name: 玩家名称",
            "battle_count: 最近%d天内参与的对局次数（滑动窗口统计）" % days,
        ]
        return self._write_csv(path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path):
        rows = []
        for player in self.db.list_players():
            pid = player["player_id"]
            for game_type in (None, "gomoku", "xiangqi"):
                games = self._player_games(pid, game_type)
                wins = sum(1 for g in games if g["winner_id"] == pid)
                rate = wins / len(games) if games else 0.0
                rows.append([pid, player["name"], GAME_LABELS[game_type], len(games), wins, "%.4f" % rate])
        description = [
            "字段说明:",
            "player_id: 玩家ID",
            "player_name: 玩家名称",
            "game_type: 游戏类型（全部/五子棋/中国象棋）",
            "battles: 参与对局数",
            "wins: 获胜次数",
            "win_rate: 胜率（0-1）",
        ]
        return self._write_csv(
            path,
            description,
            ["player_id", "player_name", "game_type", "battles", "wins", "win_rate"],
            rows,
        )

    def export_sequence_csv(self, path, game_type="gomoku", opening_moves=6, min_support=2):
        patterns = self.get_frequent_sequences(game_type, opening_moves, min_support)
        rows = [["->".join(p), len(p), cnt] for p, cnt in patterns]
        description = [
            "字段说明:",
            "pattern: 高频开局走法序列（按顺序，以->连接）",
            "length: 序列长度（手数）",
            "support: 支持度（出现的对局数）",
            "统计范围: 每局前%d手, 最小支持度%d" % (opening_moves, min_support),
        ]
        return self._write_csv(path, description, ["pattern", "length", "support"], rows)
