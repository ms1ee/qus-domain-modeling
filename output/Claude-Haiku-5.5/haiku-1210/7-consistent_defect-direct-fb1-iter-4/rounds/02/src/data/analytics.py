"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""
import csv
import os
import re
import time
from collections import defaultdict, deque

from utils.config import EXPORT_DIR

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
HEATMAP_SHADES = " .:-=+*#%@"
_GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")


def parse_gomoku_token(token):
    """Convert a gomoku move token such as 'H8' into a 0-based (row, col)."""
    match = _GOMOKU_TOKEN.fullmatch(token.strip().upper())
    if not match:
        return None
    row = int(match.group(2)) - 1
    col = ord(match.group(1)) - ord("A")
    if not (0 <= row < GOMOKU_SIZE):
        return None
    return row, col


def opponent_level(game_count):
    """Classify an opponent by the number of finished battles they have played."""
    if game_count < 5:
        return "novice"
    if game_count < 20:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_players()}

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.query(sql, params)

    # ----- activity -----
    def get_activity_ranking(self, days=7, now=None):
        """Rank players by battles started within the last `days` days.

        Uses a sliding time window: games are scanned in chronological order and
        the window keeps only games whose start time lies inside [now - days, now].
        Returns a list of (player name, battle count) sorted by count descending.
        """
        if now is None:
            now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        games = self.db_manager.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time <= ? ORDER BY start_time ASC",
            (now,),
        )
        window = deque()
        counts = defaultdict(int)

        for game in games:
            window.append(game)
            for pid in (game["player1_id"], game["player2_id"]):
                counts[pid] += 1
            while window and window[0]["start_time"] < window_start:
                expired = window.popleft()
                for pid in (expired["player1_id"], expired["player2_id"]):
                    counts[pid] -= 1
                    if counts[pid] <= 0:
                        del counts[pid]

        names = self._player_names()
        ranking = [
            (names.get(pid, f"玩家{pid}"), count)
            for pid, count in counts.items()
            if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        rows = self._finished_games(player_id, game_type)
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == player_id)
        return wins / len(rows)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate}. period is 'weekly' or 'monthly'."""
        formats = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
        if period not in formats:
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = defaultdict(lambda: [0, 0])
        for row in self._finished_games(player_id, game_type):
            timestamp = row["end_time"] or row["start_time"]
            key = time.strftime(formats[period], time.localtime(timestamp))
            stats[key][1] += 1
            if row["winner_id"] == player_id:
                stats[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(stats.items())}

    def _finished_counts(self):
        counts = defaultdict(int)
        rows = self.db_manager.query(
            "SELECT player1_id, player2_id FROM games WHERE status = 'finished'"
        )
        for row in rows:
            counts[row["player1_id"]] += 1
            counts[row["player2_id"]] += 1
        return counts

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win_rate} where level describes the opponent's experience."""
        counts = self._finished_counts()
        buckets = defaultdict(lambda: [0, 0])
        for row in self._finished_games(player_id, game_type):
            opponent = row["player2_id"] if row["player1_id"] == player_id else row["player1_id"]
            level = opponent_level(counts.get(opponent, 0))
            buckets[level][1] += 1
            if row["winner_id"] == player_id:
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ----- behaviour analysis -----
    def _games_with_moves(self, game_type):
        sql = "SELECT move_sequence FROM games WHERE move_sequence != ''"
        params = []
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.query(sql, params)

    def get_frequent_sequences(self, game_type="gomoku", length=3, min_support=2):
        """Mine frequent contiguous move sequences of length 2..length.

        Support is the number of games containing the sequence at least once.
        Returns a list of (tuple_of_moves, support) sorted by support descending.
        """
        support = defaultdict(int)
        for row in self._games_with_moves(game_type):
            tokens = row["move_sequence"].split()
            seen = set()
            for size in range(2, length + 1):
                for start in range(len(tokens) - size + 1):
                    seen.add(tuple(tokens[start:start + size]))
            for seq in seen:
                support[seq] += 1
        result = [(seq, count) for seq, count in support.items() if count >= min_support]
        result.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return result

    def get_opening_heatmap(self, game_type="gomoku", size=GOMOKU_SIZE):
        """Count how many times each board point was played across all games."""
        grid = [[0] * size for _ in range(size)]
        for row in self._games_with_moves(game_type):
            for token in row["move_sequence"].split():
                pos = parse_gomoku_token(token)
                if pos is None:
                    continue
                r, c = pos
                if r < size and c < size:
                    grid[r][c] += 1
        return grid

    @staticmethod
    def render_heatmap(grid):
        """Render a count grid as an ASCII heatmap."""
        if not grid:
            return "(no data)"
        size = len(grid)
        peak = max(max(row) for row in grid)
        lines = ["    " + "".join(chr(ord("A") + c) + " " for c in range(size))]
        for r, row in enumerate(grid):
            cells = []
            for value in row:
                if peak == 0 or value == 0:
                    char = HEATMAP_SHADES[0]
                else:
                    index = 1 + int(round((value / peak) * (len(HEATMAP_SHADES) - 2)))
                    char = HEATMAP_SHADES[min(index, len(HEATMAP_SHADES) - 1)]
                cells.append(char + " ")
            lines.append(f"{r + 1:>3} " + "".join(cells))
        legend = "Legend: '.' few -> '@' most (peak = {})".format(peak)
        lines.append(legend)
        return "\n".join(lines)

    # ----- export -----
    def export_analysis_to_csv(self, filepath=None, days=7, game_type="gomoku"):
        """Export all analysis results to a CSV file and return its path."""
        if filepath is None:
            filepath = os.path.join(EXPORT_DIR, f"analysis_{int(time.time())}.csv")
        directory = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(directory, exist_ok=True)

        with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            writer.writerow(["# SECTION: ACTIVITY_RANKING"])
            writer.writerow([f"# player_name: display name; battle_count: battles started in the last {days} days"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# SECTION: WIN_RATE"])
            writer.writerow(["# player_id: unique player identifier; player_name: display name; "
                             "finished_battles: completed battles; win_rate: wins divided by finished battles"])
            writer.writerow(["player_id", "player_name", "finished_battles", "win_rate"])
            names = self._player_names()
            for pid, name in names.items():
                finished = len(self._finished_games(pid, game_type))
                writer.writerow([pid, name, finished, f"{self.get_win_rate(pid, game_type):.4f}"])
            writer.writerow([])

            writer.writerow(["# SECTION: FREQUENT_MOVE_SEQUENCES"])
            writer.writerow(["# sequence: consecutive moves joined by ' -> '; support: number of games containing it"])
            writer.writerow(["sequence", "support"])
            for seq, support in self.get_frequent_sequences(game_type="gomoku"):
                writer.writerow([" -> ".join(seq), support])
            writer.writerow([])

            writer.writerow(["# SECTION: OPENING_HEATMAP"])
            writer.writerow(["# row: board row number (1-15); columns A-O: number of times the point was played"])
            heat = self.get_opening_heatmap("gomoku")
            writer.writerow(["row"] + [chr(ord("A") + c) for c in range(GOMOKU_SIZE)])
            for r, row in enumerate(heat):
                writer.writerow([r + 1] + row)
        return filepath
