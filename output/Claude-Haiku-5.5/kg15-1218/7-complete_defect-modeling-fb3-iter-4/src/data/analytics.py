"""Data analysis center: activity ranking, win rates, sequence mining and heatmaps."""
import csv
import re
import time
from collections import Counter, defaultdict, deque
from datetime import datetime

from data.database import STATUS_FINISHED

SECONDS_PER_DAY = 86400
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
HEAT_SHADES = "-:=+*#%@"
OPPONENT_LEVELS = ("novice", "intermediate", "expert")
_COORD_RE = re.compile(r"([A-Za-z])(\d+)")
_GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
_XIANGQI_COLUMNS = "ABCDEFGHI"


def _as_id(value):
    return getattr(value, "player_id", value)


def _normalize_game_type(game_type):
    if game_type is None:
        return None
    text = str(game_type).strip().lower()
    if text in ("", "all", "全部"):
        return None
    return text


def opponent_level(battle_count):
    """Classify an opponent by their total number of battles."""
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "expert"


def _prefixspan(sequences, min_support, max_length):
    """Frequent sequential pattern mining (PrefixSpan-style projection)."""
    results = {}

    def grow(prefix, projected):
        if len(prefix) >= max_length:
            return
        counts = Counter()
        for seq, start in projected:
            counts.update(set(seq[start:]))
        for item, support in counts.items():
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            results[new_prefix] = support
            new_projected = []
            for seq, start in projected:
                for idx in range(start, len(seq)):
                    if seq[idx] == item:
                        new_projected.append((seq, idx + 1))
                        break
            grow(new_prefix, new_projected)

    grow((), [(tuple(seq), 0) for seq in sequences if seq])
    return results


def _heatmap_point(game_type, token):
    """Return the (row, col) index a move token lands on, or None."""
    matches = _COORD_RE.findall(token)
    if not matches:
        return None
    letter, number = matches[-1]
    rows, cols = BOARD_SHAPES[game_type]
    col = ord(letter.upper()) - ord("A")
    if game_type == "gomoku":
        row = int(number) - 1
    else:
        row = int(number)
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


