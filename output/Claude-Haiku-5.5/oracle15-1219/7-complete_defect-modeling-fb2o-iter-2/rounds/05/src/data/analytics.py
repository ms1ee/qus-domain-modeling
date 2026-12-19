"""Analysis center: activity ranking, win rates, sequence mining and opening heatmaps."""
import collections
import datetime
import re
import time

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = ".:-=+*#%@"
OPENING_MOVE_LIMIT = 12
SEQUENCE_MAX_LENGTH = 4
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "abcdefghi"


def _opponent_level(finished_count):
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "expert"


def _period_label(timestamp, period):
    moment = datetime.datetime.fromtimestamp(timestamp)
    if period == "weekly":
        return moment.strftime("%G-W%V")
    return moment.strftime("%Y-%m")


def _square_from_coordinate(game_type, coordinate):
    """Returns (row, col) of the square a move points to, or None."""
    if game_type == "gomoku":
        match = re.fullmatch(r"([A-Oa-o])(\d{1,2})", coordinate)
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1).upper()) - ord("A")
    else:
        target = coordinate[-2:]
        match = re.fullmatch(r"([a-iA-I])(\d)", target)
        if not match:
            return None
        row = int(match.group(2))
        col = ord(match.group(1).lower()) - ord("a")
    rows, cols = BOARD_SHAPES[game_type]
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.generated_at = datetime.datetime.now()

    def _player_names(self):
        rows = self.db_manager.query("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking. Returns [(player name, battle count)]."""
        current = int(now if now is not None else time.time())
        cutoff = current - int(days) * SECONDS_PER_DAY
        rows = self.db_manager.query(
            "SELECT player1_id, player2_id FROM games WHERE start_time >= ?", (cutoff,)
        )
        counter = collections.Counter()
        for row in rows:
            counter[row["player1_id"]] += 1
            counter[row["player2_id"]] += 1
        names = self._player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counter.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self.generated_at = datetime.datetime.now()
        return ranking

    def get_win_rate(self, player_id, game_type=None):
        pid = str(player_id)
        sql = (
            "SELECT winner_id FROM games WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [pid, pid]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db_manager.query(sql, tuple(params))
        if not rows:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == pid)
        return wins / len(rows)

    def get_win_rate_statistics(self, game_type=None, period="monthly"):
        """Win rates grouped by game type, period (weekly/monthly) and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = self.db_manager.get_finished_games(game_type)
        finished_counts = collections.Counter()
        for game in self.db_manager.get_finished_games():
            finished_counts[game["player1_id"]] += 1
            finished_counts[game["player2_id"]] += 1

        groups = collections.defaultdict(lambda: [0, 0])  # [wins, appearances]
        for game in games:
            timestamp = game["end_time"] or game["start_time"]
            label = _period_label(timestamp, period)
            perspectives = (
                (game["player1_id"], game["player2_id"]),
                (game["player2_id"], game["player1_id"]),
            )
            for me, opponent in perspectives:
                key = (game["game_type"], label, _opponent_level(finished_counts[opponent]))
                groups[key][1] += 1
                if game["winner_id"] == me:
                    groups[key][0] += 1

        results = []
        for key in sorted(groups):
            wins, appearances = groups[key]
            results.append({
                "game_type": key[0],
                "period": key[1],
                "opponent_level": key[2],
                "win_rate": wins / appearances if appearances else 0.0,
                "appearances": appearances,
            })
        return results

    def get_frequent_sequences(self, game_type, min_support=2, max_length=SEQUENCE_MAX_LENGTH):
        """Contiguous opening move sequences shared by at least min_support finished games."""
        support = collections.Counter()
        for game in self.db_manager.get_finished_games(game_type):
            moves = self.db_manager.get_moves(game["game_id"])
            coordinates = [m["coordinate"] for m in moves[:OPENING_MOVE_LIMIT]]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(coordinates) - length + 1):
                    seen.add(tuple(coordinates[start:start + length]))
            support.update(seen)
        patterns = [
            {"sequence": " ".join(seq), "support": count}
            for seq, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda item: (-item["support"], -len(item["sequence"]), item["sequence"]))
        return patterns

    def get_opening_heatmap(self, game_type):
        """Returns dict with game_type, games_analyzed and an ASCII heatmap of opening moves."""
        if game_type not in BOARD_SHAPES:
            raise ValueError(f"Unsupported game type: {game_type}")
        rows, cols = BOARD_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        games = self.db_manager.get_finished_games(game_type) + [
            g for g in self.db_manager.get_unfinished_games() if g["game_type"] == game_type
        ]
        for game in games:
            moves = self.db_manager.get_moves(game["game_id"])
            for move in moves[:OPENING_MOVE_LIMIT]:
                square = _square_from_coordinate(game_type, move["coordinate"])
                if square is not None:
                    counts[square[0]][square[1]] += 1
        if game_type == "gomoku":
            grid = _render_heatmap(counts, rows, cols, GOMOKU_LETTERS, lambda r: str(r + 1))
        else:
            grid = _render_heatmap(counts, rows, cols, XIANGQI_LETTERS, lambda r: str(r))
        return {"game_type": game_type, "games_analyzed": len(games), "ascii_grid": grid}


def _render_heatmap(counts, rows, cols, letters, row_label):
    maximum = max(max(row) for row in counts) if counts else 0
    lines = ["    " + " ".join(letters[c] for c in range(cols))]
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = counts[r][c]
            if value == 0 or maximum == 0:
                cells.append(HEATMAP_SHADES[0])
            else:
                index = 1 + round((value / maximum) * (len(HEATMAP_SHADES) - 2))
                cells.append(HEATMAP_SHADES[min(index, len(HEATMAP_SHADES) - 1)])
        lines.append(f"{row_label(r):>3} " + " ".join(cells))
    lines.append(f"Legend: '{HEATMAP_SHADES[0]}' = 0, '{HEATMAP_SHADES[-1]}' = maximum frequency")
    return "\n".join(lines)
