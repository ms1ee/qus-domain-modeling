"""Data analysis center: activity ranking, win rates, heatmaps, sequence mining and CSV export."""
from __future__ import annotations

import csv
import datetime
import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
GRID_SIZE = {"gomoku": (15, 15), "xiangqi": (10, 9)}
PERIOD_TYPES = ("weekly", "monthly")
SHADES = " .:-=+*#%@"

_GOMOKU_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_TOKEN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")


@dataclass
class ExportReport:
    file_path: str
    format: str
    exported_at: datetime.datetime


def opponent_level(finished_battles):
    """Classify an opponent by the number of finished battles they have played."""
    if finished_battles >= 20:
        return "高级"
    if finished_battles >= 5:
        return "中级"
    return "初级"


def period_start(timestamp, period_type):
    """Return the first day of the week (Monday) or month containing the timestamp."""
    if period_type not in PERIOD_TYPES:
        raise ValueError(f"unsupported period type: {period_type}")
    day = datetime.date.fromtimestamp(float(timestamp))
    if period_type == "monthly":
        return day.replace(day=1)
    return day - datetime.timedelta(days=day.weekday())


def parse_move_token(game_type, token):
    """Convert a move token into the board squares it touches as (row, col) tuples."""
    if game_type == "gomoku":
        match = _GOMOKU_TOKEN.match(token)
        if not match:
            return []
        col = ord(match.group(1).upper()) - ord("A")
        row = int(match.group(2)) - 1
        return [(row, col)]
    if game_type == "xiangqi":
        match = _XIANGQI_TOKEN.match(token)
        if not match:
            return []
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = 9 - int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = 9 - int(match.group(4))
        return [(from_row, from_col), (to_row, to_col)]
    return []


