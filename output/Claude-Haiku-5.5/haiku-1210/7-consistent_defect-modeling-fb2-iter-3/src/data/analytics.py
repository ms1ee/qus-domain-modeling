"""Data analysis center: activity ranking, win rates, sequence mining,
opening heatmaps and CSV export."""

import csv
import math
import time

from game.gomoku import BOARD_SIZE as GOMOKU_SIZE
from game.gomoku import COLUMN_LETTERS as GOMOKU_LETTERS
from game.gomoku import GomokuGame
from game.xiangqi import COLS as XQ_COLS
from game.xiangqi import COLUMN_LETTERS as XQ_LETTERS
from game.xiangqi import ROWS as XQ_ROWS
from game.xiangqi import parse_move

SECONDS_PER_DAY = 86400
SHADES = ".:-=+*#%@"
PERIOD_FORMATS = {"weekly": "%Y-W%W", "monthly": "%Y-%m"}
GAME_TYPE_DIMENSIONS = {
    "gomoku": (GOMOKU_SIZE, GOMOKU_SIZE),
    "xiangqi": (XQ_ROWS, XQ_COLS),
}
EXPORT_KINDS = ("ranking", "win_rate", "patterns")


def _key(value):
    """Normalise a player ID (raw value or Player object) to a comparable string."""
    if value is None:
        return None
    return str(getattr(value, "player_id", value))


def _prefixspan(sequences, min_support, max_length):
    """PrefixSpan-style sequential pattern mining (SPMF family).

    Returns a list of (tuple_of_items, support) where support is the number of
    sequences containing the pattern as a subsequence."""
    results = []

    def grow(prefix, projections):
        if len(prefix) >= max_length:
            return
        support = {}
        next_projections = {}
        for seq_index, pos in projections:
            sequence = sequences[seq_index]
            first_seen = {}
            for idx in range(pos, len(sequence)):
                first_seen.setdefault(sequence[idx], idx)
            for item, idx in first_seen.items():
                support[item] = support.get(item, 0) + 1
                next_projections.setdefault(item, []).append((seq_index, idx + 1))
        for item in sorted(support):
            if support[item] < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((tuple(new_prefix), support[item]))
            grow(new_prefix, next_projections[item])

    grow([], [(i, 0) for i in range(len(sequences))])
    return results


