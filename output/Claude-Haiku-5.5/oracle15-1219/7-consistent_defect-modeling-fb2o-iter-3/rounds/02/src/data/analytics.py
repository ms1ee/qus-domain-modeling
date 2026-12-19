"""Data analysis center: activity ranking, win rates, opening heatmap,
sequence pattern mining and CSV export."""

import csv
import os
import time
from collections import Counter, deque

from data.database import GAME_TYPES
from game.gomoku import BOARD_SIZE as GOMOKU_SIZE, COLUMN_LETTERS, parse_gomoku_position
from game.xiangqi import COLS as XQ_COLS, ROWS as XQ_ROWS, FILE_LETTERS, parse_xiangqi_move

DAY_SECONDS = 86400
STRONG_THRESHOLD = 0.6
AVERAGE_THRESHOLD = 0.4
HEAT_RAMP = ".:-=+*#%@"

EXPORT_DESCRIPTION = [
    "Field description:",
    "section - analysis category (activity_ranking, win_rate, sequence_pattern, opening_heatmap)",
    "key - subject: player name / gameType|period|opponentLevel / move pattern / gameType|cell",
    "value - metric value: battle count, win rate (0-1), support (games), or move count",
    "description - meaning of the value",
]


def _tally(games):
    """Return {player_id: [wins, total]} over the given finished games."""
    table = {}
    for game in games:
        for pid in (game["player1_id"], game["player2_id"]):
            entry = table.setdefault(pid, [0, 0])
            entry[1] += 1
            if game["winner_id"] == pid:
                entry[0] += 1
    return table


def _level_of(rate):
    if rate is None:
        return "unknown"
    if rate >= STRONG_THRESHOLD:
        return "strong"
    if rate >= AVERAGE_THRESHOLD:
        return "average"
    return "weak"


def _period_label(timestamp, period_type):
    pattern = "%Y-W%W" if period_type == "weekly" else "%Y-%m"
    return time.strftime(pattern, time.localtime(timestamp))


