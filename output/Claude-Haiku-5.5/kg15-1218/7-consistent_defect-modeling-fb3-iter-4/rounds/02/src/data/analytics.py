"""Analytics: activity ranking, win rates, opening heatmap, sequence mining and CSV export."""
import csv
import re
import time
from collections import Counter, defaultdict

from data.database import to_player_id

DAY_SECONDS = 86400
PERIOD_TYPES = ("weekly", "monthly", "all")
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
SHADES = " .:-=+*#%@"
GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)-?([a-i])(\d)$")


class AnalyticsCenter:
    """Computes statistics from stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- player activity -----
    def get_activity_ranking(self, days):
        """Sliding-window battle frequency ranking over the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        window_start = time.time() - days * DAY_SECONDS
        window_games = [g for g in self.db.get_games_since(window_start)
                        if g["start_time"] >= window_start]
        counts = Counter()
        for game in window_games:
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        names = self.db.player_name_map()
        ranked = sorted(counts.items(), key=lambda item: (-item[1], names.get(item[0], item[0])))
        return [(names.get(pid, pid), count) for pid, count in ranked]

    # ----- win rates -----
    def _finished_games_of(self, player_id, game_type=None):
        pid = to_player_id(player_id)
        return [g for g in self.db.get_finished_games(game_type)
                if pid in (g["player1_id"], g["player2_id"])]

    def get_win_rate(self, player_id, game_type=None):
        pid = to_player_id(player_id)
        games = self._finished_games_of(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def _opponent_levels(self):
        """Map player_id -> number of finished games."""
        totals = Counter()
        for game in self.db.get_finished_games():
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        return totals

    @staticmethod
    def _level_of(game_count):
        if game_count < 5:
            return "novice"
        if game_count < 20:
            return "intermediate"
        return "expert"

    @staticmethod
    def _period_key(timestamp, period_type):
        if period_type == "weekly":
            return time.strftime("%Y-W%W", time.localtime(timestamp))
        if period_type == "monthly":
            return time.strftime("%Y-%m", time.localtime(timestamp))
        return "all"

    def get_win_rate_statistics(self, player_id, period_type="monthly", game_type=None, opponent_level=None):
        """WinRateStatistic records grouped by game type, period and opponent level."""
        if period_type not in PERIOD_TYPES:
            raise ValueError(f"unsupported period type: {period_type}")
        if opponent_level is not None and opponent_level not in OPPONENT_LEVELS:
            raise ValueError(f"unsupported opponent level: {opponent_level}")
        pid = to_player_id(player_id)
        totals = self._opponent_levels()
        groups = defaultdict(lambda: [0, 0])  # key -> [wins, total]
        for game in self._finished_games_of(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = self._level_of(totals.get(opponent, 0))
            if opponent_level is not None and level != opponent_level:
                continue
            when = game["end_time"] or game["start_time"]
            key = (game["game_type"], self._period_key(when, period_type), level)
            groups[key][1] += 1
            if game["winner_id"] == pid:
                groups[key][0] += 1
        results = []
        for key in sorted(groups):
            wins, total = groups[key]
            results.append({
                "gameType": key[0],
                "periodType": key[1],
                "opponentLevel": key[2],
                "wins": wins,
                "totalGames": total,
                "winRate": wins / total if total else 0.0,
            })
        return results

    # ----- opening heatmap -----
    @staticmethod
    def _board_dims(game_type):
        if game_type == "gomoku":
            return 15, 15
        if game_type == "xiangqi":
            return 10, 9
        raise ValueError(f"unsupported game type: {game_type}")

    @staticmethod
    def _token_cell(game_type, token):
        """Return (row, col) of the move's target cell, or None if unparsable."""
        if game_type == "gomoku":
            match = GOMOKU_TOKEN.match(token)
            if not match:
                return None
            return int(match.group(2)) - 1, ord(match.group(1)) - ord("A")
        match = XIANGQI_TOKEN.match(token)
        if not match:
            return None
        return int(match.group(4)), ord(match.group(3)) - ord("a")

    @staticmethod
    def _shade(value, peak):
        if value == 0 or peak == 0:
            return " "
        index = 1 + int((value - 1) * (len(SHADES) - 2) / max(peak - 1, 1))
        return SHADES[min(index, len(SHADES) - 1)]

    def _render_heatmap(self, counts, game_type):
        rows = len(counts)
        cols = len(counts[0])
        peak = max(max(row) for row in counts)
        if game_type == "gomoku":
            row_labels = [str(r + 1) for r in range(rows)]
            col_labels = [chr(ord("A") + c) for c in range(cols)]
        else:
            row_labels = [str(r) for r in range(rows)]
            col_labels = [chr(ord("a") + c) for c in range(cols)]
        lines = ["    " + "".join(f"{label:<3}" for label in col_labels)]
        for r in range(rows):
            cells = "".join(f"{self._shade(v, peak) * 2:<3}" for v in counts[r])
            lines.append(f"{row_labels[r]:>2}  {cells}".rstrip())
        lines.append(f"图例: 空白=0次, 字符越密集出现越频繁, '@'=峰值({peak}次)")
        return "\n".join(lines)

    def build_opening_heatmap(self, game_type):
        """Count every move played in all games of a type and render an ASCII heatmap."""
        rows, cols = self._board_dims(game_type)
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db.get_games_by_type(game_type):
            for token in game["move_sequence"].split():
                cell = self._token_cell(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
        return {
            "gameType": game_type,
            "generatedAt": time.time(),
            "asciiOutput": self._render_heatmap(counts, game_type),
            "cells": counts,
        }

    # ----- sequence pattern mining -----
    def mine_sequence_patterns(self, game_type, lengths=(2, 3), min_support=2, top_k=10):
        """Frequent contiguous move sequences (SPMF-style). Support = number of games containing it."""
        support = Counter()
        for game in self.db.get_games_by_type(game_type):
            tokens = game["move_sequence"].split()
            seen = set()
            for n in lengths:
                for i in range(len(tokens) - n + 1):
                    seen.add(" ".join(tokens[i:i + n]))
            support.update(seen)
        patterns = [{"sequence": seq, "support": count}
                    for seq, count in support.items() if count >= min_support]
        patterns.sort(key=lambda p: (-p["support"], -len(p["sequence"]), p["sequence"]))
        return patterns[:top_k]

    # ----- export -----
    def export_report_csv(self, file_path, report_type, days=7):
        """Export an analysis report to CSV with a field description header.

        report_type: 'activity' | 'winrate' | 'sequences'
        """
        if report_type == "activity":
            descriptions = [
                "rank: 排名（按窗口内对局次数降序）",
                "player_name: 玩家名称",
                f"battle_count: 最近{days}天内参与的对局次数",
            ]
            header = ["rank", "player_name", "battle_count"]
            rows = [[i + 1, name, count]
                    for i, (name, count) in enumerate(self.get_activity_ranking(days))]
        elif report_type == "winrate":
            descriptions = [
                "player_name: 玩家名称",
                "game_type: 游戏类型 (gomoku/xiangqi)",
                "period_type: 统计周期 (weekly/monthly/all)",
                "opponent_level: 对手等级 (novice/intermediate/expert)",
                "wins: 获胜局数",
                "total_games: 已完成对局总数",
                "win_rate: 胜率 (0-1)",
            ]
            header = ["player_name", "game_type", "period_type", "opponent_level",
                      "wins", "total_games", "win_rate"]
            rows = []
            for player in self.db.list_players():
                for stat in self.get_win_rate_statistics(player["player_id"], "monthly"):
                    rows.append([player["name"], stat["gameType"], stat["periodType"],
                                 stat["opponentLevel"], stat["wins"], stat["totalGames"],
                                 round(stat["winRate"], 4)])
        elif report_type == "sequences":
            descriptions = [
                "game_type: 游戏类型 (gomoku/xiangqi)",
                "sequence: 连续走法序列",
                "support: 包含该序列的对局数",
            ]
            header = ["game_type", "sequence", "support"]
            rows = []
            for gtype in ("gomoku", "xiangqi"):
                for pattern in self.mine_sequence_patterns(gtype, top_k=50):
                    rows.append([gtype, pattern["sequence"], pattern["support"]])
        else:
            raise ValueError(f"unsupported report type: {report_type}")

        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in descriptions:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