def prefix_span(sequences, min_support=2, max_length=3):
    """PrefixSpan-style sequential pattern mining.

    Returns a list of (pattern_list, support) where support counts distinct sequences.
    """
    results = []

    def grow(prefix, projected):
        if len(prefix) >= max_length:
            return
        candidates = {}
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            seen = set()
            for j in range(pos, len(seq)):
                item = seq[j]
                if item in seen:
                    continue
                seen.add(item)
                candidates.setdefault(item, []).append((seq_index, j + 1))
        for item, proj in candidates.items():
            support = len({seq_index for seq_index, _ in proj})
            if support < min_support:
                continue
            pattern = prefix + [item]
            results.append((pattern, support))
            grow(pattern, proj)

    grow([], [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Produces analysis results from stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.generated_at = None

    def _touch(self):
        self.generated_at = datetime.datetime.now()

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _games(self, game_type=None, finished_only=False):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        if finished_only:
            sql += " AND status = 'finished'"
        sql += " ORDER BY game_id"
        return self.db.query(sql, params)

    # ----- activity ranking (sliding window) -------------------------------
    def get_activity_ranking(self, days=7):
        """Rank players by battles started within the last `days` days.

        A sliding window over daily buckets is advanced day by day; the final
        window state gives the ranking. Returns [(player name, battle count)].
        """
        days = max(1, int(days))
        self._touch()
        games = self.db.query("SELECT player1_id, player2_id, start_time FROM games")
        per_day = defaultdict(Counter)
        for game in games:
            day = int(float(game["start_time"]) // SECONDS_PER_DAY)
            per_day[day][game["player1_id"]] += 1
            per_day[day][game["player2_id"]] += 1
        today = int(time.time() // SECONDS_PER_DAY)
        first_day = min(per_day) if per_day else today
        window = Counter()
        for day in range(first_day, today + 1):
            window.update(per_day.get(day, Counter()))
            expired = day - days
            if expired in per_day:
                window.subtract(per_day[expired])
        names = self._player_names()
        ranking = [
            (names.get(pid, pid), count) for pid, count in window.items() if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by finished battles for the player (0.0 when no battles)."""
        total = 0
        wins = 0
        for game in self._games(game_type, finished_only=True):
            if player_id in (game["player1_id"], game["player2_id"]):
                total += 1
                if game["winner_id"] == player_id:
                    wins += 1
        return wins / total if total else 0.0

    def get_win_rate_statistics(self, game_type=None, period_type="weekly"):
        """Win statistics grouped by game type, period, opponent level and player."""
        if period_type not in PERIOD_TYPES:
            raise ValueError(f"unsupported period type: {period_type}")
        games = self._games(game_type, finished_only=True)
        totals = Counter()
        for game in games:
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        aggregate = defaultdict(lambda: [0, 0])
        for game in games:
            timestamp = game["end_time"] or game["start_time"]
            period = period_start(timestamp, period_type).isoformat()
            pairs = ((game["player1_id"], game["player2_id"]), (game["player2_id"], game["player1_id"]))
            for me, opponent in pairs:
                level = opponent_level(totals[opponent])
                key = (game["game_type"], period, level, me)
                aggregate[key][0] += 1
                if game["winner_id"] == me:
                    aggregate[key][1] += 1
        names = self._player_names()
        rows = []
        for key in sorted(aggregate):
            game_kind, period, level, pid = key
            battles, wins = aggregate[key]
            rows.append({
                "game_type": game_kind,
                "period_type": period_type,
                "period_start": period,
                "opponent_level": level,
                "player_id": pid,
                "player_name": names.get(pid, pid),
                "battles": battles,
                "wins": wins,
                "win_rate": round(wins / battles, 4) if battles else 0.0,
            })
        return rows

    # ----- opening heatmap -------------------------------------------------
    def get_opening_heatmap(self, game_type):
        """Count how often each board square is played across all battles of a type."""
        if game_type not in GRID_SIZE:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = GRID_SIZE[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self._games(game_type):
            for token in (game["move_sequence"] or "").split():
                for row, col in parse_move_token(game_type, token):
                    if 0 <= row < rows and 0 <= col < cols:
                        grid[row][col] += 1
        return grid

    def render_heatmap(self, grid, game_type):
        """Render a count grid as an ASCII heatmap."""
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        max_count = max((max(row) for row in grid), default=0)
        if game_type == "xiangqi":
            col_labels = [chr(ord("a") + c) for c in range(cols)]
            row_label = lambda r: str(9 - r)
        else:
            col_labels = [chr(ord("A") + c) for c in range(cols)]
            row_label = lambda r: str(r + 1)
        lines = [f"Opening Heatmap ({game_type}) max={max_count}  图例: 空白=0, '.'=低, '@'=高"]
        lines.append("   " + "".join(f"{label:>2}" for label in col_labels))
        for r in range(rows):
            cells = []
            for c in range(cols):
                count = grid[r][c]
                if count == 0 or max_count == 0:
                    shade = " "
                else:
                    level = 1 + (count * (len(SHADES) - 2)) // max_count
                    shade = SHADES[min(level, len(SHADES) - 1)]
                cells.append(shade * 2)
            lines.append(f"{row_label(r):>2} " + "".join(cells))
        return "\n".join(lines)

    # ----- sequence pattern mining ----------------------------------------
    def mine_sequences(self, game_type=None, min_support=2, max_length=3, top_k=None):
        """Mine high-frequency move sequences. Returns [(pattern_string, support)]."""
        sequences = []
        for game in self._games(game_type):
            tokens = (game["move_sequence"] or "").split()
            if tokens:
                sequences.append(tokens)
        if not sequences:
            return []
        found = prefix_span(sequences, max(1, int(min_support)), max(1, int(max_length)))
        patterns = [(pattern, support) for pattern, support in found if len(pattern) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), " ".join(item[0])))
        result = [(" -> ".join(pattern), support) for pattern, support in patterns]
        if top_k is not None:
            result = result[: int(top_k)]
        return result

    # ----- export ----------------------------------------------------------
    def export_report(self, file_path, kind, game_type=None, days=7, period_type="weekly", min_support=2):
        """Export an analysis result to CSV with a field description header.

        kind: "ranking" | "win_rate" | "heatmap" | "patterns"
        """
        exported_at = datetime.datetime.now()
        if kind == "ranking":
            description = [
                "rank: 排名",
                "player_name: 玩家名称",
                f"battle_count: 最近{int(days)}日对局次数(滑动窗口)",
            ]
            header = ["rank", "player_name", "battle_count"]
            rows = [
                [index, name, count]
                for index, (name, count) in enumerate(self.get_activity_ranking(days), 1)
            ]
        elif kind == "win_rate":
            description = [
                "game_type: 游戏类型",
                "period_type: 统计周期(weekly/monthly)",
                "period_start: 周期起始日期",
                "opponent_level: 对手等级",
                "player_id: 玩家编号",
                "player_name: 玩家名称",
                "battles: 对局数",
                "wins: 胜场数",
                "win_rate: 胜率",
            ]
            header = ["game_type", "period_type", "period_start", "opponent_level",
                      "player_id", "player_name", "battles", "wins", "win_rate"]
            rows = [
                [s["game_type"], s["period_type"], s["period_start"], s["opponent_level"],
                 s["player_id"], s["player_name"], s["battles"], s["wins"], s["win_rate"]]
                for s in self.get_win_rate_statistics(game_type, period_type)
            ]
        elif kind == "heatmap":
            if game_type not in GRID_SIZE:
                raise ValueError("heatmap export requires a game type")
            description = [
                "cell: 棋盘坐标(五子棋如A10, 象棋如h2 ICCS格式)",
                "count: 该位置出现的次数",
            ]
            header = ["cell", "count"]
            grid = self.get_opening_heatmap(game_type)
            rows = []
            for r, line in enumerate(grid):
                for c, count in enumerate(line):
                    if game_type == "xiangqi":
                        label = f"{chr(ord('a') + c)}{9 - r}"
                    else:
                        label = f"{chr(ord('A') + c)}{r + 1}"
                    rows.append([label, count])
        elif kind == "patterns":
            description = [
                "pattern: 高频走子序列(以 -> 连接)",
                "support: 出现的对局数(支持度)",
            ]
            header = ["pattern", "support"]
            rows = []
            for pattern, support in self.mine_sequences(game_type, min_support=min_support, top_k=None):
                rows.append([pattern, support])
        else:
            raise ValueError(f"unsupported export kind: {kind}")

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["字段说明"] + description)
            writer.writerow(["导出时间", exported_at.isoformat(timespec="seconds")])
            writer.writerow(header)
            writer.writerows(rows)
        return ExportReport(file_path=file_path, format="csv", exported_at=exported_at)
