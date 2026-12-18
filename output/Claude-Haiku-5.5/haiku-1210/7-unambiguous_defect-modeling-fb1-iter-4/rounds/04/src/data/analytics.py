"""Data analysis center: activity ranking, win rates, sequence mining, heatmap and CSV export."""

import csv
import re
import time
from collections import Counter, defaultdict, deque

from data.database import STATUS_FINISHED

SECONDS_PER_DAY = 86400
GRID_SIZE = 15
HEAT_SHADES = "+.:-=*#%@"
COORD_RE = re.compile(r"([A-Oa-o])(\d{1,2})")
STRONG_THRESHOLD = 0.6
MEDIUM_THRESHOLD = 0.4
MIN_RATED_GAMES = 3


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager
        self.last_run_time = None

    def _mark_run(self):
        self.last_run_time = time.time()

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    # ----- activity ----------------------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle-frequency ranking over a timestamp sliding window of `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        window_seconds = max(1, int(days)) * SECONDS_PER_DAY
        window_start = now - window_seconds
        events = sorted(
            (g["start_time"], g["player1_id"], g["player2_id"])
            for g in self.db.list_games()
            if g["start_time"] <= now
        )
        active = deque()
        counts = Counter()
        for ts, p1, p2 in events:
            if ts < window_start:
                continue
            active.append((ts, p1, p2))
            counts[p1] += 1
            counts[p2] += 1
            # Slide the window: drop events that have moved out of range.
            while active and active[0][0] < window_start:
                _, old1, old2 = active.popleft()
                counts[old1] -= 1
                counts[old2] -= 1
        names = self._names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self._mark_run()
        return ranking

    # ----- win rates ---------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        games = [
            g for g in self.db.list_games(game_type=game_type, status=STATUS_FINISHED)
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        self._mark_run()
        return wins / len(games)

    @staticmethod
    def _period_key(timestamp, period):
        if period == "monthly":
            return time.strftime("%Y-%m", time.localtime(timestamp))
        if period == "weekly":
            return time.strftime("%G-W%V", time.localtime(timestamp))
        raise ValueError(f"unknown period: {period}")

    def get_win_rate_by_period(self, game_type=None, period="weekly"):
        """Return a list of dicts: period, player_id, player_name, wins, games, win_rate."""
        names = self._names()
        stats = defaultdict(lambda: [0, 0])
        for game in self.db.list_games(game_type=game_type, status=STATUS_FINISHED):
            stamp = game["end_time"] or game["start_time"]
            key = self._period_key(stamp, period)
            for pid in (game["player1_id"], game["player2_id"]):
                entry = stats[(key, pid)]
                entry[1] += 1
                if game["winner_id"] == pid:
                    entry[0] += 1
        rows = []
        for (key, pid), (wins, games) in sorted(stats.items()):
            rows.append({
                "period": key,
                "player_id": pid,
                "player_name": names.get(pid, pid),
                "wins": wins,
                "games": games,
                "win_rate": round(wins / games, 4),
            })
        self._mark_run()
        return rows

    def get_win_rate_by_opponent_level(self, game_type=None):
        """Win rate of each player against opponents grouped by opponent level.

        Opponent level is derived from the opponent's overall win rate:
        strong (>= 0.6), medium (>= 0.4), weak (< 0.4), unrated (< 3 finished games).
        """
        names = self._names()
        finished = self.db.list_games(game_type=game_type, status=STATUS_FINISHED)
        totals = defaultdict(lambda: [0, 0])
        for game in finished:
            for pid in (game["player1_id"], game["player2_id"]):
                totals[pid][1] += 1
                if game["winner_id"] == pid:
                    totals[pid][0] += 1

        def level_of(pid):
            wins, games = totals[pid]
            if games < MIN_RATED_GAMES:
                return "unrated"
            rate = wins / games
            if rate >= STRONG_THRESHOLD:
                return "strong"
            if rate >= MEDIUM_THRESHOLD:
                return "medium"
            return "weak"

        stats = defaultdict(lambda: [0, 0])
        for game in finished:
            pairs = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for pid, opponent in pairs:
                key = (pid, level_of(opponent))
                stats[key][1] += 1
                if game["winner_id"] == pid:
                    stats[key][0] += 1
        rows = []
        for (pid, level), (wins, games) in sorted(stats.items()):
            rows.append({
                "player_id": pid,
                "player_name": names.get(pid, pid),
                "opponent_level": level,
                "wins": wins,
                "games": games,
                "win_rate": round(wins / games, 4),
            })
        self._mark_run()
        return rows

    # ----- sequence mining ---------------------------------------------------
    @staticmethod
    def _prefix_span(sequences, min_support, max_length):
        """PrefixSpan-style frequent sequential pattern mining.

        Returns a list of (pattern as list of items, support) tuples.
        """
        results = []

        def grow(prefix, projected):
            if len(prefix) >= max_length:
                return
            counts = Counter()
            for seq_index, start in projected:
                counts.update(set(sequences[seq_index][start:]))
            for item in sorted(counts):
                support = counts[item]
                if support < min_support:
                    continue
                new_prefix = prefix + [item]
                results.append((new_prefix, support))
                next_projected = []
                for seq_index, start in projected:
                    seq = sequences[seq_index]
                    for pos in range(start, len(seq)):
                        if seq[pos] == item:
                            next_projected.append((seq_index, pos + 1))
                            break
                grow(new_prefix, next_projected)

        grow([], [(i, 0) for i in range(len(sequences))])
        results.sort(key=lambda entry: (-entry[1], -len(entry[0]), entry[0]))
        return results

    def mine_sequence_patterns(self, game_type=None, min_support=2, max_length=4, opening_length=8):
        """Mine high-frequency opening move sequences.

        Returns a list of (moveSequence string, support) tuples.
        """
        sequences = []
        for game in self.db.list_games(game_type=game_type):
            tokens = game["move_sequence"].split()[:opening_length]
            if tokens:
                sequences.append(tokens)
        patterns = self._prefix_span(sequences, min_support, max_length)
        self._mark_run()
        return [(" ".join(items), support) for items, support in patterns]

    def build_opening_heatmap(self, game_type="gomoku", min_support=2, max_length=3, opening_length=8):
        """Build an opening heatmap from mined patterns (Gomoku coordinates only).

        Returns a dict with keys: grid (2D list), gridData (text), asciiRendering (text).
        """
        patterns = self.mine_sequence_patterns(game_type, min_support, max_length, opening_length)
        grid = [[0] * GRID_SIZE for _ in range(GRID_SIZE)]
        for sequence_text, support in patterns:
            for token in sequence_text.split():
                match = COORD_RE.fullmatch(token)
                if not match:
                    continue
                col = "ABCDEFGHIJKLMNO".index(match.group(1).upper())
                row = int(match.group(2)) - 1
                if 0 <= row < GRID_SIZE:
                    grid[row][col] += support
        peak = max(max(row) for row in grid)
        grid_data = "\n".join(",".join(str(v) for v in row) for row in grid)
        lines = ["    " + "".join(letter + " " for letter in "ABCDEFGHIJKLMNO").rstrip()]
        for r in range(GRID_SIZE):
            cells = []
            for c in range(GRID_SIZE):
                value = grid[r][c]
                if peak == 0 or value == 0:
                    cells.append(HEAT_SHADES[0])
                else:
                    index = 1 + int(value / peak * (len(HEAT_SHADES) - 2))
                    cells.append(HEAT_SHADES[min(index, len(HEAT_SHADES) - 1)])
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        lines.append("图例: '+' 无开局使用, '.' 低频 ... '@' 高频")
        return {"grid": grid, "gridData": grid_data, "asciiRendering": "\n".join(lines)}

    # ----- CSV export --------------------------------------------------------
    def _write_csv(self, file_path, description, header, rows):
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            for line in description:
                fh.write(f"# {line}\n")
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)
        self._mark_run()
        return {
            "filePath": file_path,
            "headerDescription": "\n".join(description),
            "exportedAt": time.time(),
        }

    def export_activity_ranking_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        description = [
            f"Activity ranking: battles in the last {days} days (sliding window)",
            "rank: position in the ranking, 1 = most active",
            "player_name: name of the player",
            "battle_count: number of battles the player took part in",
        ]
        rows = [(i + 1, name, count) for i, (name, count) in enumerate(ranking)]
        return self._write_csv(file_path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, file_path, game_type=None, period="weekly"):
        stats = self.get_win_rate_by_period(game_type, period)
        description = [
            f"Win rate statistics grouped by {period} period",
            "period: time bucket of the statistic",
            "player_id: unique player identifier",
            "player_name: name of the player",
            "wins: number of wins in the period",
            "games: number of finished games in the period",
            "win_rate: wins divided by games",
        ]
        rows = [(s["period"], s["player_id"], s["player_name"], s["wins"], s["games"], s["win_rate"])
                for s in stats]
        return self._write_csv(
            file_path, description,
            ["period", "player_id", "player_name", "wins", "games", "win_rate"], rows)

    def export_pattern_csv(self, file_path, game_type=None):
        patterns = self.mine_sequence_patterns(game_type)
        description = [
            "Frequent opening move sequences mined with PrefixSpan",
            "move_sequence: space-separated moves in the pattern",
            "support: number of games containing the pattern",
        ]
        rows = [(sequence, support) for sequence, support in patterns]
        return self._write_csv(file_path, description, ["move_sequence", "support"], rows)
