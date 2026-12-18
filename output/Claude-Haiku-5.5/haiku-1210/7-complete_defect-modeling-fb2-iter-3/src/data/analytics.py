"""Analytics center: activity ranking, win rates, sequence mining, heatmap, CSV export."""

import csv
import datetime
import os
import re
import time
from collections import Counter, deque

SECONDS_PER_DAY = 86400
HEAT_RAMP = " .:-=+*#%@"
HEAT_BOARD = {"gomoku": (15, 15), "xiangqi": (10, 9)}
DESTINATION_PATTERN = re.compile(r"([A-Za-z])(\d+)")
OPPONENT_LEVELS = ("beginner", "intermediate", "advanced")
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}


def _sid(value):
    """Normalise an identifier to text, matching how SQLite TEXT columns store it."""
    if value is None:
        return None
    return str(value)


def _tokens(sequence):
    return [token for token in (sequence or "").split(",") if token]


def _destination(game_type, token):
    """Return (row, col) of the destination square encoded in a move token."""
    matches = DESTINATION_PATTERN.findall(token)
    if not matches:
        return None
    letter, digits = matches[-1]
    if game_type == "gomoku":
        return int(digits) - 1, ord(letter.upper()) - ord("A")
    return int(digits), ord(letter.lower()) - ord("a")


def _opponent_level(game_count):
    if game_count < 5:
        return "beginner"
    if game_count < 20:
        return "intermediate"
    return "advanced"


