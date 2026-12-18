"""Analytics center: activity ranking, win rates, opening mining, heatmap and CSV export."""
import csv
import os
import re
import time
from collections import Counter

SECONDS_PER_DAY = 86400
OPENING_LENGTH = 10
MAX_PATTERN_LENGTH = 4
TOP_PATTERN_LIMIT = 20
GOMOKU_BOARD_SIZE = 15
GOMOKU_COLUMNS = "ABCDEFGHIJKLMNO"
GOMOKU_MOVE_RE = re.compile(r"^([A-O])(\d{1,2})$")
HEAT_CHARS = ":-=+*#%@"
OPPONENT_LEVELS = ("novice", "intermediate", "expert")


def _pid(value):
    """Normalize a Player object or an id into an integer player id."""
    return int(getattr(value, "player_id", value))


def _opponent_level(finished_games):
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "expert"


def _is_finished(game):
    return game.get("status") == "finished" or game.get("winner_id") is not None


def prefixspan(sequences, min_support, max_length=MAX_PATTERN_LENGTH):
    """Mine frequent sequential patterns with the PrefixSpan projection method.

    Returns a list of (pattern_tuple, support).
    """
    patterns = []

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        counts = Counter()
        next_positions = {}
        for seq_index, start in projected:
            seq = sequences[seq_index]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                counts[item] += 1
                next_positions.setdefault(item, []).append((seq_index, pos + 1))
        for item, support in counts.items():
            if support >= min_support:
                new_prefix = prefix + (item,)
                patterns.append((new_prefix, support))
                mine(new_prefix, next_positions[item])

    mine((), [(i, 0) for i in range(len(sequences))])
    return patterns


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle count per player within the last `days` days (sliding window).

        Returns list of (player name, battle count). Sorted by count descending;
        ties keep player registration order (ascending player ID).
        Players with no battles in the window are omitted.
        """
        games = self.db.list_games()
        if now is None:
            latest = max((float(g["start_time"]) for g in games), default=0.0)
            now = max(time.time(), latest)
        now = float(now)
        window_start = now - days * SECONDS_PER_DAY
        counts = Counter()
        for game in games:
            start = float(game["start_time"])
            if window_start <= start <= now:
                counts[game["player1_id"]] += 1
                counts[game["player2_id"]] += 1
        names = self.db.get_player_names()
        entries = []
        for pid, cnt in counts.items():
            if cnt > 0:
                entries.append((pid, names.get(pid, f"玩家{pid}"), cnt))
        entries.sort(key=lambda item: (-item[2], item[0]))
        return [(name, cnt) for _pid_value, name, cnt in entries]

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        pid = _pid(player_id)
        games = [g for g in self.db.list_games(game_type=game_type) if _is_finished(g)]
        total = 0
        wins = 0
        for game in games:
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            total += 1
            if game["winner_id"] == pid:
                wins += 1
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Returns list of (period label, games, wins, win rate)."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        pid = _pid(player_id)
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        stats = {}
        for game in self.db.list_games(game_type=game_type, status="finished"):
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            total, wins = stats.get(key, (0, 0))
            won = 1 if game["winner_id"] == pid else 0
            stats[key] = (total + 1, wins + won)
        return [(label, total, wins, wins / total)
                for label, (total, wins) in sorted(stats.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict level -> win rate. Opponent level is based on finished battle count."""
        pid = _pid(player_id)
        finished = [g for g in self.db.list_games(game_type=game_type) if _is_finished(g)]
        totals = Counter()
        for game in finished:
            totals[game["player1_id"]] += 1
            totals[game["player2_id"]] += 1
        stats = {level: [0, 0] for level in OPPONENT_LEVELS}  # [total, wins]
        for game in finished:
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = _opponent_level(totals[opponent])
            stats[level][0] += 1
            if game["winner_id"] == pid:
                stats[level][1] += 1
        return {level: (wins / total if total else 0.0)
                for level, (total, wins) in stats.items()}

    # ----- behaviour mining ---------------------------------------------
    def _opening_sequences(self, game_type):
        sequences = []
        for game in self.db.list_games(game_type=game_type, status="finished"):
            moves = game["move_sequence"].split()[:OPENING_LENGTH]
            if moves:
                sequences.append(moves)
        return sequences

    def get_opening_patterns(self, game_type="gomoku", min_support=2):
        """Frequent opening move sequences. Returns list of (tuple of moves, support)."""
        sequences = self._opening_sequences(game_type)
        if not sequences:
            return []
        patterns = prefixspan(sequences, min_support)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:TOP_PATTERN_LIMIT]

    def get_opening_heatmap(self, game_type="gomoku"):
        """ASCII heatmap of the first moves across battles (gomoku only)."""
        if game_type != "gomoku":
            return "开局热力图仅支持五子棋"
        size = GOMOKU_BOARD_SIZE
        counts = [[0] * size for _ in range(size)]
        for moves in self._opening_sequences(game_type):
            for token in moves:
                match = GOMOKU_MOVE_RE.match(token)
                if not match:
                    continue
                row = int(match.group(2)) - 1
                col = GOMOKU_COLUMNS.index(match.group(1))
                if 0 <= row < size:
                    counts[row][col] += 1
        peak = max(max(row) for row in counts)
        lines = [
            "开局热力图（前10手）",
            f"图例: . 从未出现；{HEAT_CHARS} 随出现频率递增",
            "    " + " ".join(GOMOKU_COLUMNS),
        ]
        for r in range(size):
            cells = []
            for c in range(size):
                cnt = counts[r][c]
                if cnt == 0 or peak == 0:
                    cells.append(".")
                else:
                    idx = (cnt * (len(HEAT_CHARS) - 1)) // peak
                    cells.append(HEAT_CHARS[idx])
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        return "\n".join(lines)

    # ----- export --------------------------------------------------------
    @staticmethod
    def _write_section(writer, title, description, fields, header, rows):
        writer.writerow([f"# SECTION: {title}"])
        writer.writerow([f"# DESCRIPTION: {description}"])
        for name, text in fields:
            writer.writerow([f"# FIELD {name}: {text}"])
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
        writer.writerow([])

    def export_csv(self, file_path):
        """Export analysis results to CSV with field description headers. Returns path."""
        folder = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(folder, exist_ok=True)
        names = self.db.get_player_names()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            ranking = self.get_activity_ranking(7)
            self._write_section(
                writer, "activity_ranking",
                "7-day battle frequency ranking (sliding window, RFM Frequency metric)",
                [("player_name", "player display name"),
                 ("battle_count", "number of battles in the last 7 days")],
                ["player_name", "battle_count"],
                [(name, cnt) for name, cnt in ranking])

            win_rows = []
            for pid, name in sorted(names.items()):
                for game_type in ("", "gomoku", "xiangqi"):
                    gt = game_type or None
                    rate = self.get_win_rate(pid, gt)
                    wins, total = self.db.get_win_stats(pid, gt)
                    win_rows.append((name, game_type or "all", total, wins, f"{rate:.4f}"))
            self._write_section(
                writer, "win_rate",
                "Win rate per player by game type",
                [("player_name", "player display name"),
                 ("game_type", "gomoku / xiangqi / all"),
                 ("total_games", "finished battles"),
                 ("wins", "battles won"),
                 ("win_rate", "wins divided by total_games")],
                ["player_name", "game_type", "total_games", "wins", "win_rate"],
                win_rows)

            pattern_rows = []
            for game_type in ("gomoku", "xiangqi"):
                for pattern, support in self.get_opening_patterns(game_type):
                    pattern_rows.append((game_type, " ".join(pattern), support))
            self._write_section(
                writer, "opening_patterns",
                "Frequent opening move sequences (PrefixSpan, first 10 moves)",
                [("game_type", "gomoku / xiangqi"),
                 ("pattern", "space separated move sequence"),
                 ("support", "number of battles containing the pattern")],
                ["game_type", "pattern", "support"],
                pattern_rows)
        return file_path
