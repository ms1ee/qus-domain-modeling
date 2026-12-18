"""Data analysis center: activity ranking, win rates, heatmaps, CSV export."""
import csv
import os
import re
import time
from collections import Counter

from data.mining import mine_frequent_patterns

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_COLS = "ABCDEFGHIJKLMNO"
XIANGQI_COLS = "ABCDEFGHI"
HEAT_CHARS = " .:-=+*#%@"
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋", None: "全部"}
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}


def _normalize_game_type(game_type):
    if game_type is None:
        return None
    key = str(game_type).strip().lower()
    return GAME_TYPE_ALIASES.get(key, GAME_TYPE_ALIASES.get(str(game_type).strip(), key))


class AnalyticsCenter:
    """Produces statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.name = "数据分析中心"

    # ---------- argument normalisation ----------
    def _resolve_player_id(self, player):
        """Accept a player id, a Player-like object, or a registered player name."""
        if player is None:
            return None
        if hasattr(player, "player_id"):
            return str(player.player_id)
        pid = str(player)
        if self.db.get_player(pid) is not None:
            return pid
        for row in self.db.list_players():
            if row["name"] == pid:
                return row["player_id"]
        return pid

    # ---------- player activity (sliding window) ----------
    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for battles started in the last `days` days.

        A sliding window over battles ordered by start time is maintained; each
        battle contributes to both participants. Players with at least one battle
        in the window are ranked by count (descending); ties keep first-appearance order.
        """
        window_seconds = days * SECONDS_PER_DAY
        now = time.time()
        window_start = now - window_seconds

        games = self.db.query_games()  # ascending by start_time
        counts = Counter()
        first_seen = {}
        left = 0
        window = []
        for game in games:
            window.append(game)
            anchor = max(game["start_time"], now)
            while left < len(window) and window[left]["start_time"] < anchor - window_seconds:
                left += 1
        for game in window[left:]:
            if game["start_time"] < window_start:
                continue
            for pid in (game["player1_id"], game["player2_id"]):
                counts[pid] += 1
                first_seen.setdefault(pid, len(first_seen))

        order = sorted(counts.keys(), key=lambda pid: (-counts[pid], first_seen[pid]))
        return [(self.db.get_player_name(pid), counts[pid]) for pid in order]

    # ---------- win rates ----------
    def _player_games(self, player, game_type=None):
        """All battles the player took part in (any status)."""
        pid = self._resolve_player_id(player)
        return self.db.query_games(game_type=_normalize_game_type(game_type), player_id=pid), pid

    def get_games_summary(self, player, game_type=None):
        games, pid = self._player_games(player, game_type)
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return len(games), wins

    def get_win_rate(self, player_id, game_type=None):
        total, wins = self.get_games_summary(player_id, game_type)
        if total == 0:
            return 0.0
        return wins / total

    def get_win_rate_by_period(self, player_id, period_type="monthly", game_type=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period_type == "weekly" else "%Y-%m"
        buckets = {}
        games, pid = self._player_games(player_id, game_type)
        for g in games:
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            total, wins = buckets.get(key, (0, 0))
            buckets[key] = (total + 1, wins + (1 if g["winner_id"] == pid else 0))
        return {key: wins / total for key, (total, wins) in sorted(buckets.items())}

    def _opponent_level(self, pid):
        games, _ = self._player_games(pid)
        if not games:
            return "未定级"
        rate = sum(1 for g in games if g["winner_id"] == pid) / len(games)
        if rate < 0.4:
            return "初级"
        if rate < 0.6:
            return "中级"
        return "高级"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        stats = {}
        games, pid = self._player_games(player_id, game_type)
        for g in games:
            opponent = g["player2_id"] if g["player1_id"] == pid else g["player1_id"]
            level = self._opponent_level(opponent)
            total, wins = stats.get(level, (0, 0))
            stats[level] = (total + 1, wins + (1 if g["winner_id"] == pid else 0))
        return {level: wins / total for level, (total, wins) in stats.items()}

    # ---------- opening heatmap and move patterns ----------
    @staticmethod
    def _parse_cell(game_type, text):
        text = text.strip().upper()
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-O])(\d{1,2})", text)
            if not match:
                return None
            col = GOMOKU_COLS.index(match.group(1))
            row = int(match.group(2)) - 1
        else:
            match = re.fullmatch(r"([A-I])(\d)", text)
            if not match:
                return None
            col = XIANGQI_COLS.index(match.group(1))
            row = int(match.group(2))
        rows, cols = BOARD_SHAPES[game_type]
        if 0 <= row < rows and 0 <= col < cols:
            return (row, col)
        return None

    def get_opening_heatmap_data(self, game_type, opening_moves=10):
        game_type = _normalize_game_type(game_type)
        rows, cols = BOARD_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for g in self.db.query_games(game_type=game_type):
            tokens = g["key_move_sequence"].split()[:opening_moves]
            for token in tokens:
                cell = self._parse_cell(game_type, token.split("-")[-1])
                if cell:
                    counts[cell[0]][cell[1]] += 1
        return counts

    def get_opening_heatmap(self, game_type, opening_moves=10):
        game_type = _normalize_game_type(game_type)
        counts = self.get_opening_heatmap_data(game_type, opening_moves)
        return self.render_heatmap(game_type, counts, opening_moves)

    @staticmethod
    def render_heatmap(game_type, counts, opening_moves=10):
        rows = len(counts)
        cols = len(counts[0]) if rows else 0
        letters = GOMOKU_COLS if game_type == "gomoku" else XIANGQI_COLS
        max_value = max((max(r) for r in counts), default=0)
        lines = ["%s 开局热力图（前%d手落点频次）" % (GAME_TYPE_NAMES.get(game_type, game_type), opening_moves)]
        lines.append("   " + "".join(letters[c] + " " for c in range(cols)).rstrip())
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if value == 0 or max_value == 0:
                    level = 0
                else:
                    level = 1 + int(round((value / max_value) * (len(HEAT_CHARS) - 2)))
                    level = min(level, len(HEAT_CHARS) - 1)
                cells.append(HEAT_CHARS[level] + " ")
            lines.append("%2d %s" % (label, "".join(cells).rstrip()))
        lines.append("图例: '%s' 频次由低到高 (空格=0)" % HEAT_CHARS[1:])
        return "\n".join(lines)

    def get_frequent_move_patterns(self, game_type, opening_moves=8, max_length=3, min_support=2):
        game_type = _normalize_game_type(game_type)
        sequences = []
        for g in self.db.query_games(game_type=game_type):
            tokens = g["key_move_sequence"].split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        patterns = mine_frequent_patterns(sequences, max_length=max_length, min_support=min_support)
        return [(" -> ".join(pattern), support) for pattern, support in patterns]

    # ---------- export ----------
    def export_analysis_csv(self, file_path, game_type=None, days=7):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        game_type = _normalize_game_type(game_type)
        game_types = [game_type] if game_type else ["gomoku", "xiangqi"]
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write("# 数据分析结果导出\n")
            fh.write("# 生成时间: %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            writer = csv.writer(fh)

            fh.write("\n# [Section 1] 玩家活跃度排名（近%d日滑动窗口）\n" % days)
            fh.write("# 字段说明: rank=排名; player_name=玩家名称; battle_count=窗口内对局次数\n")
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow([index, name, count])

            fh.write("\n# [Section 2] 玩家胜率统计\n")
            fh.write("# 字段说明: player_name=玩家名称; games=对局数; wins=胜场数; win_rate=胜率(0-1)\n")
            writer.writerow(["player_name", "games", "wins", "win_rate"])
            for player in self.db.list_players():
                total, wins = self.get_games_summary(player["player_id"], game_type)
                rate = wins / total if total else 0.0
                writer.writerow([player["name"], total, wins, "%.4f" % rate])

            fh.write("\n# [Section 3] 高频开局走法模式（前8手，连续子序列）\n")
            fh.write("# 字段说明: game_type=游戏类型; sequence=走法序列; support=出现的对局数\n")
            writer.writerow(["game_type", "sequence", "support"])
            for gt in game_types:
                for sequence, support in self.get_frequent_move_patterns(gt, opening_moves=8):
                    writer.writerow([gt, sequence, support])
        return file_path
