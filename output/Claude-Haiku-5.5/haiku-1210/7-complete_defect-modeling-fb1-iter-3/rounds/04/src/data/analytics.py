"""Data analysis center: activity ranking, win rates, opening heatmaps,
frequent move-sequence mining and CSV export."""

import csv
import time
from collections import Counter, deque
from itertools import combinations

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_gomoku_coordinate
from game.xiangqi import XIANGQI_COLS, XIANGQI_FILES, XIANGQI_ROWS, parse_move_text

SECONDS_PER_DAY = 86400
HEAT_SCALE = ".:-=+*#%@"
PERIOD_TYPES = ("weekly", "monthly")
OPPONENT_LEVELS = ("novice", "intermediate", "expert")


def opponent_level_for(finished_count):
    """Classify an opponent by how many finished battles they have played."""
    if finished_count < 5:
        return "novice"
    if finished_count < 20:
        return "intermediate"
    return "expert"


def period_label(timestamp, period_type):
    """Return a weekly (ISO week) or monthly label for a Unix timestamp."""
    local = time.localtime(timestamp)
    if period_type == "monthly":
        return time.strftime("%Y-%m", local)
    return time.strftime("%G-W%V", local)


def _heat_char(value, maximum):
    if value <= 0 or maximum <= 0:
        return "."
    index = 1 + min(7, int(value * 8 / maximum))
    return HEAT_SCALE[index]