def cell_label(game_type, row, col):
    if game_type == "gomoku":
        return f"{COLUMN_LETTERS[col]}{row + 1}"
    return f"{FILE_LETTERS[col]}{9 - row}"


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    # ----- activity -------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle count per player inside a sliding time window ending at `now`.

        Every recorded battle counts toward the window it starts in, regardless of
        status. Returns (player name, battle count) pairs sorted by count descending.
        """
        now = time.time() if now is None else now
        window_start = now - days * DAY_SECONDS
        games = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games ORDER BY start_time"
        )
        window = deque()
        counts = Counter()
        for game in games:
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        # slide the left edge of the window forward to the window start
        while window and window[0]["start_time"] < window_start:
            old = window.popleft()
            counts[old["player1_id"]] -= 1
            counts[old["player2_id"]] -= 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), n) for pid, n in counts.items() if n > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        table = _tally(self.db.get_finished_games(game_type))
        entry = table.get(player_id)
        if not entry or entry[1] == 0:
            return 0.0
        return entry[0] / entry[1]

    def get_win_rate_statistics(self, period_type="monthly", game_type=None):
        """Win rate grouped by game type, period and opponent level.

        Each finished battle contributes one observation per side.
        """
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        games = self.db.get_finished_games(game_type)
        table = _tally(games)
        rates = {pid: (e[0] / e[1] if e[1] else None) for pid, e in table.items()}
        totals = Counter()
        wins = Counter()
        for game in games:
            sides = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for me, opponent in sides:
                level = _level_of(rates.get(opponent))
                key = (game["game_type"], _period_label(game["start_time"], period_type), level)
                totals[key] += 1
                if game["winner_id"] == me:
                    wins[key] += 1
        result = []
        for key in sorted(totals):
            game_kind, period, level = key
            result.append({
                "gameType": game_kind,
                "periodType": period_type,
                "period": period,
                "opponentLevel": level,
                "battles": totals[key],
                "winRate": round(wins[key] / totals[key], 4),
            })
        return result

    # ----- opening heatmap ------------------------------------------------------
    def _heat_cell(self, game_type, token):
        if game_type == "gomoku":
            return parse_gomoku_position(token)
        move = parse_xiangqi_move(token)
        return None if move is None else (move[2], move[3])

    def get_opening_heatmap(self, game_type):
        """Count how often each board cell receives a move across all games."""
        if game_type not in GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        else:
            rows, cols = XQ_ROWS, XQ_COLS
        counts = [[0] * cols for _ in range(rows)]
        records = self.db.fetch_all(
            "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        for record in records:
            for token in record["move_sequence"].split():
                cell = self._heat_cell(game_type, token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        return {"gameType": game_type, "rows": rows, "cols": cols,
                "counts": counts, "generatedAt": time.time()}

    def render_heatmap(self, heatmap):
        """Render the heatmap as an ASCII visualization."""
        game_type = heatmap["gameType"]
        counts = heatmap["counts"]
        peak = max((max(row) for row in counts), default=0) or 1
        letters = COLUMN_LETTERS if game_type == "gomoku" else FILE_LETTERS
        lines = [f"Opening Heatmap ({game_type})",
                 "scale: ' ' = 0 moves, '.' = low ... '@' = peak"]
        lines.append("   " + " ".join(letters[:heatmap["cols"]]))
        for row in range(heatmap["rows"]):
            label = (row + 1) if game_type == "gomoku" else (9 - row)
            chars = []
            for col in range(heatmap["cols"]):
                value = counts[row][col]
                if value == 0:
                    chars.append(" ")
                else:
                    index = min(len(HEAT_RAMP) - 1, int(value * (len(HEAT_RAMP) - 1) / peak))
                    chars.append(HEAT_RAMP[index])
            lines.append(f"{label:>2} " + " ".join(chars))
        return "\n".join(lines)

    # ----- sequence mining --------------------------------------------------------
    def mine_sequence_patterns(self, game_type=None, max_length=3, min_support=2):
        """Frequent contiguous move sequences (length 2..max_length).

        Each game contributes at most once per pattern, so support is the
        number of games containing the pattern.
        """
        types = [game_type] if game_type else list(GAME_TYPES)
        support = Counter()
        for kind in types:
            records = self.db.fetch_all(
                "SELECT move_sequence FROM games WHERE game_type = ? AND move_sequence <> ''",
                (kind,),
            )
            for record in records:
                tokens = record["move_sequence"].split()
                seen = set()
                for length in range(2, max_length + 1):
                    for i in range(len(tokens) - length + 1):
                        seen.add((kind, tuple(tokens[i:i + length])))
                support.update(seen)
        patterns = [
            {"gameType": kind, "patternSequence": " ".join(tup), "support": n}
            for (kind, tup), n in support.items() if n >= min_support
        ]
        patterns.sort(key=lambda p: (-p["support"], -len(p["patternSequence"].split()),
                                     p["patternSequence"]))
        return patterns

    # ----- export -----------------------------------------------------------------
    def export_csv(self, path, days=7, period_type="monthly"):
        """Export all analysis results to a CSV file with a description header."""
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            for line in EXPORT_DESCRIPTION:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(["section", "key", "value", "description"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow(["activity_ranking", name, count,
                                 f"battles in the last {days} days"])
            for stat in self.get_win_rate_statistics(period_type):
                key = f"{stat['gameType']}|{stat['period']}|{stat['opponentLevel']}"
                writer.writerow(["win_rate", key, stat["winRate"],
                                 f"win rate over {stat['battles']} observations"])
            for pattern in self.mine_sequence_patterns():
                writer.writerow(["sequence_pattern",
                                 f"{pattern['gameType']}|{pattern['patternSequence']}",
                                 pattern["support"], "number of games containing the pattern"])
            for game_type in GAME_TYPES:
                heat = self.get_opening_heatmap(game_type)
                for row in range(heat["rows"]):
                    for col in range(heat["cols"]):
                        value = heat["counts"][row][col]
                        if value:
                            writer.writerow(["opening_heatmap",
                                             f"{game_type}|{cell_label(game_type, row, col)}",
                                             value, "number of moves placed on the cell"])
        return path
