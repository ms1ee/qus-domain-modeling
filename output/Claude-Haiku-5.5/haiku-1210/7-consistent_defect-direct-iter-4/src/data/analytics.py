"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import collections
import csv
import os
import re
import time

SECONDS_PER_DAY = 86400
HEAT_SHADES = " .:-=+*#%@"
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
MOVE_TOKEN = re.compile(r"^([A-Oa-o])(\d{1,2})$")


def prefixspan(sequences, min_support, max_length):
    """Mine sequential patterns (PrefixSpan style) from a list of item sequences.

    Returns a list of (pattern_tuple, support) for every frequent pattern with
    length <= max_length. Support is the number of sequences containing the pattern.
    """
    results = []

    def _mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        occurrences = collections.defaultdict(dict)  # item -> {seq_index: position}
        for seq_index, start in projected:
            sequence = sequences[seq_index]
            seen = set()
            for pos in range(start, len(sequence)):
                item = sequence[pos]
                if item not in seen:
                    seen.add(item)
                    occurrences[item][seq_index] = pos
        for item in sorted(occurrences):
            occ = occurrences[item]
            if len(occ) < min_support:
                continue
            new_prefix = prefix + (item,)
            results.append((new_prefix, len(occ)))
            new_projected = [(idx, pos + 1) for idx, pos in occ.items()]
            _mine(new_prefix, new_projected)

    _mine((), [(i, 0) for i in range(len(sequences))])
    return results


