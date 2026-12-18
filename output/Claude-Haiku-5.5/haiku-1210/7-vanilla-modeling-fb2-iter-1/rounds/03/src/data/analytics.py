"""Data analysis center: activity ranking, win rates, opening mining and CSV export."""

import csv
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
HEAT_SCALE = ".:-=*#%@"
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "abcdefghi"
GAME_DIMENSIONS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
_GOMOKU_TOKEN_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_TOKEN_RE = re.compile(r"^([a-iA-I])(\d)")


def sliding_window_counts(events, window_length, reference_time):
    """Count player appearances in the sliding window (reference_time - window_length, reference_time].

    events: iterable of (timestamp, player1_id, player2_id) sorted by timestamp.
    """
    window = deque()
    counts = Counter()

    def _evict_before(limit):
        while window and window[0][0] < limit:
            _, first, second = window.popleft()
            counts[first] -= 1
            counts[second] -= 1

    for timestamp, player1, player2 in events:
        if timestamp > reference_time:
            break
        window.append((timestamp, player1, player2))
        counts[player1] += 1
        counts[player2] += 1
        _evict_before(timestamp - window_length)

    _evict_before(reference_time - window_length)
    return counts


def mine_frequent_sequences(sequences, min_support=2, max_length=3):
    """Contiguous frequent subsequence mining (SPMF-style support counting).

    Each sequence contributes at most once to the support of a pattern.
    Returns a list of (pattern_text, support) sorted by support descending.
    """
    counts = Counter()
    for sequence in sequences:
        seen = set()
        for length in range(2, max_length + 1):
            for start in range(len(sequence) - length + 1):
                seen.add(tuple(sequence[start:start + length]))
        counts.update(seen)
    patterns = [
        (" -> ".join(pattern), support)
        for pattern, support in counts.items()
        if support >= min_support
    ]
    patterns.sort(key=lambda item: (-item[1], item[0]))
    return patterns