def _shade(value, peak):
    if value <= 0 or peak <= 0:
        return " "
    index = min(len(SHADES) - 1, math.ceil(value * (len(SHADES) - 1) / peak))
    return SHADES[index]


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.analysis_date = time.time()

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _normalise_game_type(game_type):
        if game_type is None:
            return None
        return str(game_type).strip().lower()

    def _player_names(self):
        return {_key(r["player_id"]): r["name"] for r in self.db_manager.list_player_records()}

    def _resolve_player(self, player_id):
        """Accept a raw ID, a Player object, or a player name; return the ID key."""
        if hasattr(player_id, "player_id"):
            return _key(player_id)
        for record in self.db_manager.list_player_records():
            if record["name"] == player_id:
                return _key(record["player_id"])
        return _key(player_id)

    def _is_player(self, raw, pk, names):
        """True if a stored ID value refers to player key pk (by ID or by name)."""
        if raw is None:
            return False
        if _key(raw) == pk:
            return True
        return pk in names and str(raw) == names[pk]

    def _battles(self, game_type=None, player_id=None):
        """All battles (any status) of the given type, optionally for one player."""
        games = self.db_manager.get_games(game_type=self._normalise_game_type(game_type))
        if player_id is None:
            return games
        names = self._player_names()
        pk = self._resolve_player(player_id)
        return [g for g in games
                if self._is_player(g["player1_id"], pk, names)
                or self._is_player(g["player2_id"], pk, names)]

    @staticmethod
    def classify_level(wins, total):
        if total == 0:
            return "unrated"
        rate = wins / total
        if rate >= 0.6:
            return "strong"
        if rate >= 0.4:
            return "intermediate"
        return "weak"

    # ----- player activity -----------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window frequency ranking over the last `days` days.

        When no reference time is given, the window is anchored to the most
        recent recorded battle, so the ranking reflects recorded activity
        rather than wall-clock time. Returns list of (player name, battle count)
        sorted by count descending."""
        games = self.db_manager.get_games()
        if now is None:
            if not games:
                return []
            now = max(g["start_time"] for g in games)
        since = int(now - float(days) * SECONDS_PER_DAY)
        names = self._player_names()
        counts = {}
        for game in games:
            if not (since <= game["start_time"] <= now):
                continue
            for pid in (_key(game["player1_id"]), _key(game["player2_id"])):
                counts[pid] = counts.get(pid, 0) + 1
        ranked = sorted(counts.items(),
                        key=lambda kv: (-kv[1], names.get(kv[0], kv[0])))
        return [(names.get(pid, pid), count) for pid, count in ranked]

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all battles the player took part in."""
        names = self._player_names()
        pk = self._resolve_player(player_id)
        games = self._battles(game_type, player_id)
        if not games:
            return 0.0
        wins = sum(1 for g in games if self._is_player(g["winner_id"], pk, names))
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        fmt = PERIOD_FORMATS.get(period)
        if fmt is None:
            raise ValueError("period must be 'weekly' or 'monthly'")
        names = self._player_names()
        pk = self._resolve_player(player_id)
        buckets = {}
        for game in self._battles(game_type, player_id):
            label = time.strftime(fmt, time.localtime(game["start_time"]))
            wins, total = buckets.get(label, (0, 0))
            won = self._is_player(game["winner_id"], pk, names)
            buckets[label] = (wins + (1 if won else 0), total + 1)
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def _overall_records(self, game_type=None):
        names = self._player_names()
        records = {}
        for game in self._battles(game_type):
            for pid in (_key(game["player1_id"]), _key(game["player2_id"])):
                wins, total = records.get(pid, (0, 0))
                won = self._is_player(game["winner_id"], pid, names)
                records[pid] = (wins + (1 if won else 0), total + 1)
        return records

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of player_id grouped by the opponent's level
        (strong / intermediate / weak / unrated, based on overall win rate)."""
        names = self._player_names()
        overall = self._overall_records(game_type)
        pk = self._resolve_player(player_id)
        buckets = {}
        for game in self._battles(game_type, player_id):
            p1, p2 = _key(game["player1_id"]), _key(game["player2_id"])
            opponent = p2 if p1 == pk else p1
            level = self.classify_level(*overall.get(opponent, (0, 0)))
            wins, total = buckets.get(level, (0, 0))
            won = self._is_player(game["winner_id"], pk, names)
            buckets[level] = (wins + (1 if won else 0), total + 1)
        return {level: wins / total for level, (wins, total) in sorted(buckets.items())}

    def get_win_rate_table(self, game_type=None):
        names = self._player_names()
        rows = []
        for pid, name in sorted(names.items(), key=lambda kv: kv[1]):
            games = self._battles(game_type, pid)
            wins = sum(1 for g in games if self._is_player(g["winner_id"], pid, names))
            rate = wins / len(games) if games else 0.0
            rows.append({"player_name": name,
                         "game_type": self._normalise_game_type(game_type) or "all",
                         "games": len(games), "wins": wins, "win_rate": rate})
        return rows

    # ----- sequence pattern mining ---------------------------------------
    def mine_move_patterns(self, game_type=None, min_support=2, max_length=3,
                           min_length=2, top_k=10):
        sequences = [g["move_sequence"].split()
                     for g in self.db_manager.get_games(
                         game_type=self._normalise_game_type(game_type))
                     if g["move_sequence"]]
        patterns = _prefixspan(sequences, max(1, min_support), max_length)
        result = [(" ".join(seq), support) for seq, support in patterns
                  if len(seq) >= min_length]
        result.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return result[:top_k]

    # ----- opening heatmap -----------------------------------------------
    @staticmethod
    def _target_cell(game_type, token):
        if game_type == "gomoku":
            return GomokuGame._parse_position(token)
        parsed = parse_move(token)
        return None if parsed is None else (parsed[2], parsed[3])

    def build_opening_heatmap(self, game_type):
        game_type = self._normalise_game_type(game_type)
        if game_type not in GAME_TYPE_DIMENSIONS:
            raise ValueError("unknown game type: " + str(game_type))
        rows, cols = GAME_TYPE_DIMENSIONS[game_type]
        grid = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.get_games(game_type=game_type):
            for token in game["move_sequence"].split():
                cell = self._target_cell(game_type, token)
                if cell is None:
                    continue
                r, c = cell
                if 0 <= r < rows and 0 <= c < cols:
                    grid[r][c] += 1
        return {"gameType": game_type, "moveCountGrid": grid}

    @staticmethod
    def render_heatmap(heatmap):
        game_type = heatmap["gameType"]
        grid = heatmap["moveCountGrid"]
        gomoku = game_type == "gomoku"
        letters = GOMOKU_LETTERS if gomoku else XQ_LETTERS
        peak = max((v for row in grid for v in row), default=0)
        lines = [f"Opening Heatmap ({game_type}) - counts of every move played, peak = {peak}"]
        lines.append("    " + "".join(f"{ch} " for ch in letters))
        for r, row in enumerate(grid):
            label = r + 1 if gomoku else r
            cells = "".join(_shade(v, peak) * 2 for v in row)
            lines.append(f"{label:>3} {cells}")
        lines.append("Legend: ' ' = 0 moves, ':' low ... '@' peak")
        return "\n".join(lines)

    # ----- CSV export ----------------------------------------------------
    def export_csv(self, file_path, kind="ranking", days=7, game_type=None):
        if kind == "ranking":
            descriptions = [
                ("rank", "position in the sliding-window ranking (1 = most battles)"),
                ("player_name", "player ID"),
                ("battle_count", f"battles started in the last {days} days"),
            ]
            columns = ["rank", "player_name", "battle_count"]
            rows = [[i, name, count] for i, (name, count)
                    in enumerate(self.get_activity_ranking(days), 1)]
        elif kind == "win_rate":
            descriptions = [
                ("player_name", "player ID"),
                ("game_type", "gomoku / xiangqi / all"),
                ("games", "battles played"),
                ("wins", "battles won"),
                ("win_rate", "wins divided by battles played (0-1)"),
            ]
            columns = ["player_name", "game_type", "games", "wins", "win_rate"]
            rows = [[r["player_name"], r["game_type"], r["games"], r["wins"],
                     f"{r['win_rate']:.4f}"] for r in self.get_win_rate_table(game_type)]
        elif kind == "patterns":
            descriptions = [
                ("sequence", "move notations in the frequent pattern"),
                ("support", "number of battles containing the pattern"),
                ("length", "number of moves in the pattern"),
            ]
            columns = ["sequence", "support", "length"]
            rows = [[seq, sup, len(seq.split())]
                    for seq, sup in self.mine_move_patterns(game_type)]
        else:
            raise ValueError("kind must be one of: " + ", ".join(EXPORT_KINDS))

        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write(f"# Battle analysis export: {kind}\n")
            fh.write("# Field descriptions:\n")
            for name, desc in descriptions:
                fh.write(f"# {name}: {desc}\n")
            writer = csv.writer(fh)
            writer.writerow(columns)
            writer.writerows(rows)

        header = "; ".join(f"{name}={desc}" for name, desc in descriptions)
        return {"filePath": file_path, "headerDescription": header,
                "exportTime": time.time()}