def opponent_level(battle_count):
    """Classify an opponent by their number of finished battles."""
    if battle_count < 5:
        return "novice"
    if battle_count < 20:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- helpers -------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    @staticmethod
    def _name_of(names, player_id):
        return names.get(player_id, f"Deleted#{player_id}")

    def _finished_games(self, player_id=None, game_type=None):
        sql = "SELECT * FROM games WHERE status = 'finished'"
        params = []
        if player_id is not None:
            sql += " AND (player1_id = ? OR player2_id = ?)"
            params.extend([player_id, player_id])
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        sql += " ORDER BY start_time ASC, game_id ASC"
        return self.db_manager.fetch_all(sql, params)

    # ----- player activity -----------------------------------------------
    def get_activity_ranking(self, days=7):
        """Sliding-window battle frequency ranking over the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time()
        window = days * SECONDS_PER_DAY
        rows = self.db_manager.fetch_all(
            """
            SELECT player1_id, player2_id, start_time FROM games
            WHERE start_time <= ? ORDER BY start_time ASC, game_id ASC
            """,
            (now,),
        )
        names = self._player_names()
        events = collections.deque()
        counts = collections.Counter()

        def expire(cutoff):
            while events and events[0][0] < cutoff:
                _, p1, p2 = events.popleft()
                counts[p1] -= 1
                counts[p2] -= 1

        for row in rows:
            ts = row["start_time"]
            p1, p2 = row["player1_id"], row["player2_id"]
            events.append((ts, p1, p2))
            counts[p1] += 1
            counts[p2] += 1
            expire(ts - window)
        expire(now - window)

        ranking = [
            (self._name_of(names, pid), count)
            for pid, count in counts.items()
            if count > 0
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="monthly", game_type=None):
        """Returns a list of (period label, win rate, battles) sorted by label."""
        if period == "weekly":
            fmt = "%Y-W%W"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        stats = collections.defaultdict(lambda: [0, 0])  # label -> [wins, total]
        for game in self._finished_games(player_id, game_type):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            stats[label][1] += 1
            if game["winner_id"] == player_id:
                stats[label][0] += 1
        result = []
        for label in sorted(stats):
            wins, total = stats[label]
            result.append((label, wins / total if total else 0.0, total))
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns {level: (win rate, battles)} where level is based on opponent experience."""
        all_finished = self._finished_games()
        battle_counts = collections.Counter()
        for game in all_finished:
            battle_counts[game["player1_id"]] += 1
            battle_counts[game["player2_id"]] += 1

        stats = {level: [0, 0] for level in ("novice", "intermediate", "expert")}
        for game in self._finished_games(player_id, game_type):
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level(battle_counts[opponent])
            stats[level][1] += 1
            if game["winner_id"] == player_id:
                stats[level][0] += 1
        return {
            level: (wins / total if total else 0.0, total)
            for level, (wins, total) in stats.items()
        }

    # ----- sequence mining -----------------------------------------------
    def get_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=3, opening_moves=10):
        """Mine high-frequency move sequences from the opening of finished games.

        Returns a list of (tuple of moves, support) with pattern length >= 2.
        """
        sequences = []
        for game in self._finished_games(game_type=game_type):
            tokens = [
                token.strip().upper()
                for token in (game["move_sequence"] or "").split(",")
                if token.strip()
            ][:opening_moves]
            if tokens:
                sequences.append(tokens)
        patterns = prefixspan(sequences, min_support, max_length)
        result = [(pattern, support) for pattern, support in patterns if len(pattern) >= 2]
        result.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return result

    # ----- opening heatmap -----------------------------------------------
    def get_opening_heatmap(self, game_type="gomoku"):
        """Count every move played in every game of the given type on a 15x15 grid."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        sql = "SELECT move_sequence FROM games"
        params = ()
        if game_type:
            sql += " WHERE game_type = ?"
            params = (game_type,)
        for game in self.db_manager.fetch_all(sql, params):
            for token in (game["move_sequence"] or "").split(","):
                match = MOVE_TOKEN.match(token.strip())
                if not match:
                    continue
                col = COLUMN_LETTERS.index(match.group(1).upper())
                row = int(match.group(2)) - 1
                if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
                    counts[row][col] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        """Render the heatmap as ASCII shades (' ' = never played, '@' = most played)."""
        max_value = max(max(row) for row in counts) if counts else 0
        levels = len(HEAT_SHADES)
        lines = ["Opening Heatmap (move frequency per intersection)"]
        lines.append("    " + "".join(letter * 2 for letter in COLUMN_LETTERS[:len(counts[0])]))
        for r, row in enumerate(counts):
            cells = []
            for value in row:
                if value == 0 or max_value == 0:
                    index = 0
                else:
                    index = 1 + (value * (levels - 2)) // max_value
                    index = min(index, levels - 1)
                cells.append(HEAT_SHADES[index] * 2)
            lines.append(f"{r + 1:>3} " + "".join(cells))
        legend = ", ".join(f"'{HEAT_SHADES[i]}'" for i in range(levels))
        lines.append(f"Legend (low -> high): {legend}; max = {max_value}")
        return "\n".join(lines)

    # ----- export --------------------------------------------------------
    def export_report_csv(self, file_path, days=7, game_type="gomoku"):
        """Export all analysis results to a CSV file with field description headers."""
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        names = self._player_names()
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)

            handle.write("# Section: activity_ranking\n")
            handle.write(
                f"# Description: battle frequency in the last {days} days (sliding window). "
                "Fields: player_name = display name; battle_count = battles in window.\n"
            )
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow([name, count])
            handle.write("\n")

            handle.write("# Section: win_rates\n")
            handle.write(
                "# Description: overall win rate of each player. "
                "Fields: player_name = display name; win_rate = wins / finished battles; "
                "battles = finished battles.\n"
            )
            writer.writerow(["player_name", "win_rate", "battles"])
            for pid, name in sorted(names.items(), key=lambda item: item[0]):
                games = self._finished_games(pid)
                writer.writerow([name, f"{self.get_win_rate(pid):.4f}", len(games)])
            handle.write("\n")

            handle.write("# Section: frequent_sequences\n")
            handle.write(
                "# Description: high-frequency move sequences in openings. "
                "Fields: pattern = moves in order; support = number of games containing the pattern.\n"
            )
            writer.writerow(["pattern", "support"])
            for pattern, support in self.get_frequent_sequences(game_type or "gomoku"):
                writer.writerow([" -> ".join(pattern), support])
            handle.write("\n")

            handle.write("# Section: opening_heatmap\n")
            handle.write(
                "# Description: move counts per intersection. "
                "Fields: row = row label (1-15); column = column letter (A-O); count = moves played there.\n"
            )
            writer.writerow(["row", "column", "count"])
            heatmap = self.get_opening_heatmap(game_type or "gomoku")
            for r, line in enumerate(heatmap):
                for c, value in enumerate(line):
                    if value:
                        writer.writerow([r + 1, COLUMN_LETTERS[c], value])
        return file_path
