"""Data analysis center: activity ranking, win rates, opening mining, heatmaps and CSV export."""
import csv
import math
import os
import re
import time
from collections import Counter, deque

DAY_SECONDS = 86400
OPENING_MOVE_LIMIT = 10
HEATMAP_CHARS = " .:-=+*#%@"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
COLUMN_LETTERS = "ABCDEFGHIJKLMNOPQRS"
COORD_PATTERN = re.compile(r"([A-Za-z])(\d{1,2})")
UNKNOWN_NAME = "(已删除)"
LEVEL_NOVICE = "新手"
LEVEL_INTERMEDIATE = "进阶"
LEVEL_EXPERT = "高手"
OPPONENT_LEVEL_ORDER = (LEVEL_NOVICE, LEVEL_INTERMEDIATE, LEVEL_EXPERT)


def opponent_level(finished_count):
    """Classify an opponent by how many finished battles they have."""
    if finished_count < 5:
        return LEVEL_NOVICE
    if finished_count < 20:
        return LEVEL_INTERMEDIATE
    return LEVEL_EXPERT


def _prefixspan(sequences, min_support, max_length):
    """Mine frequent (not necessarily contiguous) subsequences with PrefixSpan.

    Returns a list of (pattern_tuple, support) sorted by support desc.
    """
    results = []

    def project(prefix, projections):
        counts = Counter()
        for seq_index, pos in projections:
            counts.update(set(sequences[seq_index][pos:]))
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, support))
            if len(pattern) >= max_length:
                continue
            new_projections = []
            for seq_index, pos in projections:
                seq = sequences[seq_index]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projections.append((seq_index, j + 1))
                        break
            project(pattern, new_projections)

    project((), [(i, 0) for i in range(len(sequences))])
    results.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
    return results


def _write_csv(path, description_lines, header, rows):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        for line in description_lines:
            handle.write("# " + line + "\n")
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