class AnalyticsCenter:
    """Computes the statistics shown in the Data Analysis Center."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----------------------------------------------------------- helpers
    def _battles(self, game_type=None, finished_only=False, player_id=None):
        result = []
        for battle in self.db.fetch_battles_for_analysis():
            if battle["status"] == "abandoned":
                continue
            if finished_only and battle["status"] != "finished":
                continue
            if game_type and battle["game_type"] != game_type:
                continue
            if player_id and player_id not in (battle["player1_id"], battle["player2_id"]):
                continue
            result.append(battle)
        return result

    @staticmethod
    def _stats(games, player_id):
        total = len(games)
        wins = sum(1 for game in games if game["winner_id"] == player_id)
        rate = wins / total if total else 0.0
        return total, wins, rate

    def _board_spec(self, game_type):
        if game_type == "gomoku":
            def parse_gomoku(token):
                return parse_gomoku_coordinate(token, BOARD_SIZE)

            return (
                BOARD_SIZE,
                BOARD_SIZE,
                [str(i + 1) for i in range(BOARD_SIZE)],
                list(COLUMN_LETTERS[:BOARD_SIZE]),
                parse_gomoku,
            )
        if game_type == "xiangqi":
            def parse_xiangqi(token):
                parsed = parse_move_text(token)
                if parsed is None:
                    return None
                return parsed[2], parsed[3]  # destination square

            return (
                XIANGQI_ROWS,
                XIANGQI_COLS,
                [str(i) for i in range(XIANGQI_ROWS)],
                list(XIANGQI_FILES),
                parse_xiangqi,
            )
        raise ValueError(f"unknown game type: {game_type}")

    # ------------------------------------------------------ activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """7-day (or N-day) battle frequency ranking using a sliding window.

        Returns a list of (player name, battle count) sorted by count descending.
        Registered players with no battles in the window are included with 0;
        player IDs that appear in battles but have no player record are shown by ID.
        """
        if days < 1:
            raise ValueError("days must be at least 1")
        now = time.time() if now is None else float(now)
        window = days * SECONDS_PER_DAY
        battles = sorted(
            (b for b in self._battles() if b["start_time"] <= now),
            key=lambda b: b["start_time"],
        )
        active = deque()
        counts = Counter()
        for battle in battles:
            active.append(battle)
            counts[battle["player1_id"]] += 1
            counts[battle["player2_id"]] += 1
            left_edge = battle["start_time"] - window
            while active and active[0]["start_time"] < left_edge:
                old = active.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        left_edge = now - window
        while active and active[0]["start_time"] < left_edge:
            old = active.popleft()
            counts[old["player1_id"]] -= 1
            counts[old["player2_id"]] -= 1

        names = {}
        for player in self.db.list_players():
            names[player["player_id"]] = player["name"]
        for battle in battles:
            for pid in (battle["player1_id"], battle["player2_id"]):
                names.setdefault(pid, pid)

        ranked = [
            (names[pid], max(0, counts.get(pid, 0)))
            for pid in names
        ]
        ranked.sort(key=lambda item: (-item[1], item[0]))
        return ranked

    # ------------------------------------------------------------ win rates
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by finished battles for the player (0.0 when none)."""
        games = self._battles(game_type, finished_only=True, player_id=player_id)
        _, _, rate = self._stats(games, player_id)
        return rate

    def get_player_win_table(self, game_type=None):
        """Win statistics for every registered player."""
        battles = self._battles(game_type, finished_only=True)
        table = []
        for player in self.db.list_players():
            pid = player["player_id"]
            games = [b for b in battles if pid in (b["player1_id"], b["player2_id"])]
            total, wins, rate = self._stats(games, pid)
            table.append({
                "player_id": pid,
                "player_name": player["name"],
                "games": total,
                "wins": wins,
                "win_rate": rate,
            })
        table.sort(key=lambda r: (-r["win_rate"], -r["games"], r["player_name"]))
        return table

    def get_win_rate_by_period(self, player_id, game_type=None, period_type="weekly"):
        """Win rate of one player grouped by ISO week or calendar month."""
        if period_type not in PERIOD_TYPES:
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        games = self._battles(game_type, finished_only=True, player_id=player_id)
        groups = {}
        for game in games:
            label = period_label(game["end_time"] or game["start_time"], period_type)
            groups.setdefault(label, []).append(game)
        rows = []
        for label in sorted(groups):
            total, wins, rate = self._stats(groups[label], player_id)
            rows.append({"period": label, "games": total, "wins": wins, "win_rate": rate})
        return rows

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of one player against novice / intermediate / expert opponents."""
        all_finished = self._battles(game_type, finished_only=True)
        counts = Counter()
        for game in all_finished:
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1

        stats = {level: {"games": 0, "wins": 0, "win_rate": 0.0} for level in OPPONENT_LEVELS}
        for game in all_finished:
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            opponent = game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]
            level = opponent_level_for(counts[opponent])
            stats[level]["games"] += 1
            if game["winner_id"] == player_id:
                stats[level]["wins"] += 1
        for level in OPPONENT_LEVELS:
            games = stats[level]["games"]
            stats[level]["win_rate"] = stats[level]["wins"] / games if games else 0.0
        return stats

    # ------------------------------------------------------ opening heatmap
    def get_opening_heatmap(self, game_type, opening_length=10):
        """Count how often each square is used in the opening and render it as ASCII."""
        rows, cols, row_labels, col_labels, parse = self._board_spec(game_type)
        counts = [[0] * cols for _ in range(rows)]
        for battle in self._battles(game_type):
            for token in battle["move_sequence"].split()[:opening_length]:
                position = parse(token)
                if position is None:
                    continue
                r, c = position
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
        maximum = max(max(row) for row in counts) if counts else 0
        ascii_output = self._render_heatmap(counts, row_labels, col_labels, maximum)
        return {
            "game_type": game_type,
            "row_count": rows,
            "column_count": cols,
            "counts": counts,
            "ascii": ascii_output,
        }

    @staticmethod
    def _render_heatmap(counts, row_labels, col_labels, maximum):
        width = max(len(label) for label in row_labels)
        lines = []
        header = " " * (width + 1) + "".join(f"{label:<2}" for label in col_labels)
        lines.append(header.rstrip())
        for r, row in enumerate(counts):
            cells = "".join(f"{_heat_char(value, maximum):<2}" for value in row)
            lines.append(f"{row_labels[r]:>{width}} {cells}".rstrip())
        lines.append(
            f"图例: '.' = 0 次; ' :-=+*#%@' 频次递增; '@' = 最高频 ({maximum} 次)"
        )
        return "\n".join(lines)

    # --------------------------------------------------- sequence mining
    def mine_sequence_patterns(self, game_type, min_support=2, max_length=3, opening_length=8):
        """Frequent (not necessarily contiguous) opening move subsequences.

        A lightweight SPMF-style miner: each game contributes each distinct
        subsequence of length 2..max_length from its first opening_length moves
        once, and patterns whose support reaches min_support are returned as
        (pattern, support) sorted by support descending.
        """
        support = Counter()
        for battle in self._battles(game_type):
            moves = battle["move_sequence"].split()[:opening_length]
            seen = set()
            for length in range(2, max_length + 1):
                for indices in combinations(range(len(moves)), length):
                    seen.add(" ".join(moves[i] for i in indices))
            support.update(seen)
        patterns = [(p, c) for p, c in support.items() if c >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns

    # ------------------------------------------------------------- export
    @staticmethod
    def _write_csv(file_path, description_lines, header, rows):
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description_lines:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path

    def export_activity_ranking_csv(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        description = [
            "Field descriptions:",
            f"Activity ranking based on a sliding window of {days} day(s) (battle frequency).",
            "rank: position in the ranking, 1 = most battles",
            "player_name: display name of the player",
            "battle_count: number of battles the player took part in within the window",
        ]
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, start=1)]
        return self._write_csv(file_path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rates_csv(self, file_path, game_type=None):
        table = self.get_player_win_table(game_type)
        description = [
            "Field descriptions:",
            f"Win rate statistics (game type: {game_type or 'all'}).",
            "player_id: unique player identifier",
            "player_name: display name of the player",
            "games: number of finished battles",
            "wins: number of battles won",
            "win_rate: wins divided by games (0.0 to 1.0)",
        ]
        rows = [
            (r["player_id"], r["player_name"], r["games"], r["wins"], f"{r['win_rate']:.4f}")
            for r in table
        ]
        header = ["player_id", "player_name", "games", "wins", "win_rate"]
        return self._write_csv(file_path, description, header, rows)

    def export_sequence_patterns_csv(self, file_path, game_type):
        patterns = self.mine_sequence_patterns(game_type)
        description = [
            "Field descriptions:",
            f"Frequent opening move sequences for {game_type}.",
            "move_sequence: space-separated coordinates in play order (not necessarily contiguous)",
            "support_count: number of battles containing the sequence",
            "pattern_length: number of moves in the sequence",
        ]
        rows = [(pattern, count, len(pattern.split())) for pattern, count in patterns]
        header = ["move_sequence", "support_count", "pattern_length"]
        return self._write_csv(file_path, description, header, rows)
