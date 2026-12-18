"""Analysis center: activity ranking, win rates, sequence mining, heatmaps, CSV export."""
import csv
import re
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
XIANGQI_ROWS = 10
XIANGQI_COLS = 9
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
XIANGQI_COLUMNS = "ABCDEFGHI"
SHADES = " .:-=+*#%@"

FIELD_DESCRIPTION = (
    "Field descriptions - section: analysis category "
    "(activity_ranking, win_rate, sequence_pattern, opening_heatmap); "
    "key: player name, move pattern, or board coordinate; "
    "value: battle count, win rate in [0,1], pattern support (games), or move count; "
    "description: meaning of the value."
)

_GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
_XIANGQI_TOKEN = re.compile(r"^([A-I])(\d)-([A-I])(\d)$")


def parse_move_cell(game_type, token):
    """Return the (row, col) board cell a move token affects, or None if invalid.

    Gomoku tokens such as "H8" place a piece on that cell. Xiangqi tokens such as
    "B2-E2" affect their destination cell E2.
    """
    token = (token or "").strip().upper()
    if game_type == "gomoku":
        m = _GOMOKU_TOKEN.match(token)
        if not m:
            return None
        row = int(m.group(2)) - 1
        col = ord(m.group(1)) - ord("A")
        if 0 <= row < GOMOKU_SIZE and 0 <= col < GOMOKU_SIZE:
            return row, col
        return None
    if game_type == "xiangqi":
        m = _XIANGQI_TOKEN.match(token)
        if not m:
            return None
        row = int(m.group(4))
        col = ord(m.group(3)) - ord("A")
        if 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS:
            return row, col
        return None
    return None