class AnalyticsCenter:
    """Computes statistics from the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    # ----- player activity ---------------------------------------------------
    def get_activity_ranking(self, days=7, now=None, *args, **kwargs):
        """Rank players by battles inside a sliding window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        days = kwargs.get("window_days", days)
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY
        names = self._player_names()
        stamps = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                stamps[pid].append(game["start_time"])

        ranking = []
        for pid, times in stamps.items():
            times.sort()
            window_queue = deque()
            for ts in times:
                if ts > now:
                    break
                window_queue.append(ts)
                while window_queue and window_queue[0] < now - window:
                    window_queue.popleft()
            count = len(window_queue)
            if count > 0:
                ranking.append((names.get(pid, str(pid)), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates ---------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None, *args, **kwargs):
        """Win rate of a player over finished battles (0.0 if none)."""
        pid = _as_id(player_id)
        game_type = _normalize_game_type(kwargs.get("gameType", game_type))
        games = [
            g for g in self.db.list_games(game_type, STATUS_FINISHED)
            if pid in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, game_type=None, period="monthly"):
        """Win rates per player per week or month (period: 'weekly' or 'monthly')."""
        game_type = _normalize_game_type(game_type)
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        names = self._player_names()
        stats = defaultdict(lambda: [0, 0])
        for game in self.db.list_games(game_type, STATUS_FINISHED):
            label = datetime.fromtimestamp(game["start_time"]).strftime(fmt)
            for pid in (game["player1_id"], game["player2_id"]):
                entry = stats[(pid, label)]
                entry[0] += 1
                if game["winner_id"] == pid:
                    entry[1] += 1
        rows = []
        for (pid, label), (battles, wins) in sorted(
                stats.items(), key=lambda kv: (kv[0][1], names.get(kv[0][0], ""))):
            rows.append({
                "player": names.get(pid, str(pid)),
                "period": label,
                "battles": battles,
                "wins": wins,
                "win_rate": round(wins / battles, 4),
            })
        return rows

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of a player grouped by opponent level."""
        pid = _as_id(player_id)
        game_type = _normalize_game_type(game_type)
        totals = Counter()
        for game in self.db.list_games():
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        for game in self.db.list_games(game_type, STATUS_FINISHED):
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = opponent_level(totals[opponent])
            stats[level][0] += 1
            if game["winner_id"] == pid:
                stats[level][1] += 1
        return {
            level: {
                "battles": battles,
                "win_rate": round(wins / battles, 4) if battles else 0.0,
            }
            for level, (battles, wins) in stats.items()
        }

    # ----- behaviour analysis ------------------------------------------------
    def _opening_sequences(self, game_type, prefix_len):
        sequences = []
        for game in self.db.list_games(_normalize_game_type(game_type)):
            tokens = (game["move_sequence"] or "").split()[:prefix_len]
            if tokens:
                sequences.append(tokens)
        return sequences

    def get_move_patterns(self, game_type, min_support=2, max_length=3,
                          prefix_len=10, top_n=20):
        """Mine high-frequency opening move sequences (length >= 2)."""
        sequences = self._opening_sequences(game_type, prefix_len)
        mined = _prefixspan(sequences, min_support, max_length)
        result = []
        for pattern, support in sorted(mined.items(),
                                       key=lambda kv: (-kv[1], -len(kv[0]), kv[0])):
            if len(pattern) >= 2:
                result.append((" -> ".join(pattern), support))
        return result[:top_n]

    def get_opening_heatmap(self, game_type, prefix_len=10):
        """Build an ASCII heatmap of where opening moves land on the board."""
        game_type = _normalize_game_type(game_type)
        rows_n, cols_n = BOARD_SHAPES[game_type]
        counts = [[0] * cols_n for _ in range(rows_n)]
        for tokens in self._opening_sequences(game_type, prefix_len):
            for token in tokens:
                point = _heatmap_point(game_type, token)
                if point is not None:
                    counts[point[0]][point[1]] += 1
        peak = max(max(line) for line in counts)
        letters = _GOMOKU_COLUMNS[:cols_n] if game_type == "gomoku" else _XIANGQI_COLUMNS
        if game_type == "gomoku":
            row_labels = [str(i + 1) for i in range(rows_n)]
        else:
            row_labels = [str(i) for i in range(rows_n)]

        lines = [f"Opening Heatmap ({game_type}, first {prefix_len} moves)"]
        lines.append("   " + " ".join(letters))
        for label, line in zip(row_labels, counts):
            cells = []
            for count in line:
                if count == 0:
                    cells.append(".")
                else:
                    idx = min(len(HEAT_SHADES) - 1, (count * len(HEAT_SHADES)) // (peak + 1))
                    cells.append(HEAT_SHADES[idx])
            lines.append(f"{label:>2} " + " ".join(cells))
        lines.append(f"Legend: '.' = unused point, '{HEAT_SHADES}' = increasing frequency "
                     f"(peak count {peak})")
        return "\n".join(lines)

    # ----- CSV export --------------------------------------------------------
    def export_csv(self, path, title, field_descriptions, headers, rows):
        """Write a CSV file preceded by a commented field description header."""
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            fh.write(f"# {title}\n")
            fh.write(f"# exported_at: {datetime.now().isoformat(timespec='seconds')}\n")
            for name, description in field_descriptions:
                fh.write(f"# {name}: {description}\n")
            writer = csv.writer(fh)
            writer.writerow(headers)
            for row in rows:
                writer.writerow(row)
        return path

    def export_activity_ranking(self, path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, start=1)]
        return self.export_csv(
            path,
            f"Player activity ranking for the last {days} days",
            [
                ("rank", "position of the player in the activity ranking (1 = most active)"),
                ("player_name", "name of the player"),
                ("battle_count", f"number of battles started within the last {days} days"),
            ],
            ["rank", "player_name", "battle_count"],
            rows,
        )

    def export_win_rates(self, path, game_type=None, period="monthly"):
        stats = self.get_win_rate_by_period(game_type, period)
        rows = [
            (s["player"], s["period"], s["battles"], s["wins"], s["win_rate"])
            for s in stats
        ]
        return self.export_csv(
            path,
            f"Win rate statistics ({period})",
            [
                ("player_name", "name of the player"),
                ("period", "time bucket (YYYY-Www for weekly, YYYY-MM for monthly)"),
                ("battles", "number of finished battles in the period"),
                ("wins", "number of battles won in the period"),
                ("win_rate", "wins divided by battles, between 0 and 1"),
            ],
            ["player_name", "period", "battles", "wins", "win_rate"],
            rows,
        )
