"""Data analysis center: activity ranking, win rates, move heatmaps and CSV export."""

from __future__ import annotations

import csv
import os
import time
from collections import defaultdict, deque

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_coordinate, to_coordinate
from game.xiangqi import COLS, FILE_LETTERS, ROWS, parse_xiangqi_move, to_xiangqi_coordinate

SECONDS_PER_DAY = 86400
GAME_TYPE_CHOICES = (None, "gomoku", "xiangqi")


def _level_of(total_battles):
    if total_battles < 5:
        return "novice"
    if total_battles < 20:
        return "intermediate"
    return "expert"


def _split_moves(move_sequence):
    return [token for token in (move_sequence or "").split(";") if token]


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- player activity -----
    def get_activity_ranking(self, days=7):
        """Sliding-window battle frequency ranking.

        Games are processed in chronological order; a deque holds the games
        whose start time lies inside the window [now - days, now]. Games that
        fall out of the window are removed from the left side.
        Returns a list of (player name, battle count) sorted by count desc.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        games = sorted(
            (g for g in self.db.get_games() if g["start_time"] <= now),
            key=lambda g: g["start_time"],
        )
        window = deque()
        counts = defaultdict(int)
        for game in games:
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            while window and window[0]["start_time"] < window_start:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        result = [
            (self.db.get_player_name(pid), count)
            for pid, count in counts.items() if count > 0
        ]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self.db.get_games(game_type=game_type, status="finished", player_id=player_id)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%Y-%m" if period == "monthly" else "%Y-W%W"
        stats = defaultdict(lambda: [0, 0])  # key -> [wins, total]
        for game in self.db.get_games(game_type=game_type, status="finished", player_id=player_id):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            stats[key][1] += 1
            if game["winner_id"] == player_id:
                stats[key][0] += 1
        return {key: (wins / total if total else 0.0) for key, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Opponent level is based on the opponent's total finished battles."""
        finished = self.db.get_games(status="finished")
        totals = defaultdict(int)
        for game in finished:
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        stats = {"novice": [0, 0], "intermediate": [0, 0], "expert": [0, 0]}
        for game in self.db.get_games(game_type=game_type, status="finished", player_id=player_id):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = _level_of(totals[opponent])
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        return {level: (wins / total if total else 0.0) for level, (wins, total) in stats.items()}

    # ----- behavior analysis -----
    @staticmethod
    def _grid_shape(game_type):
        if game_type == "gomoku":
            return BOARD_SIZE, BOARD_SIZE
        return ROWS, COLS

    @staticmethod
    def _cell_of_move(game_type, token):
        """Destination cell (row, col) of a move token, or None if invalid."""
        if game_type == "gomoku":
            return parse_gomoku_coordinate(token)
        parsed = parse_xiangqi_move(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    def get_move_counts(self, game_type):
        """Count every move played (destination cell) across all recorded games."""
        rows, cols = self._grid_shape(game_type)
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db.get_games(game_type=game_type):
            for token in _split_moves(game["move_sequence"]):
                cell = self._cell_of_move(game_type, token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        return counts

    def render_heatmap(self, game_type):
        """ASCII opening heatmap. '.' = no move, 1-9 = relative intensity (9 = peak)."""
        counts = self.get_move_counts(game_type)
        rows = len(counts)
        cols = len(counts[0])
        peak = max(max(row) for row in counts)
        letters = COLUMN_LETTERS if game_type == "gomoku" else FILE_LETTERS
        lines = [
            f"Opening Heatmap - {game_type} (peak count = {peak})",
            "    " + " ".join(letters[:cols]),
        ]
        for r in range(rows):
            label = r + 1 if game_type == "gomoku" else r
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    cells.append(".")
                else:
                    cells.append(str(min(9, 1 + value * 9 // peak)))
            lines.append(f"{label:>3} " + " ".join(cells))
        lines.append("Legend: '.' = no move, 1-9 = relative intensity (9 = peak)")
        return "\n".join(lines)

    def get_frequent_sequences(self, game_type=None, length=2, min_support=2, top_n=10):
        """Mine frequent contiguous move sequences (SPMF-style sequential pattern mining).

        Support = number of games in which the pattern occurs at least once.
        Returns a list of (tuple_of_moves, support) sorted by support desc.
        """
        if length < 1:
            raise ValueError("length must be >= 1")
        support = defaultdict(int)
        for game in self.db.get_games(game_type=game_type):
            tokens = _split_moves(game["move_sequence"])
            patterns = {
                tuple(tokens[i:i + length]) for i in range(len(tokens) - length + 1)
            }
            for pattern in patterns:
                support[pattern] += 1
        result = [(pattern, count) for pattern, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result[:top_n]

    # ----- export -----
    def export_csv(self, file_path, days=7):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)

            writer.writerow(["# Section: 7-day battle frequency ranking. "
                             "Fields: rank=position, player_name=display name, "
                             "battle_count=battles in the sliding window"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow([rank, name, count])
            writer.writerow([])

            writer.writerow(["# Section: win rates. Fields: player_id=player identifier, "
                             "player_name=display name, game_type=all/gomoku/xiangqi, "
                             "finished_battles=finished games, wins=victories, win_rate=wins/finished"])
            writer.writerow(["player_id", "player_name", "game_type", "finished_battles", "wins", "win_rate"])
            for player in self.db.get_players():
                pid = player["player_id"]
                for game_type in GAME_TYPE_CHOICES:
                    games = self.db.get_games(game_type=game_type, status="finished", player_id=pid)
                    wins = sum(1 for g in games if g["winner_id"] == pid)
                    rate = wins / len(games) if games else 0.0
                    writer.writerow([pid, player["name"], game_type or "all",
                                     len(games), wins, f"{rate:.4f}"])
            writer.writerow([])

            writer.writerow(["# Section: opening heatmap. Fields: game_type=game, "
                             "position=destination cell, move_count=times played"])
            writer.writerow(["game_type", "position", "move_count"])
            for game_type in ("gomoku", "xiangqi"):
                counts = self.get_move_counts(game_type)
                for r, row in enumerate(counts):
                    for c, value in enumerate(row):
                        if value:
                            position = to_coordinate(r, c) if game_type == "gomoku" \
                                else to_xiangqi_coordinate(r, c)
                            writer.writerow([game_type, position, value])
            writer.writerow([])

            writer.writerow(["# Section: frequent move sequences. Fields: game_type, "
                             "pattern=consecutive moves, support=games containing pattern"])
            writer.writerow(["game_type", "pattern", "support"])
            for game_type in ("gomoku", "xiangqi"):
                for pattern, support in self.get_frequent_sequences(game_type, length=2,
                                                                    min_support=2, top_n=50):
                    writer.writerow([game_type, " -> ".join(pattern), support])
        return file_path
