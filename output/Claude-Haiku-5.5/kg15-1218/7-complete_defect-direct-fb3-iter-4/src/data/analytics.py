"""Analytics: activity ranking, win rates, sequence mining and heatmaps."""

import csv
import re
import time
from collections import Counter, deque
from typing import Dict, List, Optional, Sequence, Tuple

from data.database import DatabaseManager

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_LEVELS = ".:-=*#%@"
EMPTY_CELL = "+"
POSITION_PATTERN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
PERIODS = ("weekly", "monthly")
LEVEL_BEGINNER = "新手(<5局)"
LEVEL_INTERMEDIATE = "进阶(5-19局)"
LEVEL_EXPERT = "高手(>=20局)"
LEVEL_ORDER = (LEVEL_BEGINNER, LEVEL_INTERMEDIATE, LEVEL_EXPERT)


def _opponent_level(experience: int) -> str:
    """Classify an opponent by the number of finished battles they have played."""
    if experience < 5:
        return LEVEL_BEGINNER
    if experience < 20:
        return LEVEL_INTERMEDIATE
    return LEVEL_EXPERT


class AnalyticsCenter:
    """Computes statistics over stored battle data."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    # ------------------------------------------------------------------
    # 2.6 player activity: sliding window frequency ranking
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days: int) -> List[Tuple[str, int]]:
        """Rank players by battle count inside a sliding window of `days` days."""
        if days <= 0:
            raise ValueError("days must be a positive integer")
        window = days * SECONDS_PER_DAY
        now = int(time.time())
        rows = self.db.query(
            "SELECT g.start_time AS ts, p1.name AS name1, p2.name AS name2 "
            "FROM games g "
            "JOIN players p1 ON p1.player_id = g.player1_id "
            "JOIN players p2 ON p2.player_id = g.player2_id "
            "ORDER BY g.start_time ASC, g.game_id ASC"
        )
        counts: Counter = Counter()
        events: deque = deque()

        def evict(threshold: int) -> None:
            while events and events[0][0] < threshold:
                _, name1, name2 = events.popleft()
                counts[name1] -= 1
                counts[name2] -= 1

        for row in rows:
            ts = row["ts"]
            events.append((ts, row["name1"], row["name2"]))
            counts[row["name1"]] += 1
            counts[row["name2"]] += 1
            evict(ts - window)
        evict(now - window)

        ranking = [(name, count) for name, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # win rate statistics
    # ------------------------------------------------------------------
    def _player_finished_games(
        self, player_id: int, game_type: Optional[str] = None
    ) -> List[Dict]:
        sql = (
            "SELECT * FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params: List = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time ASC"
        return self.db.query(sql, tuple(params))

    def get_win_rate(self, player_id: int, game_type: Optional[str] = None) -> float:
        """Return wins / finished battles for a player (0.0 when none)."""
        sql = (
            "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(CASE WHEN winner_id = ? THEN 1 ELSE 0 END), 0) AS wins "
            "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        )
        params: List = [player_id, player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        row = self.db.query(sql, tuple(params))[0]
        total = row["total"]
        return row["wins"] / total if total else 0.0

    def get_win_rate_by_period(
        self,
        player_id: int,
        period: str = "weekly",
        game_type: Optional[str] = None,
    ) -> Dict[str, float]:
        """Win rate grouped by ISO week ('weekly') or calendar month ('monthly')."""
        if period not in PERIODS:
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%G-W%V" if period == "weekly" else "%Y-%m"
        stats: Dict[str, List[int]] = {}
        for game in self._player_finished_games(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            entry = stats.setdefault(key, [0, 0])
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {key: wins / total for key, (total, wins) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(
        self, player_id: int, game_type: Optional[str] = None
    ) -> Dict[str, float]:
        """Win rate grouped by opponent level (based on opponent's finished battle count)."""
        experience: Counter = Counter()
        for game in self.db.query(
            "SELECT player1_id, player2_id FROM games WHERE status = 'finished'"
        ):
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1

        stats: Dict[str, List[int]] = {level: [0, 0] for level in LEVEL_ORDER}
        for game in self._player_finished_games(player_id, game_type):
            opponent = (
                game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            )
            entry = stats[_opponent_level(experience[opponent])]
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {
            level: wins / total
            for level, (total, wins) in stats.items()
            if total > 0
        }

    # ------------------------------------------------------------------
    # behaviour analysis: sequence pattern mining (PrefixSpan style)
    # ------------------------------------------------------------------
    def get_frequent_move_sequences(
        self,
        game_type: str = "gomoku",
        opening_length: int = 6,
        min_support: int = 2,
        max_pattern_length: int = 3,
    ) -> List[Tuple[Tuple[str, ...], int]]:
        """Mine frequent ordered move patterns from the opening of each battle."""
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        sequences = [tuple(row["move_sequence"].split()[:opening_length]) for row in rows]
        sequences = [seq for seq in sequences if seq]
        results: List[Tuple[Tuple[str, ...], int]] = []
        projected = [(index, 0) for index in range(len(sequences))]
        self._prefix_span(sequences, projected, (), min_support, max_pattern_length, results)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results

    def _prefix_span(
        self,
        sequences: List[Tuple[str, ...]],
        projected: List[Tuple[int, int]],
        prefix: Tuple[str, ...],
        min_support: int,
        max_length: int,
        results: List[Tuple[Tuple[str, ...], int]],
    ) -> None:
        """Recursive PrefixSpan with pseudo-projection over first occurrences."""
        if len(prefix) >= max_length:
            return
        candidates: Dict[str, List[Tuple[int, int]]] = {}
        for seq_index, start in projected:
            sequence = sequences[seq_index]
            seen = set()
            for position in range(start, len(sequence)):
                item = sequence[position]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, position + 1))
        for item in sorted(candidates):
            projection = candidates[item]
            support = len({index for index, _ in projection})
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, support))
            self._prefix_span(
                sequences, projection, new_prefix, min_support, max_length, results
            )

    # ------------------------------------------------------------------
    # opening heatmap
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_gomoku_position(text: str) -> Optional[Tuple[int, int]]:
        match = POSITION_PATTERN.match(text.strip())
        if match is None:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not 0 <= row < BOARD_SIZE:
            return None
        return row, col

    def get_opening_heat_counts(self, opening_length: int = 10) -> List[List[int]]:
        """Count how often each gomoku intersection is used in the opening."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        rows = self.db.query(
            "SELECT move_sequence FROM games WHERE game_type = 'gomoku'"
        )
        for row in rows:
            for text in row["move_sequence"].split()[:opening_length]:
                position = self._parse_gomoku_position(text)
                if position is not None:
                    r, c = position
                    counts[r][c] += 1
        return counts

    def get_opening_heatmap(self, opening_length: int = 10) -> str:
        """Render an ASCII heatmap of opening stone placements."""
        counts = self.get_opening_heat_counts(opening_length)
        max_count = max(max(row) for row in counts)
        lines = [f"开局热力图（前 {opening_length} 手，行=数字，列=字母）"]
        lines.append("   " + " ".join(COLUMN_LETTERS))
        for row in range(BOARD_SIZE - 1, -1, -1):
            cells = []
            for col in range(BOARD_SIZE):
                value = counts[row][col]
                if value == 0 or max_count == 0:
                    cells.append(EMPTY_CELL)
                else:
                    level = min(len(HEAT_LEVELS) - 1, (value * len(HEAT_LEVELS) - 1) // max_count)
                    cells.append(HEAT_LEVELS[level])
            lines.append(f"{row + 1:>2} " + " ".join(cells))
        lines.append(
            f"图例: {EMPTY_CELL}=无落子  {HEAT_LEVELS}=由少到多  (最大次数: {max_count})"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def export_analysis_csv(self, path: str) -> int:
        """Export analysis results to CSV with a field description header."""
        rows: List[Tuple[str, str, str, str]] = []
        for name, count in self.get_activity_ranking(7):
            rows.append(("activity_7d", name, str(count), "近7天对局次数"))

        for player in self.db.query("SELECT player_id, name FROM players ORDER BY player_id"):
            overall = self.get_win_rate(player["player_id"])
            rows.append(("win_rate", player["name"], f"{overall:.4f}", "全部类型胜率"))
            for game_type in ("gomoku", "xiangqi"):
                rate = self.get_win_rate(player["player_id"], game_type)
                rows.append(("win_rate", f"{player['name']}|{game_type}", f"{rate:.4f}",
                             "分类型胜率"))

        for sequence, support in self.get_frequent_move_sequences("gomoku"):
            rows.append(("opening_sequence", " ".join(sequence), str(support),
                         "包含该序列的对局数"))

        counts = self.get_opening_heat_counts()
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                if counts[row][col] > 0:
                    rows.append(("opening_heatmap", f"{COLUMN_LETTERS[col]}{row + 1}",
                                 str(counts[row][col]), "开局落子频次"))

        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("# 字段说明 / Field descriptions\n")
            handle.write("# section: 分析类别 (activity_7d / win_rate / opening_sequence / opening_heatmap)\n")
            handle.write("# key: 对象标识 (玩家名、走法序列或坐标)\n")
            handle.write("# value: 分析数值 (次数、胜率或频次)\n")
            handle.write("# description: 指标含义说明\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return len(rows)
