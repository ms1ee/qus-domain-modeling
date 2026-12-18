"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import csv
import re
import time
from collections import deque

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_RAMP = " .:-=+*#%@"
OPENING_LENGTH = 10
POSITION_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
OPPONENT_LEVELS = ("novice", "intermediate", "expert")


def opponent_level_from_games(finished_games):
    """Map a finished-game count to an opponent level label."""
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "expert"


def parse_position(text):
    """Parse a Gomoku coordinate such as 'H8' into a 0-based (row, col)."""
    if not isinstance(text, str):
        return None
    match = POSITION_RE.match(text.strip())
    if not match:
        return None
    col = COLUMN_LETTERS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    if not 0 <= row < BOARD_SIZE:
        return None
    return row, col


def prefixspan(sequences, min_support=2, max_length=3):
    """Mine frequent sequential patterns with the PrefixSpan projection method.

    Returns a list of (pattern tuple, support) where support is the number of
    sequences that contain the pattern as a (not necessarily contiguous) subsequence.
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        first_positions = {}
        for seq_index, start in projected:
            seq = sequences[seq_index]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                first_positions.setdefault(item, []).append((seq_index, pos + 1))
        for item in sorted(first_positions):
            new_projection = first_positions[item]
            if len(new_projection) < min_support:
                continue
            pattern = prefix + (item,)
            results.append((pattern, len(new_projection)))
            mine(pattern, new_projection)

    mine((), [(index, 0) for index in range(len(sequences))])
    return results


def render_heatmap(counts):
    """Render a 2D count matrix as an ASCII heatmap."""
    peak = max((max(row) for row in counts), default=0)
    lines = ["   " + " ".join(COLUMN_LETTERS[:len(counts[0])])]
    for row_index, row in enumerate(counts):
        cells = []
        for value in row:
            if value <= 0 or peak == 0:
                index = 0
            else:
                index = max(1, round(value / peak * (len(HEAT_RAMP) - 1)))
            cells.append(HEAT_RAMP[index])
        lines.append(f"{row_index + 1:>2} " + " ".join(cells))
    lines.append(f"Legend: '{HEAT_RAMP[0]}' = 0 ... '{HEAT_RAMP[-1]}' = peak ({peak})")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity -----
    @staticmethod
    def _sliding_window_count(sorted_times, window_length, end_time):
        """Count timestamps within the window (end_time - window_length, end_time]."""
        window = deque()
        for stamp in sorted_times:
            if stamp > end_time:
                break
            window.append(stamp)
            while window and window[0] <= stamp - window_length:
                window.popleft()
        while window and window[0] <= end_time - window_length:
            window.popleft()
        return len(window)

    def get_activity_ranking(self, days, now=None):
        """Battle frequency ranking over the last `days` days using a sliding window.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        end_time = time.time() if now is None else float(now)
        window_length = days * SECONDS_PER_DAY
        timestamps = {}
        games = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time <= ? ORDER BY start_time",
            (int(end_time),),
        )
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps.setdefault(pid, []).append(game["start_time"])
        names = {row["player_id"]: row["name"] for row in self.db.list_players()}
        ranking = []
        for pid, stamps in timestamps.items():
            count = self._sliding_window_count(stamps, window_length, end_time)
            if count > 0:
                ranking.append((names.get(pid, f"Player{pid}"), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _finished_games(self, player_id, game_type=None):
        sql = (
            "SELECT game_id, game_type, player1_id, player2_id, winner_id, start_time "
            "FROM games WHERE status = 'finished' AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.fetch_all(sql, tuple(params))

    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Win rate per week ('weekly') or month ('monthly'), keyed by period label."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pattern = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = {}
        for game in self._finished_games(player_id, game_type):
            label = time.strftime(pattern, time.localtime(game["start_time"]))
            total, wins = buckets.get(label, (0, 0))
            won = 1 if game["winner_id"] == player_id else 0
            buckets[label] = (total + 1, wins + won)
        return {label: wins / total for label, (total, wins) in sorted(buckets.items())}

    def get_opponent_level(self, opponent_id):
        row = self.db.fetch_one(
            "SELECT COUNT(*) AS total FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)",
            (opponent_id, opponent_id),
        )
        return opponent_level_from_games(row["total"] if row else 0)

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent level (novice / intermediate / expert)."""
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        level_cache = {}
        for game in self._finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            if opponent not in level_cache:
                level_cache[opponent] = self.get_opponent_level(opponent)
            entry = stats[level_cache[opponent]]
            entry[0] += 1
            if game["winner_id"] == player_id:
                entry[1] += 1
        return {
            level: (wins / total if total else 0.0)
            for level, (total, wins) in stats.items()
        }

    # ----- behaviour analysis -----
    def get_opening_sequences(self, game_type="gomoku"):
        rows = self.db.fetch_all("SELECT game_id FROM games WHERE game_type = ?", (game_type,))
        sequences = []
        for row in rows:
            moves = self.db.fetch_all(
                "SELECT move_text FROM game_moves WHERE game_id = ? ORDER BY move_no LIMIT ?",
                (row["game_id"], OPENING_LENGTH),
            )
            if moves:
                sequences.append([move["move_text"] for move in moves])
        return sequences

    def mine_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=3, top_k=10):
        """Frequent opening move patterns. Returns list of (pattern tuple, support)."""
        sequences = self.get_opening_sequences(game_type)
        patterns = prefixspan(sequences, min_support=min_support, max_length=max_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_k]

    def get_move_heatmap(self, game_type="gomoku"):
        """Count every move played across all games on a 15x15 grid."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        rows = self.db.fetch_all(
            "SELECT m.move_text FROM game_moves AS m JOIN games AS g ON g.game_id = m.game_id "
            "WHERE g.game_type = ?",
            (game_type,),
        )
        for row in rows:
            position = parse_position(row["move_text"])
            if position is not None:
                r, c = position
                counts[r][c] += 1
        return counts

    def render_opening_heatmap(self, game_type="gomoku"):
        return render_heatmap(self.get_move_heatmap(game_type))

    # ----- export -----
    def export_csv(self, file_path, days=7, game_type="gomoku", min_support=2):
        """Export analysis results to CSV with a field description header."""
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write(
                "# Field description: category = analysis section; item = entry key "
                "(player / pattern / board position); value = metric value; "
                "description = meaning of the metric\n"
            )
            writer = csv.writer(handle)
            writer.writerow(["category", "item", "value", "description"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), start=1):
                writer.writerow([
                    "activity_ranking", f"{rank}. {name}", count,
                    f"Battles in the last {days} days (sliding window frequency)",
                ])
            for player in self.db.list_players():
                rate = self.get_win_rate(player["player_id"])
                writer.writerow([
                    "win_rate", player["name"], f"{rate:.4f}",
                    "Wins divided by finished battles (all game types)",
                ])
            for pattern, support in self.mine_frequent_sequences(game_type, min_support=min_support):
                writer.writerow([
                    "frequent_sequence", " -> ".join(pattern), support,
                    "Number of games containing this opening move sequence",
                ])
            counts = self.get_move_heatmap(game_type)
            for r, row in enumerate(counts):
                for c, value in enumerate(row):
                    if value > 0:
                        writer.writerow([
                            "opening_heatmap", f"{COLUMN_LETTERS[c]}{r + 1}", value,
                            "Number of times this board position was played",
                        ])
        return file_path