class AnalyticsCenter:
    """Computes statistics over the battle records stored in the database."""

    def __init__(self, db_manager, window_days=7):
        self.db = db_manager
        self.window_days = window_days

    def _player_map(self):
        return {p["id"]: p for p in self.db.list_players()}

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=None):
        """Battle count per player in a sliding window ending now (Frequency metric)."""
        days = self.window_days if days is None else days
        cutoff = time.time() - days * SECONDS_PER_DAY
        games = self.db.fetch_games(since=cutoff)
        players = self._player_map()
        counter = Counter()
        for g in games:
            counter[g["player1_id"]] += 1
            counter[g["player2_id"]] += 1
        ranking = []
        for pid, count in counter.items():
            name = players[pid]["name"] if pid in players else str(pid)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self.db.fetch_games(
            game_type=game_type, player_id=player_id, finished_only=True
        )
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period_key: win_rate}; period is 'weekly' or 'monthly'."""
        fmt = {"weekly": "%G-W%V", "monthly": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = self.db.fetch_games(
            game_type=game_type, player_id=player_id, finished_only=True
        )
        buckets = defaultdict(lambda: [0, 0])
        for g in games:
            key = time.strftime(fmt, time.localtime(g["start_time"]))
            buckets[key][1] += 1
            if g["winner_id"] == player_id:
                buckets[key][0] += 1
        return {k: wins / total for k, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent_level: win_rate}."""
        games = self.db.fetch_games(
            game_type=game_type, player_id=player_id, finished_only=True
        )
        players = self._player_map()
        buckets = defaultdict(lambda: [0, 0])
        for g in games:
            opp_id = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = players[opp_id]["level"] if opp_id in players else 1
            buckets[level][1] += 1
            if g["winner_id"] == player_id:
                buckets[level][0] += 1
        return {lvl: wins / total for lvl, (wins, total) in sorted(buckets.items())}

    # ----- sequence mining ----------------------------------------------
    def get_sequence_patterns(self, game_type=None, min_support=2, max_length=3, top_n=20):
        """SPMF-style frequent contiguous move patterns (length 2..max_length).

        Support is the number of games in which the pattern occurs at least once.
        Returns a list of (pattern_text, support) sorted by support.
        """
        games = self.db.fetch_games(game_type=game_type)
        support = Counter()
        for g in games:
            tokens = g["move_sequence"].split()
            seen = set()
            for n in range(2, max_length + 1):
                for i in range(len(tokens) - n + 1):
                    seen.add((g["game_type"], tuple(tokens[i:i + n])))
            for key in seen:
                support[key] += 1
        results = []
        for (gt, seq), count in support.items():
            if count >= min_support:
                results.append((f"[{gt}] " + " -> ".join(seq), count))
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return results[:top_n]

    # ----- opening heatmap ----------------------------------------------
    def _dimensions(self, game_type):
        if game_type == "gomoku":
            return GOMOKU_SIZE, GOMOKU_SIZE
        if game_type == "xiangqi":
            return XIANGQI_ROWS, XIANGQI_COLS
        raise ValueError("game_type must be 'gomoku' or 'xiangqi'")

    def get_opening_heatmap(self, game_type):
        """Count every move played across all games of the given type."""
        rows, cols = self._dimensions(game_type)
        counts = [[0] * cols for _ in range(rows)]
        for g in self.db.fetch_games(game_type=game_type):
            for token in g["move_sequence"].split():
                cell = parse_move_cell(game_type, token)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        return {
            "gameType": game_type,
            "counts": counts,
            "asciiRender": self.render_heatmap(game_type, counts),
        }

    @staticmethod
    def render_heatmap(game_type, counts):
        rows = len(counts)
        cols = len(counts[0]) if rows else 0
        max_count = max((max(r) for r in counts), default=0)
        labels = GOMOKU_COLUMNS[:cols] if game_type == "gomoku" else XIANGQI_COLUMNS
        lines = [f"Opening Heatmap ({game_type}) - max count: {max_count}"]
        lines.append("    " + "".join(f"{lbl:<3}" for lbl in labels))
        for r, row in enumerate(counts):
            label = r + 1 if game_type == "gomoku" else r
            cells = []
            for v in row:
                if max_count == 0 or v == 0:
                    shade = SHADES[0]
                else:
                    shade = SHADES[1 + int((v - 1) * (len(SHADES) - 2) / max_count)]
                cells.append(f"{shade * 2:<3}")
            lines.append(f"{label:>3} " + "".join(cells))
        lines.append(f"Legend: ' ' = 0, '@' = {max_count} (darker = more moves)")
        return "\n".join(lines)

    # ----- export --------------------------------------------------------
    def export_report_csv(self, file_path, game_type=None):
        rows = []
        players = self._player_map()
        for name, count in self.get_activity_ranking():
            rows.append(("activity_ranking", name, count, "battles in the last 7 days"))
        for pid, player in sorted(players.items()):
            rate = self.get_win_rate(pid, game_type)
            scope = game_type or "all"
            rows.append(("win_rate", player["name"], f"{rate:.4f}",
                         f"overall win rate ({scope})"))
        for name, count in self.get_sequence_patterns(game_type=game_type):
            rows.append(("sequence_pattern", name, count,
                         "number of games containing the contiguous move pattern"))
        for gt in ("gomoku", "xiangqi"):
            if game_type and gt != game_type:
                continue
            heat = self.get_opening_heatmap(gt)
            labels = GOMOKU_COLUMNS if gt == "gomoku" else XIANGQI_COLUMNS
            for r, row in enumerate(heat["counts"]):
                for c, v in enumerate(row):
                    if v:
                        coord = f"{labels[c]}{r + 1 if gt == 'gomoku' else r}"
                        rows.append(("opening_heatmap", f"{gt}:{coord}", v,
                                     "number of times this cell was played"))
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write("# " + FIELD_DESCRIPTION + "\n")
            writer = csv.writer(fh)
            writer.writerow(["section", "key", "value", "description"])
            writer.writerows(rows)
        return {"filePath": file_path, "format": "CSV", "headerDescription": FIELD_DESCRIPTION}
