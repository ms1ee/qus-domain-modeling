"""Data analysis center: activity ranking, win rates, sequence mining, export."""
import csv
import time
from collections import Counter, defaultdict, deque

SECONDS_PER_DAY = 86400
GOMOKU_SIZE = 15
HEAT_CHARS = " .:-=+*#%@"
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"


def _to_player_id(value):
    if hasattr(value, "player_id"):
        return value.player_id
    return value


def _parse_gomoku_position(text):
    """Parse a coordinate such as 'H8' into (row, col) or None."""
    if not isinstance(text, str) or len(text) < 2:
        return None
    letter = text[0].upper()
    if letter not in COLUMN_LETTERS:
        return None
    try:
        row = int(text[1:]) - 1
    except ValueError:
        return None
    col = COLUMN_LETTERS.index(letter)
    if not (0 <= row < GOMOKU_SIZE):
        return None
    return row, col


def _prefixspan(sequences, min_support, max_len):
    """PrefixSpan-style sequential pattern mining (SPMF-like).

    Returns a list of (pattern tuple, support) with support >= min_support.
    """
    results = []

    def mine(prefix, projected):
        if len(prefix) >= max_len:
            return
        extensions = defaultdict(list)
        for seq_index, start in projected:
            seq = sequences[seq_index]
            seen = set()
            for pos in range(start, len(seq)):
                item = seq[pos]
                if item in seen:
                    continue
                seen.add(item)
                extensions[item].append((seq_index, pos + 1))
        for item, proj in extensions.items():
            if len(proj) >= min_support:
                new_prefix = prefix + (item,)
                results.append((new_prefix, len(proj)))
                mine(new_prefix, proj)

    mine((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _finished_games(self, game_type=None):
        games = self.db.list_games(status="finished")
        if game_type is not None:
            games = [g for g in games if g["game_type"] == game_type]
        return games

    @staticmethod
    def _participates(game, player_id):
        return player_id in (game["player1_id"], game["player2_id"])

    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking over a sliding time window.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if now is None:
            now = time.time()
        window_start = now - days * SECONDS_PER_DAY
        games = sorted(self.db.list_games(), key=lambda g: g["start_time"])
        window = deque()
        counts = defaultdict(int)
        for game in games:
            if game["start_time"] > now:
                continue
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            while window and window[0]["start_time"] < window_start:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        names = self._player_names()
        result = []
        for player_id, count in counts.items():
            if count > 0:
                result.append((names.get(player_id, str(player_id)), count))
        result.sort(key=lambda item: (-item[1], item[0]))
        return result

    def get_win_rate(self, player_id, game_type=None):
        """Win rate of a player over finished battles (0.0 - 1.0)."""
        player_id = _to_player_id(player_id)
        games = [
            g for g in self._finished_games(game_type)
            if self._participates(g, player_id)
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        """Win rate grouped by week or month. Returns {period label: rate}."""
        player_id = _to_player_id(player_id)
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period == "weekly" else "%Y-%m"
        buckets = defaultdict(lambda: [0, 0])
        for game in self._finished_games(game_type):
            if not self._participates(game, player_id):
                continue
            timestamp = game["end_time"] or game["start_time"]
            label = time.strftime(fmt, time.localtime(timestamp))
            buckets[label][1] += 1
            if game["winner_id"] == player_id:
                buckets[label][0] += 1
        return {
            label: (wins / total if total else 0.0)
            for label, (wins, total) in sorted(buckets.items())
        }

    @staticmethod
    def _opponent_level(battle_count):
        if battle_count >= 20:
            return "expert"
        if battle_count >= 5:
            return "intermediate"
        return "novice"

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate grouped by opponent experience (number of finished battles)."""
        player_id = _to_player_id(player_id)
        finished = self._finished_games(game_type)
        experience = Counter()
        for game in finished:
            experience[game["player1_id"]] += 1
            experience[game["player2_id"]] += 1
        buckets = defaultdict(lambda: [0, 0])
        for game in finished:
            if not self._participates(game, player_id):
                continue
            opponent = (
                game["player2_id"] if game["player1_id"] == player_id
                else game["player1_id"]
            )
            level = self._opponent_level(experience[opponent])
            buckets[level][1] += 1
            if game["winner_id"] == player_id:
                buckets[level][0] += 1
        return {
            level: (wins / total if total else 0.0)
            for level, (wins, total) in buckets.items()
        }

    def get_opening_heatmap(self, game_type="gomoku", opening_length=4,
                            top_k=10, min_support=2):
        """Opening analysis for Gomoku.

        Returns a dict with:
          'grid': 15x15 list of counts of opening moves per intersection,
          'sequences': top-k frequent ordered move patterns [(tuple, support)].
        """
        grid = [[0] * GOMOKU_SIZE for _ in range(GOMOKU_SIZE)]
        sequences = []
        for game in self._finished_games(game_type):
            moves = [m for m in game["move_sequence"].split(";") if m][:opening_length]
            if not moves:
                continue
            sequences.append(moves)
            for text in moves:
                pos = _parse_gomoku_position(text)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        patterns = _prefixspan(sequences, min_support, opening_length)
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return {"grid": grid, "sequences": patterns[:top_k]}

    @staticmethod
    def render_heatmap(grid):
        """Render a 15x15 count grid as an ASCII heatmap string."""
        peak = max((max(row) for row in grid), default=0)
        lines = ["   " + " ".join(COLUMN_LETTERS)]
        for r, row in enumerate(grid):
            chars = []
            for value in row:
                if value == 0 or peak == 0:
                    chars.append(HEAT_CHARS[0])
                else:
                    idx = 1 + int((value / peak) * (len(HEAT_CHARS) - 2))
                    chars.append(HEAT_CHARS[min(idx, len(HEAT_CHARS) - 1)])
            lines.append(f"{r + 1:>2} " + " ".join(chars))
        lines.append("Legend: ' ' = 0, '.' (low) ... '@' (peak)")
        return "\n".join(lines)

    def export_csv(self, file_path, days=7):
        """Export analysis results to CSV with field description headers."""
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)

            handle.write("# Section 1: 7-day battle frequency ranking (sliding window)\n")
            handle.write("# Fields: rank=ranking position, player_name=player name, "
                         "battle_count=battles within the window\n")
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(
                    self.get_activity_ranking(days), start=1):
                writer.writerow([rank, name, count])

            handle.write("# Section 2: win rate per player\n")
            handle.write("# Fields: player_name=player name, total_battles=finished battles, "
                         "wins=won battles, win_rate=wins/total_battles (0-1)\n")
            writer.writerow(["player_name", "total_battles", "wins", "win_rate"])
            for player_id, name in sorted(names.items()):
                games = [g for g in self._finished_games()
                         if self._participates(g, player_id)]
                wins = sum(1 for g in games if g["winner_id"] == player_id)
                rate = self.get_win_rate(player_id)
                writer.writerow([name, len(games), wins, f"{rate:.4f}"])

            handle.write("# Section 3: frequent opening move patterns (Gomoku)\n")
            handle.write("# Fields: pattern=ordered move sequence, support=number of battles "
                         "containing the pattern\n")
            writer.writerow(["pattern", "support"])
            for pattern, support in self.get_opening_heatmap()["sequences"]:
                writer.writerow([" -> ".join(pattern), support])
        return file_path
