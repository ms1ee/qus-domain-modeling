"""Data analysis center.

Provides: 7-day activity ranking (sliding window), win-rate statistics, opening heatmap,
sequence pattern mining (PrefixSpan-style, SPMF-like), and CSV export.
"""

import csv
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

SECONDS_PER_DAY = 86400
HEAT_LEVELS = " .:-=+*#%@"
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
PERIODS = ("weekly", "monthly")


def prefix_span(sequences, min_support=2, max_length=3):
    """Mine frequent (not necessarily contiguous) sequential patterns.

    Returns a list of (tuple_pattern, support) pairs.
    """
    results = []

    def project(projected, item):
        new_projected = []
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            for j in range(pos, len(seq)):
                if seq[j] == item:
                    new_projected.append((seq_index, j + 1))
                    break
        return new_projected

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        counts = Counter()
        for seq_index, pos in projected:
            counts.update(set(sequences[seq_index][pos:]))
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            mine(new_prefix, project(projected, item))

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Computes statistics over the stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----------------------------------------------------------- helpers
    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _player_levels(self):
        return {row["player_id"]: row["level"] for row in self.db.list_players()}

    def _games_of_player(self, player_id, game_type=None):
        return [
            g
            for g in self.db.get_finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    @staticmethod
    def _rate(games, player_id):
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    @staticmethod
    def _period_key(timestamp, period):
        dt = datetime.fromtimestamp(int(timestamp))
        if period == "weekly":
            year, week, _ = dt.isocalendar()
            return f"{year}-W{week:02d}"
        return f"{dt.year}-{dt.month:02d}"

    # ---------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for battles in the last `days` days.

        Uses a sliding window over the time-sorted battle start times.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = int(time.time()) if now is None else int(now)
        window = days * SECONDS_PER_DAY
        events = sorted(
            (g["start_time"], g["player1_id"], g["player2_id"])
            for g in self.db.list_games()
            if g["start_time"] is not None and g["start_time"] <= now
        )
        counts = Counter()
        for _, p1, p2 in events:
            counts[p1] += 1
            counts[p2] += 1
        # Slide the left edge forward so that only events inside [now - window, now] remain.
        left = 0
        window_start = now - window
        while left < len(events) and events[left][0] < window_start:
            _, p1, p2 = events[left]
            counts[p1] -= 1
            counts[p2] -= 1
            left += 1

        names = self._player_names()
        ids = set(names) | set(counts)
        ranking = []
        for pid in ids:
            count = counts.get(pid, 0)
            if count > 0 or pid in names:
                ranking.append((names.get(pid, pid), max(count, 0)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        """Win rate (0.0-1.0) of a player over finished battles."""
        return self._rate(self._games_of_player(player_id, game_type), player_id)

    def get_win_rate_by_game_type(self, player_id):
        result = {}
        for game_type in ("gomoku", "xiangqi"):
            games = self._games_of_player(player_id, game_type)
            if games:
                result[game_type] = self._rate(games, player_id)
        return result

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in PERIODS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        groups = defaultdict(list)
        for g in self._games_of_player(player_id, game_type):
            groups[self._period_key(g["start_time"], period)].append(g)
        return {key: self._rate(groups[key], player_id) for key in sorted(groups)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        levels = self._player_levels()
        groups = defaultdict(list)
        for g in self._games_of_player(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            groups[levels.get(opponent, 1)].append(g)
        return {level: self._rate(groups[level], player_id) for level in sorted(groups)}

    # ------------------------------------------------- opening heatmap
    @staticmethod
    def _token_cell(game_type, token):
        """Map a move token to a (row, col) destination cell, or None."""
        if game_type == "gomoku":
            m = GOMOKU_TOKEN.match(token)
            if not m:
                return None
            row = int(m.group(2)) - 1
            col = ord(m.group(1).upper()) - ord("A")
            if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                return row, col
            return None
        m = XIANGQI_TOKEN.match(token)
        if not m:
            return None
        row = int(m.group(4))
        col = ord(m.group(3)) - ord("a")
        if 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS:
            return row, col
        return None

    def get_opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Count how often each cell is used in the first `opening_moves` moves.

        Returns (matrix, ascii_heatmap_text).
        """
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        elif game_type == "xiangqi":
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
        else:
            raise ValueError("unsupported game type")
        matrix = [[0] * cols for _ in range(rows)]
        for g in self.db.list_games(game_type):
            for token in (g["move_sequence"] or "").split()[:opening_moves]:
                cell = self._token_cell(game_type, token)
                if cell is not None:
                    matrix[cell[0]][cell[1]] += 1
        return matrix, self.render_heatmap(matrix, game_type)

    @staticmethod
    def render_heatmap(matrix, game_type="gomoku"):
        """Render a count matrix as an ASCII heatmap."""
        maxv = max((max(row) for row in matrix), default=0)
        if game_type == "gomoku":
            labels = [chr(ord("A") + i) for i in range(len(matrix[0]))]
            row_labels = [str(i + 1) for i in range(len(matrix))]
        else:
            labels = [chr(ord("a") + i) for i in range(len(matrix[0]))]
            row_labels = [str(i) for i in range(len(matrix))]
        width = max(len(s) for s in row_labels)
        lines = ["开局热力图 (Opening Heatmap)  列=字母 行=数字"]
        lines.append(" " * (width + 1) + " ".join(labels))
        for label, row in zip(row_labels, matrix):
            cells = []
            for value in row:
                if value <= 0 or maxv == 0:
                    level = 0
                else:
                    level = 1 + int((value / maxv) * (len(HEAT_LEVELS) - 2))
                cells.append(HEAT_LEVELS[level])
            lines.append(f"{label:>{width}} " + " ".join(cells))
        lines.append(f"图例: '{HEAT_LEVELS[0]}'=0  '{HEAT_LEVELS[-1]}'=最高频  最高次数={maxv}")
        return "\n".join(lines)

    # ------------------------------------------------ sequence patterns
    def mine_sequence_patterns(self, game_type="gomoku", min_support=2, max_length=3, opening_moves=12):
        """Mine frequent move sequences in openings. Returns SequencePattern-like dicts."""
        sequences = []
        for g in self.db.list_games(game_type):
            tokens = (g["move_sequence"] or "").split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        found = prefix_span(sequences, min_support, max_length)
        found.sort(key=lambda item: (-item[1], -len(item[0]), " ".join(item[0])))
        patterns = []
        for idx, (items, support) in enumerate(found, 1):
            patterns.append(
                {"patternId": f"SP{idx:03d}", "sequence": " ".join(items), "support": support}
            )
        return patterns

    # ------------------------------------------------------------ export
    def _write_csv(self, file_path, analysis_type, field_descriptions, header, rows):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["analysis_type", analysis_type])
            writer.writerow(["exported_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
            writer.writerow([])
            writer.writerow(["field", "description"])
            for name, desc in field_descriptions:
                writer.writerow([name, desc])
            writer.writerow([])
            writer.writerow(header)
            for row in rows:
                writer.writerow(row)
        return file_path

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
        return self._write_csv(
            file_path,
            f"activity_ranking_{days}d",
            [
                ("rank", "排名（按对战场次降序）"),
                ("player", "玩家名称"),
                ("battles", f"最近{days}天内参与的对局数量"),
            ],
            ["rank", "player", "battles"],
            rows,
        )

    def export_win_rates(self, file_path):
        rows = []
        names = self._player_names()
        for pid, name in names.items():
            for game_type in ("gomoku", "xiangqi"):
                games = self._games_of_player(pid, game_type)
                if not games:
                    continue
                wins = sum(1 for g in games if g["winner_id"] == pid)
                rows.append(
                    (pid, name, game_type, len(games), wins, round(wins / len(games), 4))
                )
        return self._write_csv(
            file_path,
            "win_rate_statistics",
            [
                ("player_id", "玩家ID"),
                ("player_name", "玩家名称"),
                ("game_type", "棋类 (gomoku/xiangqi)"),
                ("battles", "已结束对局数"),
                ("wins", "胜场数"),
                ("win_rate", "胜率 (0-1)"),
            ],
            ["player_id", "player_name", "game_type", "battles", "wins", "win_rate"],
            rows,
        )

    def export_sequence_patterns(self, file_path, game_type="gomoku"):
        patterns = self.mine_sequence_patterns(game_type)
        rows = [(p["patternId"], p["sequence"], p["support"]) for p in patterns]
        return self._write_csv(
            file_path,
            f"sequence_patterns_{game_type}",
            [
                ("pattern_id", "模式编号"),
                ("sequence", "高频开局走法序列（空格分隔）"),
                ("support", "出现的对局数（支持度）"),
            ],
            ["pattern_id", "sequence", "support"],
            rows,
        )