def token_to_cell(game_type, token):
    """Map a move token to a (row, col) board cell, or None when it cannot be parsed."""
    if game_type == "gomoku":
        match = _GOMOKU_TOKEN_RE.match(token.strip())
        if not match:
            return None
        col = GOMOKU_COLUMNS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
    else:
        match = _XIANGQI_TOKEN_RE.match(token.strip())
        if not match:
            return None
        col = XIANGQI_COLUMNS.index(match.group(1).lower())
        row = int(match.group(2))
    rows, cols = GAME_DIMENSIONS[game_type]
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def render_heatmap(game_type, counts, sample_size=0):
    """Render a count matrix as an ASCII heatmap."""
    rows = len(counts)
    cols = len(counts[0]) if rows else 0
    letters = GOMOKU_COLUMNS if game_type == "gomoku" else XIANGQI_COLUMNS
    peak = max((value for row in counts for value in row), default=0)
    lines = [
        f"Opening heatmap ({game_type}) | samples: {sample_size} | peak: {peak}",
        "Legend: + empty, '.' lowest ... '@' highest frequency",
        "   " + " ".join(letters[:cols]),
    ]
    levels = len(HEAT_SCALE)
    for row_index in range(rows):
        label = row_index + 1 if game_type == "gomoku" else row_index
        cells = []
        for value in counts[row_index]:
            if value <= 0 or peak <= 0:
                cells.append("+")
            else:
                cells.append(HEAT_SCALE[(value * levels - 1) // peak])
        lines.append(f"{label:>2} " + " ".join(cells))
    return "\n".join(lines)


def opponent_level(win_rate):
    if win_rate >= 0.6:
        return "strong"
    if win_rate >= 0.4:
        return "medium"
    return "weak"


def _write_csv(file_path, descriptions, header, rows):
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
        for line in descriptions:
            handle.write(f"# {line}\n")
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return file_path


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _finished_battles_of(self, player_id, game_type=None):
        """Finished battles in which the player took part, optionally filtered by game type."""
        return [
            battle
            for battle in self.db.get_finished_battles(game_type)
            if player_id in (battle["player1_id"], battle["player2_id"])
        ]

    def _decided_battles_of(self, player_id, game_type=None):
        """Finished battles with a winner (draws excluded)."""
        return [
            battle
            for battle in self._finished_battles_of(player_id, game_type)
            if battle["winner_id"] is not None
        ]

    # ------------------------------------------------------------------
    # activity ranking (sliding window, RFM frequency dimension)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for finished battles started in the last `days` days.

        Only players with at least one battle inside the window are listed,
        ordered by battle count descending (ties broken by name).
        """
        reference = time.time() if now is None else now
        window_length = days * SECONDS_PER_DAY
        events = [
            (start_time, player1, player2)
            for start_time, player1, player2 in self._finished_participants()
        ]
        counts = sliding_window_counts(events, window_length, reference)
        names = self.db.player_name_map()
        ranking = []
        for player_id, count in counts.items():
            if count <= 0:
                continue
            name = names.get(player_id, player_id)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    def _finished_participants(self):
        rows = sorted(
            (
                (battle["start_time"], battle["player1_id"], battle["player2_id"])
                for battle in self.db.get_finished_battles()
            ),
            key=lambda item: item[0],
        )
        return rows

    # ------------------------------------------------------------------
    # win rate statistics
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        battles = self._decided_battles_of(player_id, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for battle in battles if battle["winner_id"] == player_id)
        return wins / len(battles)

    def get_games_and_wins(self, player_id, game_type=None):
        battles = self._decided_battles_of(player_id, game_type)
        wins = sum(1 for battle in battles if battle["winner_id"] == player_id)
        return len(battles), wins

    def get_win_rate_by_period(self, player_id, period_type="weekly", game_type=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        pattern = "%G-W%V" if period_type == "weekly" else "%Y-%m"
        totals = Counter()
        wins = Counter()
        for battle in self._decided_battles_of(player_id, game_type):
            timestamp = battle["end_time"] or battle["start_time"]
            key = time.strftime(pattern, time.localtime(timestamp))
            totals[key] += 1
            if battle["winner_id"] == player_id:
                wins[key] += 1
        return {key: wins[key] / totals[key] for key in sorted(totals)}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent strength (strong / medium / weak)."""
        totals = Counter()
        wins = Counter()
        level_cache = {}
        for battle in self._decided_battles_of(player_id, game_type):
            opponent = (
                battle["player2_id"]
                if battle["player1_id"] == player_id
                else battle["player1_id"]
            )
            if opponent not in level_cache:
                level_cache[opponent] = opponent_level(self.get_win_rate(opponent))
            level = level_cache[opponent]
            totals[level] += 1
            if battle["winner_id"] == player_id:
                wins[level] += 1
        return {
            level: wins[level] / totals[level]
            for level in ("strong", "medium", "weak")
            if totals[level]
        }

    # ------------------------------------------------------------------
    # opening mining and heatmap
    # ------------------------------------------------------------------
    def get_opening_heatmap(self, game_type="gomoku", opening_moves=6, min_support=2):
        if game_type not in GAME_DIMENSIONS:
            raise ValueError(f"unsupported game type: {game_type}")
        rows, cols = GAME_DIMENSIONS[game_type]
        openings = []
        for battle in self.db.get_finished_battles(game_type):
            tokens = [
                token
                for token in (battle.get("key_move_sequence") or "").split(";")
                if token
            ][:opening_moves]
            if tokens:
                openings.append(tokens)

        counts = [[0] * cols for _ in range(rows)]
        for tokens in openings:
            for token in tokens:
                cell = token_to_cell(game_type, token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1

        patterns = mine_frequent_sequences(openings, min_support=min_support)
        return {
            "game_type": game_type,
            "sample_size": len(openings),
            "patterns": patterns,
            "counts": counts,
            "ascii": render_heatmap(game_type, counts, len(openings)),
        }

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_activity_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = []
        for name, count in ranking:
            rank = 1 + sum(1 for _, other in ranking if other > count)
            rows.append((name, count, rank))
        descriptions = [
            f"window_days: length of the sliding window in days ({days})",
            "player_name: registered player name",
            "battle_count: number of finished battles the player took part in within the window",
            "rank: competition rank by battle_count, descending (1 = most active)",
            f"generated_at: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        return _write_csv(
            file_path, descriptions, ["player_name", "battle_count", "rank"], rows
        )

    def export_win_rate_csv(self, file_path):
        descriptions = [
            "player_name: registered player name",
            "game_type: gomoku, xiangqi, or all",
            "games_played: number of decided battles (with a winner) of the player",
            "wins: number of battles won by the player",
            "win_rate: wins divided by games_played (0 when no games)",
            f"generated_at: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        rows = []
        for player_id, name in self.db.player_name_map().items():
            for game_type in (None, "gomoku", "xiangqi"):
                games, wins = self.get_games_and_wins(player_id, game_type)
                rate = wins / games if games else 0.0
                rows.append((name, game_type or "all", games, wins, f"{rate:.4f}"))
        return _write_csv(
            file_path,
            descriptions,
            ["player_name", "game_type", "games_played", "wins", "win_rate"],
            rows,
        )
