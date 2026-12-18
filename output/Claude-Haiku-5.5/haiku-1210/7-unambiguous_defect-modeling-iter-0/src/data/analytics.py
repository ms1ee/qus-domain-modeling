"""Data analysis center: activity ranking, win rates, opening heatmap and CSV export."""

import csv
import os
import time
from collections import Counter

from game.gomoku import BOARD_SIZE, coordinate_to_text, parse_coordinate_text
from game.xiangqi import XIANGQI_COLS, XIANGQI_ROWS, parse_move_token

DAY_SECONDS = 86400
HEAT_SCALE = " .:-=+*#%@"
GAME_TYPES = ("gomoku", "xiangqi")
OPENING_DEPTH = 6


class AnalyticsCenter:
    """Provides statistical analysis over the stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.list_players()}

    def _player_levels(self):
        return {p["player_id"]: p["level"] for p in self.db_manager.list_players()}

    @staticmethod
    def _participates(battle, player_id):
        return player_id in (battle["player1_id"], battle["player2_id"])

    def _finished_battles(self, game_type=None):
        return self.db_manager.query_battles(game_type=game_type, status="finished")

    def _player_finished(self, player_id, game_type=None):
        return [
            b for b in self._finished_battles(game_type) if self._participates(b, player_id)
        ]

    # ------------------------------------------------------------------
    # player activity
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for battles inside the sliding window."""
        if days <= 0:
            raise ValueError("days must be positive")
        window_end = time.time()
        window_start = window_end - days * DAY_SECONDS
        battles = self.db_manager.query_battles(since=window_start)
        counts = Counter()
        for battle in battles:
            if battle["start_time"] > window_end:
                continue
            counts[battle["player1_id"]] += 1
            if battle["player2_id"] != battle["player1_id"]:
                counts[battle["player2_id"]] += 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        battles = self._player_finished(player_id, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for b in battles if b["winner_id"] == player_id)
        return wins / len(battles)

    def get_win_rate_statistics(self, player_id, period_type, game_type=None):
        """Win statistics grouped by weekly or monthly period."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        time_format = "%Y-W%W" if period_type == "weekly" else "%Y-%m"
        buckets = {}
        for battle in self._player_finished(player_id, game_type):
            period = time.strftime(time_format, time.localtime(battle["start_time"]))
            bucket = buckets.setdefault(period, [0, 0])
            bucket[1] += 1
            if battle["winner_id"] == player_id:
                bucket[0] += 1
        result = []
        for period in sorted(buckets):
            wins, total = buckets[period]
            result.append(
                {
                    "periodType": period_type,
                    "period": period,
                    "wins": wins,
                    "totalGames": total,
                    "winRate": wins / total,
                }
            )
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        levels = self._player_levels()
        buckets = {}
        for battle in self._player_finished(player_id, game_type):
            opponent = (
                battle["player2_id"]
                if battle["player1_id"] == player_id
                else battle["player1_id"]
            )
            level = levels.get(opponent, 1)
            bucket = buckets.setdefault(level, [0, 0])
            bucket[1] += 1
            if battle["winner_id"] == player_id:
                bucket[0] += 1
        result = []
        for level in sorted(buckets):
            wins, total = buckets[level]
            result.append(
                {
                    "opponentLevel": level,
                    "wins": wins,
                    "totalGames": total,
                    "winRate": wins / total,
                }
            )
        return result

    # ------------------------------------------------------------------
    # opening heatmap and sequence mining
    # ------------------------------------------------------------------
    @staticmethod
    def _board_dimensions(game_type):
        if game_type == "gomoku":
            return BOARD_SIZE, BOARD_SIZE
        if game_type == "xiangqi":
            return XIANGQI_ROWS, XIANGQI_COLS
        raise ValueError("unsupported game type: %s" % game_type)

    @staticmethod
    def _token_cells(game_type, token):
        if game_type == "gomoku":
            pos = parse_coordinate_text(token)
            return [pos] if pos else []
        parsed = parse_move_token(token)
        if parsed is None:
            return []
        return [parsed[0], parsed[1]]

    def _opening_cells(self, game_type, depth):
        counts = Counter()
        games = 0
        for battle in self._finished_battles(game_type):
            games += 1
            for token in battle["move_sequence"].split()[:depth]:
                for cell in self._token_cells(game_type, token):
                    counts[cell] += 1
        return counts, games

    @staticmethod
    def _heat_index(count, peak):
        if count <= 0 or peak <= 0:
            return 0
        return 1 + (count - 1) * (len(HEAT_SCALE) - 2) // max(1, peak - 1)

    def get_opening_heatmap(self, game_type, depth=OPENING_DEPTH):
        """Return an ASCII heatmap of the frequently used cells in opening moves."""
        rows, cols = self._board_dimensions(game_type)
        counts, games = self._opening_cells(game_type, depth)
        peak = max(counts.values()) if counts else 0
        title = "五子棋" if game_type == "gomoku" else "中国象棋"
        lines = [
            "开局热力图 (Opening Heatmap) - %s, 前 %d 手, 样本 %d 局" % (title, depth, games),
            "图例: ' '=未使用  '.'=低频 ... '@'=高频",
            "    " + " ".join(chr(ord("A") + c) for c in range(cols)),
        ]
        for r in range(rows):
            label = str(r + 1) if game_type == "gomoku" else str(r)
            cells = [
                HEAT_SCALE[self._heat_index(counts.get((r, c), 0), peak)]
                for c in range(cols)
            ]
            lines.append("%3s " % label + " ".join(cells))
        return "\n".join(lines)

    def mine_frequent_sequences(self, game_type, length=2, depth=10, min_support=2, top_n=10):
        """Mine frequent contiguous move sequences (SPMF-style support counting).

        Each finished game contributes each distinct pattern at most once.
        Returns [(sequence text, support)].
        """
        support = Counter()
        for battle in self._finished_battles(game_type):
            tokens = battle["move_sequence"].split()[:depth]
            patterns = set()
            for i in range(len(tokens) - length + 1):
                patterns.add(tuple(tokens[i:i + length]))
            for pattern in patterns:
                support[pattern] += 1
        items = [
            (" ".join(pattern), count)
            for pattern, count in support.items()
            if count >= min_support
        ]
        items.sort(key=lambda item: (-item[1], item[0]))
        return items[:top_n]

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def _cell_label(self, game_type, cell):
        row, col = cell
        if game_type == "gomoku":
            return coordinate_to_text(row, col)
        return "%d,%d" % (row, col)

    def export_analysis_csv(self, file_path, game_type=None, days=7):
        """Export analysis results to CSV with a field description header."""
        directory = os.path.dirname(file_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        types = [game_type] if game_type else list(GAME_TYPES)
        gt_label = game_type or "all"
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# FIELD DESCRIPTION"])
            writer.writerow(["field", "description"])
            writer.writerow(["section", "analysis category: activity_ranking / win_rate / move_sequence / heatmap"])
            writer.writerow(["rank", "1-based position inside the section (empty when not ranked)"])
            writer.writerow(["name", "player name, move sequence pattern or heatmap cell"])
            writer.writerow(["value", "battle count, win rate (0-1), support count or cell frequency"])
            writer.writerow(["detail", "extra information such as window size, game type or sequence length"])
            writer.writerow([])
            writer.writerow(["section", "rank", "name", "value", "detail"])

            for index, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow(["activity_ranking", index, name, count, "window=%dd" % days])

            names = self._player_names()
            for pid in sorted(names):
                rate = self.get_win_rate(pid, game_type)
                writer.writerow(["win_rate", "", names[pid], "%.4f" % rate, "game_type=%s" % gt_label])

            for gt in types:
                for length in (2, 3):
                    for index, (sequence, support) in enumerate(
                        self.mine_frequent_sequences(gt, length=length), 1
                    ):
                        writer.writerow(
                            ["move_sequence", index, sequence, support,
                             "game_type=%s;length=%d" % (gt, length)]
                        )

            for gt in types:
                counts, _games = self._opening_cells(gt, OPENING_DEPTH)
                for cell, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
                    writer.writerow(
                        ["heatmap", "", self._cell_label(gt, cell), count,
                         "game_type=%s;opening_depth=%d" % (gt, OPENING_DEPTH)]
                    )
        return file_path
