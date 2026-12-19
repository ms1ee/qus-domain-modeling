"""Data analysis center: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import os
import time
from collections import Counter, defaultdict, deque

from game.gomoku import BOARD_SIZE, COLS, parse_gomoku_position

SECONDS_PER_DAY = 86400
HEAT_SYMBOLS = " .:-=+*#%@"
PERIOD_FORMATS = {"week": "%Y-W%W", "month": "%Y-%m"}


def opponent_level(battle_count):
    """Classify an opponent by the number of finished battles they have played."""
    if battle_count < 5:
        return "beginner"
    if battle_count < 20:
        return "intermediate"
    return "advanced"


def mine_frequent_sequences(sequences, min_support=2, max_len=3):
    """PrefixSpan-style sequential pattern mining.

    sequences: list of lists of hashable items.
    Returns dict mapping pattern tuple -> support (number of sequences containing it).
    """
    results = {}
    if max_len < 1:
        return results

    def grow(prefix, projected):
        if len(prefix) >= max_len:
            return
        occurrences = defaultdict(list)
        for seq_index, pos in projected:
            seq = sequences[seq_index]
            first_seen = {}
            for i in range(pos, len(seq)):
                item = seq[i]
                if item not in first_seen:
                    first_seen[item] = i + 1
            for item, next_pos in first_seen.items():
                occurrences[item].append((seq_index, next_pos))
        for item, proj in occurrences.items():
            if len(proj) < min_support:
                continue
            new_prefix = prefix + (item,)
            results[new_prefix] = len(proj)
            grow(new_prefix, proj)

    grow((), [(i, 0) for i in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Computes statistics over stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else f"Player#{player_id}"

    def _games_for(self, player_id, game_type=None):
        """All battle records (any status) in which the player took part."""
        games = self.db.get_games(game_type=game_type)
        return [g for g in games if player_id in (g["player1_id"], g["player2_id"])]

    # ----- player activity -----
    def get_activity_ranking(self, days, now=None):
        """Battle counts per player over the last `days` days using a sliding window.

        Returns list of (player name, battle count) for every registered player,
        sorted by count descending.
        """
        if days <= 0:
            return []
        now = time.time() if now is None else now
        window = days * SECONDS_PER_DAY

        events = []
        for game in self.db.get_games():
            if game["start_time"] is None:
                continue
            for pid in (game["player1_id"], game["player2_id"]):
                events.append((game["start_time"], pid))
        events.sort()

        window_events = deque()
        counts = Counter()
        for ts, pid in events:
            if ts > now:
                break
            window_events.append((ts, pid))
            counts[pid] += 1
            while window_events and window_events[0][0] < ts - window:
                _, old_pid = window_events.popleft()
                counts[old_pid] -= 1
        while window_events and window_events[0][0] < now - window:
            _, old_pid = window_events.popleft()
            counts[old_pid] -= 1

        ranking = []
        for row in self.db.get_players():
            pid = row["player_id"]
            ranking.append((row["name"], max(counts.get(pid, 0), 0)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        games = self._games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_player_stats(self, player_id, game_type=None):
        """Returns (battles, wins)."""
        games = self._games_for(player_id, game_type)
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return len(games), wins

    def get_win_rate_by_period(self, player_id, period="month", game_type=None):
        """Returns dict period_label -> win rate, period in {'week', 'month'}."""
        if period not in PERIOD_FORMATS:
            raise ValueError("period must be 'week' or 'month'")
        fmt = PERIOD_FORMATS[period]
        stats = defaultdict(lambda: [0, 0])
        for game in self._games_for(player_id, game_type):
            key = time.strftime(fmt, time.localtime(game["start_time"]))
            stats[key][1] += 1
            if game["winner_id"] == player_id:
                stats[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(stats.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns dict level -> win rate. Level is based on the opponent's finished battles."""
        all_finished = self.db.get_games(status="finished")
        battle_counts = Counter()
        for game in all_finished:
            battle_counts[game["player1_id"]] += 1
            battle_counts[game["player2_id"]] += 1

        stats = defaultdict(lambda: [0, 0])
        for game in self._games_for(player_id, game_type):
            opp = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level(battle_counts[opp])
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        return {level: wins / total for level, (wins, total) in stats.items()}

    # ----- behavior analysis -----
    def get_opening_counts(self, game_type="gomoku", opening_length=6):
        """Count how often each board cell is played within the first moves of games."""
        if game_type != "gomoku":
            raise ValueError("Opening heatmap is only available for gomoku")
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db.get_games(game_type=game_type):
            for token in (game["move_sequence"] or "").split()[:opening_length]:
                pos = parse_gomoku_position(token)
                if pos is not None:
                    counts[pos[0]][pos[1]] += 1
        return counts

    def get_opening_heatmap(self, game_type="gomoku", opening_length=6):
        """Return an ASCII heatmap string of opening move frequencies."""
        counts = self.get_opening_counts(game_type, opening_length)
        max_value = max(max(row) for row in counts)
        lines = [f"Opening Heatmap ({game_type}, first {opening_length} moves per game)"]
        lines.append("Legend: ' ' = 0 ... '@' = maximum frequency (" + str(max_value) + ")")
        lines.append("   " + "".join(f"{c} " for c in COLS))
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                value = counts[r][c]
                if max_value == 0 or value == 0:
                    symbol = HEAT_SYMBOLS[0]
                else:
                    index = 1 + int((value / max_value) * (len(HEAT_SYMBOLS) - 2))
                    symbol = HEAT_SYMBOLS[min(index, len(HEAT_SYMBOLS) - 1)]
                cells.append(symbol + " ")
            lines.append(f"{r + 1:>2} " + "".join(cells))
        return "\n".join(lines)

    def get_frequent_sequences(self, game_type=None, min_support=2, max_len=3, opening_length=6):
        """Mine high-frequency opening move sequences. Returns list of (tuple, support)."""
        sequences = []
        for game in self.db.get_games(game_type=game_type):
            tokens = (game["move_sequence"] or "").split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        mined = mine_frequent_sequences(sequences, min_support, max_len)
        ordered = sorted(mined.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
        return [(pattern, support) for pattern, support in ordered]

    # ----- export -----
    def export_csv(self, path, days=7, now=None):
        """Export ranking, win rates and frequent sequences to CSV with description headers."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)

            handle.write(f"# Section 1: battle frequency ranking, last {days} days (sliding window)\n")
            handle.write("# rank: ranking position starting at 1\n")
            handle.write("# player_name: player display name\n")
            handle.write("# battle_count: number of battles started inside the window\n")
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(self.get_activity_ranking(days, now), 1):
                writer.writerow([index, name, count])
            writer.writerow([])

            handle.write("# Section 2: win rate statistics\n")
            handle.write("# player_name: player display name\n")
            handle.write("# game_type: all, gomoku or xiangqi\n")
            handle.write("# battles: battles played; wins: battles won; win_rate: wins / battles\n")
            writer.writerow(["player_name", "game_type", "battles", "wins", "win_rate"])
            for player_row in self.db.get_players():
                for game_type in (None, "gomoku", "xiangqi"):
                    battles, wins = self.get_player_stats(player_row["player_id"], game_type)
                    rate = wins / battles if battles else 0.0
                    writer.writerow([player_row["name"], game_type or "all", battles, wins,
                                     f"{rate:.4f}"])
            writer.writerow([])

            handle.write("# Section 3: frequent opening move sequences (PrefixSpan)\n")
            handle.write("# pattern: moves in order, separated by spaces\n")
            handle.write("# support: number of games containing the pattern\n")
            writer.writerow(["pattern", "support"])
            for pattern, support in self.get_frequent_sequences():
                writer.writerow([" ".join(pattern), support])
