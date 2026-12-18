"""Data analysis center: activity ranking, win rates, sequence mining, heatmap, CSV export."""
from __future__ import annotations

import collections
import csv
import io
import os
import re
import time
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

SECONDS_PER_DAY = 86400
OPENING_LENGTH = 10
GOMOKU_SIZE = 15
HEAT_CHARS = " .:-=+*#%@"
_GOMOKU_TOKEN_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_GAME_TYPE_LABELS = {None: "全部", "gomoku": "五子棋", "xiangqi": "中国象棋"}


def classify_opponent_level(battle_count: int) -> str:
    """Opponent level based on the number of finished battles they have played."""
    if battle_count < 5:
        return "新手"
    if battle_count < 15:
        return "进阶"
    return "高手"


def prefixspan(sequences: Sequence[Sequence[str]], min_support: int,
               max_len: int) -> List[Tuple[Tuple[str, ...], int]]:
    """Mine frequent (not necessarily contiguous) subsequences with PrefixSpan projection."""
    results: List[Tuple[Tuple[str, ...], int]] = []

    def project(projected, item):
        new_projected = []
        for idx, pos in projected:
            seq = sequences[idx]
            for j in range(pos, len(seq)):
                if seq[j] == item:
                    new_projected.append((idx, j + 1))
                    break
        return new_projected

    def mine(prefix, projected):
        if len(prefix) >= max_len:
            return
        support = collections.Counter()
        for idx, pos in projected:
            support.update(set(sequences[idx][pos:]))
        for item in sorted(support):
            sup = support[item]
            if sup < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, sup))
            mine(new_prefix, project(projected, item))

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager) -> None:
        self.db = db_manager

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days: int = 7) -> List[Tuple[str, int]]:
        """Battle frequency per player inside a sliding time window of `days` days."""
        return self._activity_ranking_at(days, time.time())

    def _activity_ranking_at(self, days: int, now: float) -> List[Tuple[str, int]]:
        if days <= 0:
            raise ValueError("days must be positive")
        window = days * SECONDS_PER_DAY
        window_start = now - window
        names = self.db.get_player_names()
        events = sorted(
            (int(row["start_time"]), row["player1_id"], row["player2_id"])
            for row in self.db.list_games()
        )
        windows: Dict[int, collections.deque] = collections.defaultdict(collections.deque)
        for ts, p1, p2 in events:
            if ts > now:
                break
            for pid in (p1, p2):
                queue = windows[pid]
                queue.append(ts)
                while queue and queue[0] < ts - window:
                    queue.popleft()
        ranking = []
        for pid, queue in windows.items():
            while queue and queue[0] < window_start:
                queue.popleft()
            if queue:
                ranking.append((names.get(pid, f"玩家{pid}"), len(queue)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # --------------------------------------------------------------- win rate
    def _player_finished_games(self, player_id: int, game_type: Optional[str] = None):
        return [
            g for g in self.db.get_finished_games(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]

    def get_win_rate(self, player_id: int, game_type: Optional[str] = None) -> float:
        games = self._player_finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id: int, period: str = "weekly",
                               game_type: Optional[str] = None) -> List[Tuple[str, int, int, float]]:
        """Returns (period label, games, wins, win rate) sorted by period."""
        formats = {"weekly": "%G-W%V", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets: Dict[str, List[int]] = collections.defaultdict(lambda: [0, 0])
        for g in self._player_finished_games(player_id, game_type):
            ts = g["end_time"] or g["start_time"]
            key = datetime.fromtimestamp(int(ts)).strftime(formats[period])
            buckets[key][0] += 1
            if g["winner_id"] == player_id:
                buckets[key][1] += 1
        return [(key, v[0], v[1], v[1] / v[0]) for key, v in sorted(buckets.items())]

    def get_win_rate_by_opponent_level(self, player_id: int,
                                       game_type: Optional[str] = None
                                       ) -> Dict[str, Tuple[int, int, float]]:
        """Win rate grouped by opponent level (新手 / 进阶 / 高手)."""
        finished = self.db.get_finished_games(None)
        counts: collections.Counter = collections.Counter()
        for g in finished:
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
        result = {"新手": [0, 0], "进阶": [0, 0], "高手": [0, 0]}
        for g in self._player_finished_games(player_id, game_type):
            opponent = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = classify_opponent_level(counts.get(opponent, 0))
            result[level][0] += 1
            if g["winner_id"] == player_id:
                result[level][1] += 1
        return {
            level: (games, wins, (wins / games) if games else 0.0)
            for level, (games, wins) in result.items()
        }

    # ------------------------------------------------------- behaviour analysis
    def _move_sequences(self, game_type: str, prefix_len: int = OPENING_LENGTH) -> List[List[str]]:
        sequences = []
        for g in self.db.get_finished_games(game_type):
            moves = [m for m in g["move_sequence"].split(";") if m]
            if moves:
                sequences.append(moves[:prefix_len])
        return sequences

    def mine_frequent_sequences(self, game_type: str = "gomoku", min_support: int = 2,
                                max_len: int = 4, prefix_len: int = OPENING_LENGTH,
                                top_n: int = 10) -> List[Tuple[Tuple[str, ...], int]]:
        sequences = self._move_sequences(game_type, prefix_len)
        if not sequences:
            return []
        results = prefixspan(sequences, min_support, max_len)
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results[:top_n]

    def build_opening_heatmap(self) -> List[List[int]]:
        """Counts how often each Gomoku cell is played within the opening moves."""
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        for seq in self._move_sequences("gomoku", OPENING_LENGTH):
            for token in seq:
                match = _GOMOKU_TOKEN_RE.match(token)
                if not match:
                    continue
                col = ord(match.group(1).upper()) - ord("A")
                row = int(match.group(2)) - 1
                if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
                    grid[row][col] += 1
        return grid

    @staticmethod
    def render_heatmap(grid: List[List[int]]) -> str:
        size = len(grid)
        peak = max((max(row) for row in grid), default=0)
        lines = [
            f"开局热力图 (前{OPENING_LENGTH}手, 五子棋) - ASCII 热力图",
            "    " + "".join(f"{chr(ord('A') + c)} " for c in range(size)),
        ]
        top = len(HEAT_CHARS) - 1
        for r in range(size):
            cells = []
            for c in range(size):
                value = grid[r][c]
                if peak == 0:
                    char = HEAT_CHARS[0]
                else:
                    char = HEAT_CHARS[min(top, round(value / peak * top))]
                cells.append(char + " ")
            lines.append(f"{r + 1:>3} " + "".join(cells).rstrip())
        lines.append(f"图例: 空格=0次 ... '@'=最高频({peak}次)")
        return "\n".join(lines)

    # ----------------------------------------------------------------- export
    @staticmethod
    def _write_section(writer, title: str, description: str, header: List[str], rows) -> None:
        writer.writerow(["# SECTION", title])
        writer.writerow(["# FIELDS", description])
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
        writer.writerow([])

    def export_csv(self, filepath: str, days: int = 7) -> str:
        names = self.db.get_player_names()
        buffer = io.StringIO()
        writer = csv.writer(buffer)

        ranking = self._activity_ranking_at(days, time.time())
        self._write_section(
            writer,
            "活跃度排名",
            f"近{days}天对局频次(滑动窗口): rank=排名, player_name=玩家名称, battle_count=对局次数",
            ["rank", "player_name", "battle_count"],
            [(i + 1, name, count) for i, (name, count) in enumerate(ranking)],
        )

        win_rows = []
        for pid, name in sorted(names.items()):
            for gt in (None, "gomoku", "xiangqi"):
                games = self._player_finished_games(pid, gt)
                if not games:
                    continue
                wins = sum(1 for g in games if g["winner_id"] == pid)
                win_rows.append((name, _GAME_TYPE_LABELS[gt], len(games), wins,
                                 round(wins / len(games), 4)))
        self._write_section(
            writer,
            "胜率统计",
            "player_name=玩家名称, game_type=对局类型, finished_games=已完成对局数, "
            "wins=胜场, win_rate=胜率",
            ["player_name", "game_type", "finished_games", "wins", "win_rate"],
            win_rows,
        )

        seq_rows = []
        for gt in ("gomoku", "xiangqi"):
            for pattern, support in self.mine_frequent_sequences(gt, top_n=20):
                seq_rows.append((gt, " ".join(pattern), support, len(pattern)))
        self._write_section(
            writer,
            "高频走法序列",
            "game_type=对局类型, pattern=高频走法序列(前10手内), support=支持度(对局数), "
            "length=序列长度",
            ["game_type", "pattern", "support", "length"],
            seq_rows,
        )

        grid = self.build_opening_heatmap()
        heat_rows = []
        for r, row in enumerate(grid):
            for c, count in enumerate(row):
                if count > 0:
                    heat_rows.append((f"{chr(ord('A') + c)}{r + 1}", count))
        self._write_section(
            writer,
            "开局热力图",
            "position=五子棋坐标, count=开局阶段落子次数",
            ["position", "count"],
            heat_rows,
        )

        directory = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(directory, exist_ok=True)
        with open(filepath, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write(buffer.getvalue())
        return filepath