def _evict_expired(window_queue, counts, cutoff):
    """Sliding-window eviction: drop events that fell before the window start."""
    while window_queue and float(window_queue[0]["start_time"]) < cutoff:
        old = window_queue.popleft()
        counts[_sid(old["player1_id"])] -= 1
        counts[_sid(old["player2_id"])] -= 1


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- normalisation helpers -----------------------------------------
    @staticmethod
    def _normalize_game_type(game_type):
        if game_type is None:
            return None
        text = str(game_type).strip()
        if not text:
            return None
        return GAME_TYPE_ALIASES.get(text, GAME_TYPE_ALIASES.get(text.lower(), text.lower()))

    def _resolve_player_id(self, player):
        """Accept a player id, a Player-like object, or a player name; return text id."""
        if hasattr(player, "player_id"):
            return _sid(player.player_id)
        if player is None:
            return None
        text = _sid(player)
        players = self.db.list_players()
        for row in players:
            if _sid(row["player_id"]) == text:
                return text
        for row in players:
            if row["name"] == text:
                return _sid(row["player_id"])
        return text

    def _name_map(self):
        return {_sid(pid): name for pid, name in self.db.get_player_name_map().items()}

    # ----- activity ------------------------------------------------------
    def _activity_counts(self, days, now=None):
        """Sliding window over battle start times; returns [(player_id, count)]."""
        events = sorted(self.db.list_battles(), key=lambda b: float(b["start_time"]))
        if now is None:
            now = time.time()
        now = float(now)
        window = days * SECONDS_PER_DAY
        counts = Counter()
        window_queue = deque()
        for event in events:
            if float(event["start_time"]) > now:
                break
            window_queue.append(event)
            counts[_sid(event["player1_id"])] += 1
            counts[_sid(event["player2_id"])] += 1
            _evict_expired(window_queue, counts, now - window)
        _evict_expired(window_queue, counts, now - window)
        return [(pid, count) for pid, count in counts.items() if count > 0]

    def get_activity_ranking(self, days=7):
        """Return [(player name, battle count)] for the last `days` days, most active first."""
        names = self._name_map()
        pairs = self._activity_counts(days)
        pairs.sort(key=lambda item: (-item[1], names.get(item[0], item[0])))
        return [(names.get(pid, pid), count) for pid, count in pairs]

    # ----- win rates -----------------------------------------------------
    def _player_battles(self, player_id, game_type=None):
        """All battles the player took part in (finished or still ongoing)."""
        return [
            b for b in self.db.list_battles(game_type)
            if player_id in (_sid(b["player1_id"]), _sid(b["player2_id"]))
        ]

    def get_win_rate(self, player_id, game_type=None):
        player_id = self._resolve_player_id(player_id)
        game_type = self._normalize_game_type(game_type)
        battles = self._player_battles(player_id, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for b in battles if _sid(b["winner_id"]) == player_id)
        return wins / len(battles)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Return {period label: win rate}; period is 'weekly' or 'monthly'."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        player_id = self._resolve_player_id(player_id)
        game_type = self._normalize_game_type(game_type)
        stats = {}
        for b in self._player_battles(player_id, game_type):
            dt = datetime.datetime.fromtimestamp(float(b["start_time"]))
            if period == "weekly":
                iso = dt.isocalendar()
                label = f"{iso[0]}-W{iso[1]:02d}"
            else:
                label = f"{dt.year}-{dt.month:02d}"
            wins, total = stats.get(label, (0, 0))
            stats[label] = (wins + (1 if _sid(b["winner_id"]) == player_id else 0), total + 1)
        return {label: wins / total for label, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: win rate}; opponent level is based on opponent's game count."""
        player_id = self._resolve_player_id(player_id)
        game_type = self._normalize_game_type(game_type)
        all_battles = self.db.list_battles(game_type)
        games = Counter()
        for b in all_battles:
            games[_sid(b["player1_id"])] += 1
            games[_sid(b["player2_id"])] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}
        for b in all_battles:
            p1, p2 = _sid(b["player1_id"]), _sid(b["player2_id"])
            if player_id not in (p1, p2):
                continue
            opponent = p2 if p1 == player_id else p1
            level = _opponent_level(games[opponent])
            stats[level][1] += 1
            if _sid(b["winner_id"]) == player_id:
                stats[level][0] += 1
        return {
            level: (wins / total if total else 0.0) for level, (wins, total) in stats.items()
        }

    # ----- sequence mining -----------------------------------------------
    def mine_sequence_patterns(self, game_type=None, min_support=2, pattern_length=3,
                               opening_moves=10):
        """Frequent contiguous move sequences in openings.

        Returns [(sequence text, support)] sorted by support descending.
        Support counts the number of battles containing the sequence.
        """
        game_type = self._normalize_game_type(game_type)
        support = Counter()
        for battle in self.db.list_battles(game_type):
            tokens = _tokens(battle["key_move_sequence"])[:opening_moves]
            seen = set()
            for length in range(2, pattern_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            support.update(seen)
        result = [
            (" -> ".join(seq), count)
            for seq, count in support.items() if count >= min_support
        ]
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    def opening_heatmap(self, game_type="gomoku", opening_moves=10):
        """Build an ASCII heatmap of destination squares used in opening moves."""
        game_type = self._normalize_game_type(game_type) or "gomoku"
        if game_type not in HEAT_BOARD:
            raise ValueError("game_type must be 'gomoku' or 'xiangqi'")
        rows, cols = HEAT_BOARD[game_type]
        heat = [[0] * cols for _ in range(rows)]
        for battle in self.db.list_battles(game_type):
            for token in _tokens(battle["key_move_sequence"])[:opening_moves]:
                pos = _destination(game_type, token)
                if pos and 0 <= pos[0] < rows and 0 <= pos[1] < cols:
                    heat[pos[0]][pos[1]] += 1
        peak = max(max(line) for line in heat) or 1
        title = "Opening Heatmap" if game_type == "gomoku" else "Opening Heatmap (xiangqi)"
        lines = [
            f"{title} - first {opening_moves} moves per battle",
            f"Legend: ' ' = unused, '@' = most frequent (peak {peak})",
        ]
        if game_type == "gomoku":
            letters = "".join(chr(ord("A") + c) + " " for c in range(cols))
            lines.append("    " + letters.rstrip())
            label_of = lambda r: f"{r + 1:>3} "
        else:
            letters = "".join(chr(ord("a") + c) + " " for c in range(cols))
            lines.append("    " + letters.rstrip())
            label_of = lambda r: f"{r:>3} "
        for r in range(rows):
            cells = []
            for value in heat[r]:
                if value == 0:
                    char = HEAT_RAMP[0]
                else:
                    char = HEAT_RAMP[1 + int(value / peak * (len(HEAT_RAMP) - 2))]
                cells.append(char * 2)
            lines.append(label_of(r) + "".join(cells).rstrip())
        return "\n".join(lines)

    # ----- export --------------------------------------------------------
    def export_csv(self, file_path, days=7):
        """Export per-player statistics to CSV with a field-description header."""
        counts = dict(self._activity_counts(days))
        players = self.db.list_players()
        rows = []
        for player in players:
            pid = _sid(player["player_id"])
            rows.append((
                counts.get(pid, 0),
                player["name"],
                self.get_win_rate(pid),
            ))
        rows.sort(key=lambda item: (-item[0], item[1]))

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            handle.write("# Board game battle statistics export\n")
            handle.write(f"# Generated at: {generated}\n")
            handle.write("# Field descriptions:\n")
            handle.write("#   rank: position in the activity ranking (1 = most active)\n")
            handle.write("#   player_name: name of the player\n")
            handle.write(
                f"#   battles_last_{days}_days: battles started in the last {days} days "
                "(sliding window count)\n"
            )
            handle.write("#   overall_win_rate: wins / total battles, range 0.0 - 1.0\n")
            writer = csv.writer(handle)
            writer.writerow(["rank", "player_name", f"battles_last_{days}_days", "overall_win_rate"])
            for index, (count, name, rate) in enumerate(rows, start=1):
                writer.writerow([index, name, count, f"{rate:.4f}"])
        return file_path