class AnalyticsCenter:
    def __init__(self, db_manager, now_func=None):
        self.db_manager = db_manager
        self._now = now_func or time.time

    # ---- activity ----------------------------------------------------------
    def get_activity_ranking(self, days=7):
        """Battle frequency ranking within a sliding window of `days` ending now.

        Returns a list of (player name, battle count) sorted by count desc.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = int(self._now())
        window_start = now - days * DAY_SECONDS
        rows = self.db_manager.fetch_all(
            "SELECT g.start_time AS start_time, p1.name AS name1, p2.name AS name2 "
            "FROM games g "
            "LEFT JOIN players p1 ON p1.player_id = g.player1_id "
            "LEFT JOIN players p2 ON p2.player_id = g.player2_id "
            "ORDER BY g.start_time ASC, g.game_id ASC"
        )
        window = deque()
        counts = Counter()
        for row in rows:
            ts = row["start_time"]
            if ts > now:
                break
            name1 = row["name1"] or UNKNOWN_NAME
            name2 = row["name2"] or UNKNOWN_NAME
            window.append((ts, name1, name2))
            counts[name1] += 1
            counts[name2] += 1
            while window and window[0][0] < window_start:
                _, old1, old2 = window.popleft()
                counts[old1] -= 1
                counts[old2] -= 1
        result = [(name, count) for name, count in counts.items() if count > 0]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ---- win rates ---------------------------------------------------------
    def _finished_games_for(self, player_id, game_type=None):
        sql = ("SELECT game_id, game_type, player1_id, player2_id, winner_id, "
               "start_time, end_time FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self.db_manager.fetch_all(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        rows = self._finished_games_for(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for r in rows if r["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns a list of (period label, win rate, battle count) ordered by period."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for row in self._finished_games_for(player_id, game_type):
            ts = row["end_time"] or row["start_time"]
            label = time.strftime(fmt, time.localtime(ts))
            bucket = buckets.setdefault(label, [0, 0])
            bucket[1] += 1
            if row["winner_id"] == player_id:
                bucket[0] += 1
        result = []
        for label in sorted(buckets):
            wins, total = buckets[label]
            result.append((label, wins / total, total))
        return result

    def _finished_counts(self):
        rows = self.db_manager.fetch_all(
            "SELECT pid, COUNT(*) AS c FROM ("
            "SELECT player1_id AS pid FROM games WHERE status = 'finished' "
            "UNION ALL SELECT player2_id AS pid FROM games WHERE status = 'finished'"
            ") GROUP BY pid"
        )
        return {r["pid"]: r["c"] for r in rows}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: {"games": n, "wins": w, "win_rate": r}} by opponent tier."""
        counts = self._finished_counts()
        result = {level: {"games": 0, "wins": 0, "win_rate": 0.0}
                  for level in OPPONENT_LEVEL_ORDER}
        for row in self._finished_games_for(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level(counts.get(opponent, 0))
            result[level]["games"] += 1
            if row["winner_id"] == player_id:
                result[level]["wins"] += 1
        for level in OPPONENT_LEVEL_ORDER:
            games = result[level]["games"]
            result[level]["win_rate"] = result[level]["wins"] / games if games else 0.0
        return result

    # ---- opening analysis --------------------------------------------------
    def get_opening_sequences(self, game_type=None):
        """Return the first OPENING_MOVE_LIMIT moves of every recorded battle."""
        if game_type is None:
            rows = self.db_manager.fetch_all(
                "SELECT move_sequence FROM games WHERE move_sequence != ''")
        else:
            rows = self.db_manager.fetch_all(
                "SELECT move_sequence FROM games WHERE move_sequence != '' "
                "AND game_type = ?", (game_type,))
        sequences = []
        for row in rows:
            moves = [m.upper() for m in row["move_sequence"].split()[:OPENING_MOVE_LIMIT]]
            if moves:
                sequences.append(moves)
        return sequences

    def mine_sequence_patterns(self, game_type=None, min_support=2, max_length=3, top_n=10):
        """Frequent move sequences (length >= 2) in openings, mined with PrefixSpan."""
        sequences = self.get_opening_sequences(game_type)
        if not sequences:
            return []
        patterns = _prefixspan(sequences, min_support, max_length)
        multi = [(p, s) for p, s in patterns if len(p) >= 2]
        return multi[:top_n]

    def generate_opening_heatmap(self, game_type):
        """ASCII heatmap of how often each board point is used in openings."""
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError("unknown game type")
        rows, cols = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for seq in self.get_opening_sequences(game_type):
            for move in seq:
                for match in COORD_PATTERN.finditer(move):
                    letter = match.group(1).upper()
                    row = int(match.group(2)) - 1
                    col = ord(letter) - ord("A")
                    if 0 <= row < rows and 0 <= col < cols:
                        counts[row][col] += 1
        max_value = max(max(r) for r in counts)
        if max_value == 0:
            return "暂无开局数据，无法生成热力图。"
        levels = len(HEATMAP_CHARS) - 1
        lines = [f"开局热力图 [{game_type}] 前{OPENING_MOVE_LIMIT}手落点统计"]
        lines.append("    " + " ".join(COLUMN_LETTERS[:cols]))
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = counts[r][c]
                idx = 0 if value == 0 else max(1, min(levels, math.ceil(value * levels / max_value)))
                cells.append(HEATMAP_CHARS[idx])
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        lines.append(f"图例: '{HEATMAP_CHARS[0]}'=0次  '{HEATMAP_CHARS[-1]}'=最高频 "
                     f"(最大值 {max_value} 次)")
        return "\n".join(lines)

    # ---- export ------------------------------------------------------------
    def export_activity_csv(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        description = [
            "字段说明 player_name: 玩家名称",
            "字段说明 battle_count: 最近%d天滑动窗口内参与的对局次数(频率指标)" % days,
        ]
        return _write_csv(path, description, ["player_name", "battle_count"], ranking)

    def export_win_rate_csv(self, path):
        players = self.db_manager.fetch_all(
            "SELECT player_id, name FROM players ORDER BY player_id")
        rows = []
        scopes = (("all", None), ("gomoku", "gomoku"), ("xiangqi", "xiangqi"))
        for player in players:
            for label, game_type in scopes:
                games = self._finished_games_for(player["player_id"], game_type)
                wins = sum(1 for g in games if g["winner_id"] == player["player_id"])
                rate = wins / len(games) if games else 0.0
                rows.append((player["name"], label, len(games), wins, round(rate, 4)))
        description = [
            "字段说明 player_name: 玩家名称",
            "字段说明 game_scope: all=全部棋种, gomoku=五子棋, xiangqi=中国象棋",
            "字段说明 finished_games: 已结束对局数",
            "字段说明 wins: 获胜局数",
            "字段说明 win_rate: 胜率(0-1)",
        ]
        return _write_csv(path, description,
                          ["player_name", "game_scope", "finished_games", "wins", "win_rate"],
                          rows)

    def export_opening_csv(self, path, game_type=None):
        patterns = self.mine_sequence_patterns(game_type, top_n=1000)
        rows = [(" -> ".join(p), support) for p, support in patterns]
        description = [
            "字段说明 sequence: 高频开局走法序列(按出现顺序，不一定连续)",
            "字段说明 support: 包含该序列的对局数",
        ]
        return _write_csv(path, description, ["sequence", "support"], rows)
