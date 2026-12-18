"""Analysis center: activity ranking, win rates, sequence pattern mining,
opening heatmaps and CSV export."""

import bisect
import csv
import math
import os
import re
import time
from datetime import datetime

SECONDS_PER_DAY = 86400
HEAT_SHADES = ".:-=+*#%@"
BOARD_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_POS_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")
PERIODS = ("weekly", "monthly")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _format_time(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def classify_opponent_level(finished_games):
    """Opponent level derived from the number of finished games the opponent has played."""
    if finished_games < 5:
        return "新手"
    if finished_games < 20:
        return "进阶"
    return "高手"


def _period_label(timestamp, period):
    dt = datetime.fromtimestamp(timestamp)
    if period == "monthly":
        return dt.strftime("%Y-%m")
    iso_year, iso_week, _ = dt.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


class MoveSequencePattern:
    """A frequent move sequence mined from opening move lists."""

    def __init__(self, sequence, frequency, support):
        self.sequence = sequence
        self.frequency = frequency
        self.support = support

    def __repr__(self):
        return (f"MoveSequencePattern(sequence={self.sequence!r}, "
                f"frequency={self.frequency}, support={self.support:.2f})")


def prefixspan(sequences, min_count, max_len):
    """PrefixSpan sequential pattern mining.

    sequences: list of lists of items.
    Returns list of (pattern_items_list, support_count).
    """
    results = []

    def mine(prefix, projected):
        candidates = {}
        for seq_index, pos in projected:
            sequence = sequences[seq_index]
            seen = set()
            for j in range(pos, len(sequence)):
                item = sequence[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item in sorted(candidates):
            projection = candidates[item]
            support = len({seq_index for seq_index, _ in projection})
            if support < min_count:
                continue
            new_prefix = prefix + [item]
            results.append((new_prefix, support))
            if len(new_prefix) < max_len:
                mine(new_prefix, projection)

    mine([], [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Computes statistics from the battle database and exports results."""

    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.analysis_window_days = 7
        self.generated_time = None

    # ----- activity ranking (sliding window) ---------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles inside the last `days` days,
        sorted by count descending. Uses a sliding window over battle start times."""
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        rows = self.db_manager.fetch_all(
            """SELECT p.player_id AS player_id, p.name AS name, g.start_time AS start_time
               FROM games g
               JOIN players p ON p.player_id IN (g.player1_id, g.player2_id)
               WHERE g.start_time >= ? AND g.start_time <= ?""",
            (window_start, now),
        )
        timeline = {}
        for row in rows:
            entry = timeline.setdefault(row["player_id"], [row["name"], []])
            entry[1].append(row["start_time"])
        ranking = []
        for _, (name, times) in timeline.items():
            times.sort()
            index = bisect.bisect_left(times, window_start)
            count = len(times) - index
            if count > 0:
                ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self.generated_time = time.time()
        return ranking

    # ----- win rates ---------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        sql = ("SELECT winner_id FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db_manager.fetch_all(sql, tuple(params))
        total = len(rows)
        if total == 0:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / total

    def get_win_rate_breakdown(self, player_id, period="weekly"):
        """Win rate grouped by game type, time period and opponent level."""
        if period not in PERIODS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        rows = self.db_manager.fetch_all(
            """SELECT game_type, player1_id, player2_id, winner_id, start_time
               FROM games WHERE status = 'finished'
               AND (player1_id = ? OR player2_id = ?) ORDER BY start_time""",
            (player_id, player_id),
        )
        finished_counts = {}
        for row in self.db_manager.fetch_all(
                "SELECT player1_id, player2_id FROM games WHERE status = 'finished'"):
            for pid in (row["player1_id"], row["player2_id"]):
                finished_counts[pid] = finished_counts.get(pid, 0) + 1

        stats = {}
        for row in rows:
            opponent = (row["player2_id"] if row["player1_id"] == player_id
                        else row["player1_id"])
            level = classify_opponent_level(finished_counts.get(opponent, 0))
            label = _period_label(row["start_time"], period)
            entry = stats.setdefault((row["game_type"], label, level), [0, 0])
            entry[1] += 1
            if row["winner_id"] == player_id:
                entry[0] += 1
        result = []
        for (game_type, label, level), (wins, total) in sorted(stats.items()):
            result.append({
                "game_type": game_type,
                "period": label,
                "opponent_level": level,
                "win_rate": wins / total,
                "games": total,
            })
        return result

    # ----- sequence pattern mining (PrefixSpan) ------------------------------
    def get_opening_patterns(self, game_type, prefix_len=6, min_support=0.2, max_len=3):
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE status = 'finished' AND game_type = ?",
            (game_type,),
        )
        sequences = []
        for row in rows:
            moves = [m for m in (row["move_sequence"] or "").split(";") if m]
            sequences.append(moves[:prefix_len])
        total = len(sequences)
        if total == 0:
            return []
        min_count = max(1, math.ceil(min_support * total))
        raw = prefixspan(sequences, min_count, max_len)
        patterns = [MoveSequencePattern(" > ".join(items), count, count / total)
                    for items, count in raw]
        patterns.sort(key=lambda p: (-p.frequency, len(p.sequence)))
        return patterns

    # ----- opening heatmap ---------------------------------------------------
    @staticmethod
    def _cells_of_move(game_type, token):
        if game_type == "gomoku":
            match = GOMOKU_POS_PATTERN.match(token)
            if not match:
                return []
            col = ord(match.group(1).upper()) - ord("A")
            row = int(match.group(2)) - 1
            return [(row, col)]
        match = XIANGQI_MOVE_PATTERN.match(token)
        if not match:
            return []
        c1 = ord(match.group(1).lower()) - ord("a")
        r1 = int(match.group(2))
        c2 = ord(match.group(3).lower()) - ord("a")
        r2 = int(match.group(4))
        return [(r1, c1), (r2, c2)]

    def get_opening_heatmap(self, game_type, prefix_len=10):
        """Return an ASCII heatmap string of occupied/targeted cells in the openings."""
        if game_type not in BOARD_DIMENSIONS:
            raise ValueError("unsupported game type")
        rows_n, cols_n = BOARD_DIMENSIONS[game_type]
        counts = [[0] * cols_n for _ in range(rows_n)]
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM games WHERE status = 'finished' AND game_type = ?",
            (game_type,),
        )
        for row in rows:
            moves = [m for m in (row["move_sequence"] or "").split(";") if m]
            for token in moves[:prefix_len]:
                for r, c in self._cells_of_move(game_type, token):
                    if 0 <= r < rows_n and 0 <= c < cols_n:
                        counts[r][c] += 1
        return self.render_heatmap(game_type, counts)

    @staticmethod
    def render_heatmap(game_type, counts):
        rows_n = len(counts)
        cols_n = len(counts[0]) if rows_n else 0
        max_value = max((max(line) for line in counts), default=0)
        if game_type == "gomoku":
            col_labels = [chr(ord("A") + i) for i in range(cols_n)]
        else:
            col_labels = [chr(ord("a") + i) for i in range(cols_n)]
        lines = [f"开局热力图 ({GAME_TYPE_NAMES.get(game_type, game_type)})",
                 "   " + " ".join(col_labels)]
        for r in range(rows_n):
            cells = []
            for value in counts[r]:
                if value == 0:
                    cells.append("+")
                else:
                    index = min(len(HEAT_SHADES) - 1,
                                (value * len(HEAT_SHADES)) // (max_value + 1))
                    cells.append(HEAT_SHADES[index])
            label = f"{r + 1:>2}" if game_type == "gomoku" else f"{r:>2}"
            lines.append(f"{label} " + " ".join(cells))
        lines.append(f"图例: '+'=未出现  '.'(低频) ... '@'(高频)  最大频次={max_value}")
        return "\n".join(lines)

    # ----- CSV export --------------------------------------------------------
    @staticmethod
    def _write_csv(file_path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for line in description:
                fh.write(line + "\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        return os.path.abspath(file_path)

    def export_activity_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        description = [
            "# 字段说明 (Field descriptions):",
            "# rank: 活跃度排名，按窗口内对局次数降序",
            "# player_name: 玩家名称",
            f"# battle_count: 最近{days}天内参与的对局次数（滑动窗口统计）",
            f"# generated_time: 报告生成时间 {_format_time(time.time())}",
        ]
        return self._write_csv(file_path, description,
                               ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, file_path, player_id, period="weekly"):
        breakdown = self.get_win_rate_breakdown(player_id, period)
        rows = [(item["game_type"], item["period"], item["opponent_level"],
                 f"{item['win_rate']:.4f}", item["games"]) for item in breakdown]
        description = [
            "# 字段说明 (Field descriptions):",
            "# game_type: 游戏类型 (gomoku=五子棋, xiangqi=中国象棋)",
            f"# period: 统计周期 ({period}, weekly=ISO周, monthly=月)",
            "# opponent_level: 对手水平 (新手<5局, 进阶<20局, 高手>=20局)",
            "# win_rate: 胜率 (0-1)",
            "# games: 对局场次",
            f"# generated_time: 报告生成时间 {_format_time(time.time())}",
        ]
        return self._write_csv(file_path, description,
                               ["game_type", "period", "opponent_level", "win_rate", "games"],
                               rows)

    def export_pattern_csv(self, file_path, game_type, prefix_len=6, min_support=0.2):
        patterns = self.get_opening_patterns(game_type, prefix_len=prefix_len,
                                             min_support=min_support)
        rows = [(p.sequence, p.frequency, f"{p.support:.4f}") for p in patterns]
        description = [
            "# 字段说明 (Field descriptions):",
            "# sequence: 高频走法序列，以 > 连接",
            "# frequency: 包含该序列的对局数",
            "# support: 支持度 (frequency / 对局总数)",
            f"# generated_time: 报告生成时间 {_format_time(time.time())}",
        ]
        return self._write_csv(file_path, description, ["sequence", "frequency", "support"],
                               rows)
