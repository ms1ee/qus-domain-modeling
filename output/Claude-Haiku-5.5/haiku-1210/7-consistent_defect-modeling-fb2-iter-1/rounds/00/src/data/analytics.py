"""Data analysis center: activity ranking, win rates, opening heatmap,
sequence pattern mining and CSV export."""
import csv
import os
import time
from collections import defaultdict
from datetime import datetime

from game.gomoku import GOMOKU_COLUMNS, GOMOKU_SIZE, parse_gomoku_position
from game.xiangqi import (
    XIANGQI_COLUMN_LABELS,
    XIANGQI_COLS,
    XIANGQI_ROWS,
    parse_xiangqi_move,
)

DAY_SECONDS = 86400
HEATMAP_SHADES = " .:-=+*#%@"


def count_in_sliding_window(sorted_timestamps, window_start, window_end):
    """Count timestamps inside [window_start, window_end] using a sliding window (two pointers)."""
    total = len(sorted_timestamps)
    left = 0
    while left < total and sorted_timestamps[left] < window_start:
        left += 1
    right = left
    while right < total and sorted_timestamps[right] <= window_end:
        right += 1
    return right - left


def prefixspan(sequences, min_support, max_length):
    """PrefixSpan sequential pattern mining.

    Returns a list of (pattern_items, support) where pattern_items is a list.
    """
    results = []

    def grow(prefix, projected):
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
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((new_prefix, support))
            if len(new_prefix) < max_length:
                grow(new_prefix, projection)

    grow([], [(index, 0) for index in range(len(sequences))])
    return results


