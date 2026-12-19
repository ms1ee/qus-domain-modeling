"""Data analysis center: activity ranking, win rates, pattern mining, heatmaps and CSV export."""

import csv
import re
import time
from collections import Counter, defaultdict, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
DECIDED_CONDITION = "(status = 'finished' OR winner_id IS NOT NULL)"
BOARD_SPECS = {
    "gomoku": {
        "rows": 15,
        "columns": 15,
        "pattern": re.compile(r"([A-Oa-o])(\d{1,2})"),
        "letters": "ABCDEFGHIJKLMNO",
    },
    "xiangqi": {
        "rows": 10,
        "columns": 9,
        "pattern": re.compile(r"([a-iA-I])(\d)"),
        "letters": "abcdefghi",
    },
}


def opponent_level_of(battle_count):
    """Classify an opponent by the number of decided battles they have played."""
    if battle_count >= 15:
        return "expert"
    if battle_count >= 5:
        return "intermediate"
    return "novice"


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    def _now(self):
        return time.time()

    @staticmethod
    def _slide_window(timestamps, anchor, window_seconds):
        """Sliding window: drop timestamps that fall before (anchor - window)."""
        cutoff = anchor - window_seconds
        while timestamps and timestamps[0] < cutoff:
            timestamps.popleft()

    def _player_names(self):
        rows = self.db.query("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _finished_games(self, game_type=None):
        sql = f"SELECT * FROM games WHERE {DECIDED_CONDITION}"
        params = ()
        if game_type is not None:
            sql += " AND game_type = ?"
            params = (game_type,)
        sql += " ORDER BY end_time ASC"
        return [dict(row) for row in self.db.query(sql, params)]

    # ------------------------------------------------------------------
    # Player activity (RFM Frequency)
    # ------------------------------------------------------------------
    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for battles in the last `days` days, descending."""
        if days <= 0:
            raise ValueError("days must be positive")
        window = days * SECONDS_PER_DAY
        latest = self.db.query("SELECT MAX(start_time) AS latest FROM games")[0]["latest"]
        now = max(self._now(), latest) if latest is not None else self._now()
        rows = self.db.query(
            "SELECT player1_id, player2_id, start_time FROM games "
            "WHERE start_time >= ? ORDER BY start_time ASC",
            (now - window,),
        )
        windows = defaultdict(deque)
        for row in rows:
            ts = row["start_time"]
            for pid in (row["player1_id"], row["player2_id"]):
                timestamps = windows[pid]
                timestamps.append(ts)
                self._slide_window(timestamps, ts, window)

        names = self._player_names()
        ranking = []
        for pid, timestamps in windows.items():
            self._slide_window(timestamps, now, window)
            if timestamps:
                ranking.append((names.get(pid, str(pid)), len(timestamps)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------------
    # Win rates
    # ------------------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all battles the player has taken part in (optionally one game type)."""
        try:
            pid = int(player_id)
        except (TypeError, ValueError):
            return 0.0
        sql = "SELECT winner_id FROM games WHERE (player1_id = ? OR player2_id = ?)"
        params = [pid, pid]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        rows = self.db.query(sql, tuple(params))
        total = len(rows)
        if total == 0:
            return 0.0
        wins = sum(1 for row in rows if row["winner_id"] == pid)
        return wins / total

    def get_win_rate_statistics(self, game_type=None, period="monthly", opponent_level=None):
        """Win rates grouped by game type, weekly/monthly period and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        finished = self._finished_games()
        battle_counts = Counter()
        for game in finished:
            battle_counts[game["player1_id"]] += 1
            battle_counts[game["player2_id"]] += 1

        buckets = defaultdict(lambda: [0, 0])  # key -> [wins, battles]
        for game in finished:
            if game_type is not None and game["game_type"] != game_type:
                continue
            when = datetime.fromtimestamp(game["end_time"] or game["start_time"])
            if period == "weekly":
                iso = when.isocalendar()
                label = f"{iso[0]}-W{iso[1]:02d}"
            else:
                label = f"{when.year}-{when.month:02d}"
            perspectives = (
                (game["player1_id"], game["player2_id"]),
                (game["player2_id"], game["player1_id"]),
            )
            for me, opponent in perspectives:
                level = opponent_level_of(battle_counts[opponent])
                if opponent_level is not None and level != opponent_level:
                    continue
                key = (game["game_type"], label, level)
                buckets[key][1] += 1
                if game["winner_id"] == me:
                    buckets[key][0] += 1

        statistics = []
        for index, key in enumerate(sorted(buckets), start=1):
            wins, total = buckets[key]
            statistics.append({
                "statisticId": f"WR{index}",
                "gameType": key[0],
                "timePeriod": key[1],
                "opponentLevel": key[2],
                "battles": total,
                "winRate": wins / total if total else 0.0,
            })
        return statistics

    # ------------------------------------------------------------------
    # Sequence pattern mining (PrefixSpan, SPMF-style)
    # ------------------------------------------------------------------
    def mine_opening_patterns(self, game_type, min_support=2, opening_length=6, max_length=3):
        """Mine frequent move sequences in the openings of decided battles."""
        sequences = [
            game["move_sequence"].split()[:opening_length]
            for game in self._finished_games(game_type)
        ]
        if not sequences:
            return []
        results = []
        projected = [(seq, 0) for seq in sequences]
        self._prefixspan(projected, [], min_support, max_length, results)
        results.sort(key=lambda item: (-item[1], item[0]))
        patterns = []
        for index, (sequence, support) in enumerate(results, start=1):
            patterns.append({
                "patternId": f"MP{index}",
                "gameType": game_type,
                "sequence": " -> ".join(sequence),
                "support": support,
            })
        return patterns

    def _prefixspan(self, projected, prefix, min_support, max_length, results):
        if len(prefix) >= max_length:
            return
        support = Counter()
        for seq, start in projected:
            support.update(set(seq[start:]))
        for item in sorted(support):
            if support[item] < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((tuple(new_prefix), support[item]))
            new_projected = []
            for seq, start in projected:
                for index in range(start, len(seq)):
                    if seq[index] == item:
                        new_projected.append((seq, index + 1))
                        break
            self._prefixspan(new_projected, new_prefix, min_support, max_length, results)

    # ------------------------------------------------------------------
    # Opening heatmap
    # ------------------------------------------------------------------
    @staticmethod
    def _token_cells(game_type, token):
        spec = BOARD_SPECS[game_type]
        cells = []
        for letter, number in spec["pattern"].findall(token):
            if game_type == "gomoku":
                col = ord(letter.upper()) - ord("A")
                row = int(number) - 1
            else:
                col = ord(letter.lower()) - ord("a")
                row = int(number)
            if 0 <= row < spec["rows"] and 0 <= col < spec["columns"]:
                cells.append((row, col))
        return cells

    def _opening_counts(self, game_type, opening_length=6):
        spec = BOARD_SPECS[game_type]
        counts = [[0] * spec["columns"] for _ in range(spec["rows"])]
        for game in self._finished_games(game_type):
            for token in game["move_sequence"].split()[:opening_length]:
                for row, col in self._token_cells(game_type, token):
                    counts[row][col] += 1
        return counts

    def build_opening_heatmap(self, game_type, opening_length=6):
        """Return an ASCII heatmap of square usage within the opening moves."""
        if game_type not in BOARD_SPECS:
            raise ValueError(f"unsupported game type: {game_type}")
        spec = BOARD_SPECS[game_type]
        counts = self._opening_counts(game_type, opening_length)
        peak = max((max(line) for line in counts), default=0)

        def shade(value):
            if peak == 0 or value == 0:
                return " "
            index = round(value / peak * (len(HEATMAP_SHADES) - 1))
            return HEATMAP_SHADES[max(index, 1)]

        lines = [
            f"Opening Heatmap - {game_type} (first {opening_length} moves per battle)",
            f"Legend: ' ' = 0 ... '@' = peak ({peak})",
            "    " + "".join(f"{letter} " for letter in spec["letters"]),
        ]
        for row in range(spec["rows"]):
            label = row + 1 if game_type == "gomoku" else row
            cells = "".join(f"{shade(counts[row][col])} " for col in range(spec["columns"]))
            lines.append(f"{label:>3} {cells}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------
    def export_csv(self, file_path, days=7, period="monthly"):
        """Export all analysis results to a CSV file with description headers."""
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)

            writer.writerow(["section", "frequency_ranking"])
            writer.writerow(["description",
                             f"Battle frequency in the last {days} days (sliding window, RFM Frequency)"])
            writer.writerow(["field_description", "rank: position; player_name: player; "
                                                  "battle_count: battles in window"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for rank, (name, count) in enumerate(self.get_activity_ranking(days), start=1):
                writer.writerow([rank, name, count])
            writer.writerow([])

            writer.writerow(["section", "win_rate_statistics"])
            writer.writerow(["description", f"Win rates grouped by game type, {period} period "
                                            "and opponent level"])
            writer.writerow(["field_description", "game_type; time_period; opponent_level "
                                                  "(novice/intermediate/expert); battles; win_rate"])
            writer.writerow(["game_type", "time_period", "opponent_level", "battles", "win_rate"])
            for stat in self.get_win_rate_statistics(period=period):
                writer.writerow([stat["gameType"], stat["timePeriod"], stat["opponentLevel"],
                                 stat["battles"], f"{stat['winRate']:.4f}"])
            writer.writerow([])

            writer.writerow(["section", "move_sequence_patterns"])
            writer.writerow(["description", "Frequent opening move sequences (PrefixSpan)"])
            writer.writerow(["field_description", "pattern_id; game_type; sequence; support "
                                                  "(number of battles containing the pattern)"])
            writer.writerow(["pattern_id", "game_type", "sequence", "support"])
            for game_type in BOARD_SPECS:
                for pattern in self.mine_opening_patterns(game_type):
                    writer.writerow([pattern["patternId"], pattern["gameType"],
                                     pattern["sequence"], pattern["support"]])
            writer.writerow([])

            writer.writerow(["section", "opening_heatmap"])
            writer.writerow(["description", "Square usage counts within the first 6 opening moves"])
            writer.writerow(["field_description", "game_type; cell (column letter + row label); "
                                                  "count (non-zero cells only)"])
            writer.writerow(["game_type", "cell", "count"])
            for game_type, spec in BOARD_SPECS.items():
                counts = self._opening_counts(game_type)
                for row in range(spec["rows"]):
                    for col in range(spec["columns"]):
                        if counts[row][col]:
                            label = row + 1 if game_type == "gomoku" else row
                            cell = f"{spec['letters'][col]}{label}"
                            writer.writerow([game_type, cell, counts[row][col]])
        return file_path
