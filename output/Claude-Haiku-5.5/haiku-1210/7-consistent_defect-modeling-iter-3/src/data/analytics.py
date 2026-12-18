"""Data analysis center: activity ranking, win rates, move patterns, heatmaps and CSV export."""

import csv
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime

from data.database import VALID_GAME_TYPES

SECONDS_PER_DAY = 86400
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
GOMOKU_SIZE = 15
XIANGQI_COLUMNS = "ABCDEFGHI"
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
HEAT_CHARS = ".:-=+*#%@"
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
OPPONENT_LEVELS = ("novice", "intermediate", "expert")


@dataclass
class ExportFile:
    filePath: str
    format: str
    headerDescription: str


def classify_opponent_level(finished_games):
    """Opponent level derived from the number of finished battles."""
    if finished_games >= 20:
        return "expert"
    if finished_games >= 5:
        return "intermediate"
    return "novice"


class AnalyticsCenter:
    """Computes statistics over the stored battle data."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _validate_game_type(self, game_type):
        if game_type is not None and game_type not in VALID_GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")

    def _player_names(self):
        rows = self.db.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _finished_games_for(self, player_id, game_type=None):
        sql = (
            "SELECT * FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, tuple(params))

    def _finished_counts(self):
        rows = self.db.fetch_all(
            "SELECT player1_id AS pid FROM games WHERE status = 'finished' "
            "UNION ALL SELECT player2_id AS pid FROM games WHERE status = 'finished'"
        )
        counts = {}
        for row in rows:
            counts[row["pid"]] = counts.get(row["pid"], 0) + 1
        return counts

    # ----- player activity (sliding window frequency) -----
    def get_frequency_ranking(self, days=7, now=None):
        """Rank players by battles started inside a sliding window of `days` days."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        games = self.db.fetch_all(
            "SELECT player1_id, player2_id FROM games WHERE start_time >= ? AND start_time <= ?",
            (window_start, now),
        )
        counts = {}
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                counts[pid] = counts.get(pid, 0) + 1
        names = self._player_names()
        ordered = sorted(counts.items(), key=lambda item: (-item[1], names.get(item[0], item[0])))
        return [
            {
                "rank": rank,
                "playerId": pid,
                "name": names.get(pid, pid),
                "battleCount": count,
                "windowDays": days,
            }
            for rank, (pid, count) in enumerate(ordered, start=1)
        ]

    def get_activity_ranking(self, days=7, now=None):
        """Return a list of (player name, battle count) for the last `days` days."""
        return [
            (entry["name"], entry["battleCount"])
            for entry in self.get_frequency_ranking(days, now)
        ]

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        self._validate_game_type(game_type)
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        """Win rate per weekly or monthly period. Returns a list of dicts."""
        self._validate_game_type(game_type)
        if period_type not in PERIOD_FORMATS:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        fmt = PERIOD_FORMATS[period_type]
        buckets = {}
        for game in self._finished_games_for(player_id, game_type):
            label = datetime.fromtimestamp(game["start_time"]).strftime(fmt)
            bucket = buckets.setdefault(label, {"totalGames": 0, "wins": 0})
            bucket["totalGames"] += 1
            if game["winner_id"] == player_id:
                bucket["wins"] += 1
        return [
            {
                "gameType": game_type or "all",
                "periodType": period_type,
                "period": label,
                "totalGames": data["totalGames"],
                "wins": data["wins"],
                "winRate": data["wins"] / data["totalGames"],
            }
            for label, data in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (novice / intermediate / expert)."""
        self._validate_game_type(game_type)
        counts = self._finished_counts()
        buckets = {level: {"totalGames": 0, "wins": 0} for level in OPPONENT_LEVELS}
        for game in self._finished_games_for(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = classify_opponent_level(counts.get(opponent, 0))
            buckets[level]["totalGames"] += 1
            if game["winner_id"] == player_id:
                buckets[level]["wins"] += 1
        for data in buckets.values():
            data["winRate"] = data["wins"] / data["totalGames"] if data["totalGames"] else 0.0
        return buckets

    # ----- move behaviour -----
    def _move_sequences(self, game_type, opening_length=None):
        rows = self.db.fetch_all(
            "SELECT m.game_id, m.notation FROM moves m JOIN games g ON g.game_id = m.game_id "
            "WHERE g.game_type = ? AND m.is_undone = 0 ORDER BY m.game_id, m.move_number",
            (game_type,),
        )
        sequences = {}
        for row in rows:
            sequences.setdefault(row["game_id"], []).append(row["notation"])
        if opening_length is not None:
            sequences = {gid: seq[:opening_length] for gid, seq in sequences.items()}
        return sequences

    def get_move_sequence_patterns(self, game_type, min_support=2, max_length=3,
                                   opening_length=None, top_n=None):
        """Mine frequent contiguous move sequences (SPMF-style support counting).

        Returns a list of (sequence, support) where support is the number of
        battles containing the sequence.
        """
        self._validate_game_type(game_type)
        if max_length < 2:
            raise ValueError("max_length must be at least 2")
        support = {}
        for moves in self._move_sequences(game_type, opening_length).values():
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(moves) - length + 1):
                    seen.add(" -> ".join(moves[start:start + length]))
            for pattern in seen:
                support[pattern] = support.get(pattern, 0) + 1
        patterns = [(seq, count) for seq, count in support.items() if count >= min_support]
        patterns.sort(key=lambda item: (-item[1], -item[0].count("->"), item[0]))
        return patterns[:top_n] if top_n else patterns

    def _count_moves(self, game_type):
        rows = self.db.fetch_all(
            "SELECT m.game_id, m.notation FROM moves m JOIN games g ON g.game_id = m.game_id "
            "WHERE g.game_type = ? AND m.is_undone = 0",
            (game_type,),
        )
        counts = {}
        games = set()
        for row in rows:
            counts[row["notation"]] = counts.get(row["notation"], 0) + 1
            games.add(row["game_id"])
        return counts, len(games)

    def get_opening_heatmap(self, game_type):
        """Count every move played across all battles of a game type."""
        self._validate_game_type(game_type)
        if game_type is None:
            raise ValueError("game_type is required for the heatmap")
        counts, sources = self._count_moves(game_type)
        cells = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return {
            "gameType": game_type,
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "cells": cells,
            "sourceBattles": sources,
            "counts": counts,
        }

    @staticmethod
    def _cell_for(game_type, notation):
        """Map a stored notation to a (row, col) cell on the board."""
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-O])(\d{1,2})", notation.upper())
            if not match:
                return None
            row = int(match.group(2)) - 1
            col = GOMOKU_COLUMNS.index(match.group(1))
            if 0 <= row < GOMOKU_SIZE:
                return row, col
            return None
        match = re.fullmatch(r"([A-I])(\d)([A-I])(\d)", notation.upper())
        if not match:
            return None
        return int(match.group(4)), XIANGQI_COLUMNS.index(match.group(3))

    @staticmethod
    def _heat_char(count, max_count):
        if count <= 0:
            return " "
        index = min(len(HEAT_CHARS) - 1, int(count * len(HEAT_CHARS) / max_count))
        return HEAT_CHARS[index]

    def render_heatmap(self, game_type):
        """ASCII visual opening heatmap for the given game type."""
        heatmap = self.get_opening_heatmap(game_type)
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
            col_labels = GOMOKU_COLUMNS
        else:
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
            col_labels = XIANGQI_COLUMNS
        grid = [[0] * cols for _ in range(rows)]
        for notation, count in heatmap["counts"].items():
            cell = self._cell_for(game_type, notation)
            if cell is not None:
                grid[cell[0]][cell[1]] += count
        max_count = max((max(line) for line in grid), default=0) or 1
        total = sum(heatmap["counts"].values())
        lines = [
            f"Opening Heatmap [{game_type}] battles={heatmap['sourceBattles']} moves={total}",
            "    " + " ".join(col_labels[:cols]),
        ]
        for r in range(rows):
            cells = " ".join(self._heat_char(grid[r][c], max_count) for c in range(cols))
            lines.append(f"{r + 1:>3} {cells}" if game_type == "gomoku" else f"{r:>3} {cells}")
        lines.append(f"Legend: blank=0, '{HEAT_CHARS[0]}'=lowest ... '{HEAT_CHARS[-1]}'=highest")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, kind, file_path, game_type="gomoku", player_id=None,
                   days=7, period_type="weekly"):
        """Export an analysis result to CSV with a field description header."""
        if kind == "ranking":
            description = [
                "rank: position of the player in the sliding-window activity ranking",
                "playerId: unique player identifier",
                "name: player display name",
                "battleCount: battles started inside the window",
                "windowDays: window length in days",
            ]
            header = ["rank", "playerId", "name", "battleCount", "windowDays"]
            rows = [
                [e["rank"], e["playerId"], e["name"], e["battleCount"], e["windowDays"]]
                for e in self.get_frequency_ranking(days)
            ]
        elif kind == "win_rate":
            if not player_id:
                raise ValueError("player_id is required for win_rate export")
            description = [
                "gameType: game type filter (all = every game type)",
                "periodType: weekly or monthly aggregation",
                "period: period label",
                "totalGames: finished battles in the period",
                "wins: battles won in the period",
                "winRate: wins divided by totalGames",
            ]
            header = ["gameType", "periodType", "period", "totalGames", "wins", "winRate"]
            rows = [
                [r["gameType"], r["periodType"], r["period"], r["totalGames"],
                 r["wins"], f"{r['winRate']:.4f}"]
                for r in self.get_win_rate_by_period(player_id, period_type, game_type)
            ]
        elif kind == "patterns":
            description = [
                "sequence: consecutive moves joined by ' -> '",
                "support: number of battles containing the sequence",
            ]
            header = ["sequence", "support"]
            rows = [[seq, support] for seq, support in self.get_move_sequence_patterns(game_type)]
        elif kind == "heatmap":
            heatmap = self.get_opening_heatmap(game_type)
            description = [
                "moveNotation: move coordinate as played",
                "count: number of times the move was played across all battles",
            ]
            header = ["moveNotation", "count"]
            rows = [[notation, count] for notation, count in heatmap["cells"]]
        else:
            raise ValueError(f"unknown export kind: {kind}")

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description:
                handle.write("# " + line + "\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return ExportFile(filePath=file_path, format="CSV", headerDescription="; ".join(description))