def write_csv(file_path, description_lines, header, rows):
    """Write a CSV file preceded by '#' field-description lines."""
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
        for line in description_lines:
            handle.write(f"# {line}\n")
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -----
    def _player_name(self, player_id):
        row = self.db_manager.get_player(player_id)
        return row["name"] if row else player_id

    def _finished_games(self, player_id=None, game_type=None):
        games = self.db_manager.list_games(status="finished", game_type=game_type)
        if player_id is None:
            return list(games)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    @staticmethod
    def _period_key(timestamp, period):
        moment = datetime.fromtimestamp(timestamp)
        if period == "weekly":
            year, week, _ = moment.isocalendar()
            return f"{year}-W{week:02d}"
        if period == "monthly":
            return moment.strftime("%Y-%m")
        raise ValueError("period must be 'weekly' or 'monthly'")

    @staticmethod
    def classify_opponent(battle_count):
        if battle_count < 5:
            return "novice"
        if battle_count < 20:
            return "intermediate"
        return "expert"

    @staticmethod
    def _board_shape(game_type):
        if game_type == "xiangqi":
            return XIANGQI_ROWS, XIANGQI_COLS
        return GOMOKU_SIZE, GOMOKU_SIZE

    @staticmethod
    def _column_labels(game_type):
        return XIANGQI_COLUMN_LABELS if game_type == "xiangqi" else GOMOKU_COLUMNS

    @staticmethod
    def _row_label(game_type, row):
        return row if game_type == "xiangqi" else row + 1

    @staticmethod
    def _target_position(game_type, text):
        if game_type == "xiangqi":
            parsed = parse_xiangqi_move(text)
            return None if parsed is None else (parsed[2], parsed[3])
        return parse_gomoku_position(text)

    # ----- player activity -----
    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for battles started in the last ``days`` days."""
        now = time.time()
        window_start = now - days * DAY_SECONDS
        starts = defaultdict(list)
        for game in self.db_manager.list_games():
            for player_id in {game["player1_id"], game["player2_id"]}:
                starts[player_id].append(game["start_time"])
        ranking = []
        for player_id, timestamps in starts.items():
            count = count_in_sliding_window(sorted(timestamps), window_start, now)
            if count > 0:
                ranking.append((self._player_name(player_id), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period, game_type=None):
        stats = defaultdict(lambda: [0, 0])  # key -> [total, wins]
        for game in self._finished_games(player_id, game_type):
            key = self._period_key(game["start_time"], period)
            stats[key][0] += 1
            if game["winner_id"] == player_id:
                stats[key][1] += 1
        return {key: wins / total for key, (total, wins) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        counts = defaultdict(int)
        for game in self.db_manager.list_games(status="finished"):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        stats = defaultdict(lambda: [0, 0])
        for game in self._finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = self.classify_opponent(counts[opponent])
            stats[level][0] += 1
            if game["winner_id"] == player_id:
                stats[level][1] += 1
        return {level: wins / total for level, (total, wins) in stats.items()}

    # ----- behaviour analysis -----
    def get_opening_heatmap(self, game_type="gomoku"):
        """Count how often each board cell is played across all finished games."""
        rows, cols = self._board_shape(game_type)
        grid = [[0] * cols for _ in range(rows)]
        for moves in self.db_manager.get_finished_move_lists(game_type).values():
            for text in moves:
                position = self._target_position(game_type, text)
                if position and 0 <= position[0] < rows and 0 <= position[1] < cols:
                    grid[position[0]][position[1]] += 1
        return grid

    def render_heatmap(self, grid, game_type="gomoku"):
        """Render the heatmap as ASCII art."""
        if not grid or not grid[0]:
            return "暂无数据"
        cols = len(grid[0])
        max_value = max(max(row) for row in grid)
        labels = self._column_labels(game_type)[:cols]
        lines = ["开局热力图 (Opening Heatmap)", "    " + "".join(f"{ch:<2}" for ch in labels)]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if value == 0 or max_value == 0:
                    cells.append("  ")
                else:
                    index = min(len(HEATMAP_SHADES) - 1,
                                1 + (len(HEATMAP_SHADES) - 2) * value // max_value)
                    cells.append(HEATMAP_SHADES[index] * 2)
            lines.append(f"{self._row_label(game_type, r):>3} " + "".join(cells))
        lines.append(f"图例: 空白=0次, ' .:-=+*#%@' 由低到高, 最高频次 = {max_value}")
        return "\n".join(lines)

    def get_move_patterns(self, game_type=None, min_support=2, max_length=3, opening_length=12):
        """Mine frequent move sequences from the openings of finished games."""
        sequences = [
            moves[:opening_length]
            for moves in self.db_manager.get_finished_move_lists(game_type).values()
            if moves
        ]
        if not sequences:
            return []
        raw = prefixspan(sequences, min_support, max_length)
        patterns = [(" ".join(items), support) for items, support in raw if len(items) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns

    # ----- export -----
    def export_report(self, report_type, file_path, game_type=None):
        """Export an analysis report to CSV. Returns the written file path."""
        if report_type == "activity":
            ranking = self.get_activity_ranking(7)
            description = [
                "rank: 排名（按近7日对局次数降序）",
                "player_name: 玩家名称",
                "battles_in_7_days: 近7日对局次数",
            ]
            header = ["rank", "player_name", "battles_in_7_days"]
            rows = [[index, name, count] for index, (name, count) in enumerate(ranking, 1)]
        elif report_type == "win_rate":
            description = [
                "player_id: 玩家ID",
                "player_name: 玩家名称",
                "game_type: 游戏类型(all表示全部)",
                "dimension: 统计维度(overall/weekly/monthly/opponent_level)",
                "bucket: 维度取值",
                "win_rate: 胜率(0-1)",
            ]
            header = ["player_id", "player_name", "game_type", "dimension", "bucket", "win_rate"]
            label = game_type or "all"
            rows = []
            for player in self.db_manager.list_players():
                pid = player["player_id"]
                name = player["name"]
                rows.append([pid, name, label, "overall", "all",
                             f"{self.get_win_rate(pid, game_type):.4f}"])
                for period in ("weekly", "monthly"):
                    for bucket, rate in self.get_win_rate_by_period(pid, period, game_type).items():
                        rows.append([pid, name, label, period, bucket, f"{rate:.4f}"])
                for level, rate in self.get_win_rate_by_opponent_level(pid, game_type).items():
                    rows.append([pid, name, label, "opponent_level", level, f"{rate:.4f}"])
        elif report_type == "heatmap":
            game = game_type or "gomoku"
            grid = self.get_opening_heatmap(game)
            labels = self._column_labels(game)
            description = [
                "game_type: 游戏类型",
                "row: 行标签",
                "column: 列标签",
                "move_count: 该位置被落子/到达的次数",
            ]
            header = ["game_type", "row", "column", "move_count"]
            rows = []
            for r, row in enumerate(grid):
                for c, value in enumerate(row):
                    rows.append([game, self._row_label(game, r), labels[c], value])
        elif report_type == "patterns":
            patterns = self.get_move_patterns(game_type)
            description = [
                "sequence: 高频走法序列（空格分隔）",
                "support: 支持度（包含该序列的对局数）",
                "length: 序列长度",
            ]
            header = ["sequence", "support", "length"]
            rows = [[sequence, support, len(sequence.split())] for sequence, support in patterns]
        else:
            raise ValueError(f"未知的报告类型: {report_type}")
        write_csv(file_path, description, header, rows)
        return file_path
