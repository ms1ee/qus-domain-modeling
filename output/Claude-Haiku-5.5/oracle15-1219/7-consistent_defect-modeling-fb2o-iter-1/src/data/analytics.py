"""Data analysis center: activity ranking, win rates, heatmaps, sequence mining, CSV export."""
import bisect
import csv
import os
import time
from collections import Counter, defaultdict
from datetime import datetime

DAY_SECONDS = 86400
HEAT_SCALE = " .:-=+*#%@"
BOARD_LAYOUT = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GAME_TYPE_LIST = ("gomoku", "xiangqi")

_GAME_TYPE_ALIASES = {
    "gomoku": "gomoku", "五子棋": "gomoku",
    "xiangqi": "xiangqi", "chinese chess": "xiangqi", "chinesechess": "xiangqi",
    "象棋": "xiangqi", "中国象棋": "xiangqi",
}


def normalize_game_type(game_type):
    """Map game type names/aliases to 'gomoku' or 'xiangqi' (None stays None)."""
    if game_type is None:
        return None
    key = str(game_type).strip().lower()
    return _GAME_TYPE_ALIASES.get(key, key)


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -------------------------------------------------------
    def _all_games(self, game_type=None):
        games = self.db.list_games()
        game_type = normalize_game_type(game_type)
        if game_type is not None:
            games = [g for g in games if g["game_type"] == game_type]
        return games

    def _finished_games(self, game_type=None):
        return [g for g in self._all_games(game_type) if g["status"] == "finished"]

    def _resolve_player_id(self, identifier):
        """Accept a player ID or a player name; return the stored player ID."""
        text = str(identifier)
        for player in self.db.list_players():
            if player["player_id"] == text:
                return text
        lowered = text.strip().lower()
        for player in self.db.list_players():
            if player["name"].strip().lower() == lowered:
                return player["player_id"]
        return text

    @staticmethod
    def _opponent_levels(games):
        """Skill level derived from number of battles (1..10)."""
        counts = Counter()
        for g in games:
            counts[g["player1_id"]] += 1
            counts[g["player2_id"]] += 1
        return {pid: min(10, 1 + n // 5) for pid, n in counts.items()}

    @staticmethod
    def _period_key(timestamp, period_type):
        dt = datetime.fromtimestamp(timestamp)
        if period_type == "week":
            iso = dt.isocalendar()
            return f"{iso[0]}-W{iso[1]:02d}"
        return f"{dt:%Y-%m}"

    # ----- activity ranking ----------------------------------------------
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window battle frequency ranking.

        Returns [(player name, battle count)] for players with at least one
        battle in the window, sorted by count descending then name ascending.
        The window ends at the later of the current time and the newest battle.
        """
        now = time.time() if now is None else now
        games = self._all_games()
        if games:
            now = max(now, max(g["start_time"] for g in games))
        window_start = now - days * DAY_SECONDS
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        timestamps = defaultdict(list)
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps[pid].append(game["start_time"])
        ranking = []
        for pid, times in timestamps.items():
            times.sort()
            count = len(times) - bisect.bisect_left(times, window_start)
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rate ------------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all finished battles the player took part in (draws count as battles)."""
        pid = self._resolve_player_id(player_id)
        games = [g for g in self._finished_games(game_type)
                 if pid in (g["player1_id"], g["player2_id"])]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_statistics(self, game_type=None, period_type="month"):
        """Win rate grouped by game type, period (week/month) and opponent level."""
        if period_type not in ("week", "month"):
            raise ValueError("period_type must be 'week' or 'month'")
        games = self._finished_games(game_type)
        levels = self._opponent_levels(games)
        aggregate = defaultdict(lambda: [0, 0])
        for game in games:
            period = self._period_key(game["start_time"], period_type)
            sides = ((game["player1_id"], game["player2_id"]),
                     (game["player2_id"], game["player1_id"]))
            for me, opponent in sides:
                key = (game["game_type"], period, levels.get(opponent, 1))
                aggregate[key][0] += 1
                if game["winner_id"] == me:
                    aggregate[key][1] += 1
        results = []
        for (gtype, period, level), (total, wins) in sorted(aggregate.items()):
            results.append({
                "gameType": gtype,
                "periodType": period_type,
                "period": period,
                "opponentLevel": level,
                "games": total,
                "wins": wins,
                "winRate": round(wins / total, 4) if total else 0.0,
            })
        return results

    # ----- opening heatmap -----------------------------------------------
    @staticmethod
    def _destination(game_type, token):
        token = token.upper() if game_type == "gomoku" else token.lower()
        return token if game_type == "gomoku" else token[-2:]

    @staticmethod
    def _cell_to_rc(game_type, cell):
        try:
            if game_type == "gomoku":
                col = ord(cell[0].upper()) - ord("A")
                row = int(cell[1:]) - 1
            else:
                col = ord(cell[0].lower()) - ord("a")
                row = int(cell[1:])
        except (ValueError, IndexError):
            return None
        return row, col

    def get_opening_heatmap(self, game_type):
        """Count every move played per destination cell. Returns {cell: count}."""
        game_type = normalize_game_type(game_type)
        counts = Counter()
        for game in self._all_games(game_type):
            for token in game["move_sequence"].split():
                counts[self._destination(game_type, token)] += 1
        return dict(counts)

    def render_heatmap(self, game_type):
        """ASCII heatmap of move frequency for the given game type."""
        game_type = normalize_game_type(game_type)
        rows, cols = BOARD_LAYOUT[game_type]
        counts = self.get_opening_heatmap(game_type)
        grid = [[0] * cols for _ in range(rows)]
        for cell, value in counts.items():
            rc = self._cell_to_rc(game_type, cell)
            if rc and 0 <= rc[0] < rows and 0 <= rc[1] < cols:
                grid[rc[0]][rc[1]] += value
        max_count = max((max(r) for r in grid), default=0)
        levels = len(HEAT_SCALE) - 2
        if game_type == "gomoku":
            letters = [chr(ord("A") + c) for c in range(cols)]
        else:
            letters = [chr(ord("a") + c) for c in range(cols)]
        lines = ["    " + "".join(f" {ch}" for ch in letters)]
        for r in range(rows):
            label = f"{r + 1:>2}  " if game_type == "gomoku" else f"{r:>2}  "
            cells = []
            for c in range(cols):
                value = grid[r][c]
                if value == 0 or max_count == 0:
                    symbol = HEAT_SCALE[0]
                else:
                    symbol = HEAT_SCALE[1 + min(levels - 1, int(value / max_count * levels))]
                cells.append(f" {symbol}")
            lines.append(label + "".join(cells))
        lines.append(f"Legend: '{HEAT_SCALE[0]}'=0 ... '{HEAT_SCALE[-1]}'=max({max_count})")
        return "\n".join(lines)

    # ----- sequence mining -----------------------------------------------
    def mine_frequent_sequences(self, game_type="gomoku", min_support=2, max_length=3, top_k=20):
        """Level-wise frequent contiguous move-sequence mining (SPMF-style support counting).

        Returns a list of (sequence, support) sorted by support descending.
        """
        support = Counter()
        for game in self._finished_games(game_type):
            tokens = game["move_sequence"].split()
            seen = set()
            for length in range(2, max_length + 1):
                for i in range(len(tokens) - length + 1):
                    seen.add(" ".join(tokens[i:i + length]))
            support.update(seen)
        patterns = [(seq, cnt) for seq, cnt in support.items() if cnt >= min_support]
        patterns.sort(key=lambda item: (-item[1], -len(item[0].split()), item[0]))
        return patterns[:top_k]

    # ----- export --------------------------------------------------------
    def export_csv(self, file_path, game_type=None):
        """Export analysis results to a CSV file with field description headers."""
        game_type = normalize_game_type(game_type)
        types = [game_type] if game_type else list(GAME_TYPE_LIST)
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)

            writer.writerow(["# Section: 7-day activity ranking"])
            writer.writerow(["# Fields: rank=position, player_name=player display name, "
                             "battle_count=battles in the last 7 days"])
            writer.writerow(["rank", "player_name", "battle_count"])
            for index, (name, count) in enumerate(self.get_activity_ranking(7), start=1):
                writer.writerow([index, name, count])
            writer.writerow([])

            writer.writerow(["# Section: win rate statistics (monthly)"])
            writer.writerow(["# Fields: game_type=gomoku|xiangqi, period_type=week|month, "
                             "period=time bucket, opponent_level=1-10 skill tier, "
                             "games=battles, wins=won battles, win_rate=wins/games"])
            writer.writerow(["game_type", "period_type", "period", "opponent_level",
                             "games", "wins", "win_rate"])
            for stat in self.get_win_rate_statistics(game_type, "month"):
                writer.writerow([stat["gameType"], stat["periodType"], stat["period"],
                                 stat["opponentLevel"], stat["games"], stat["wins"],
                                 stat["winRate"]])
            writer.writerow([])

            writer.writerow(["# Section: opening heatmap (move counts per cell)"])
            writer.writerow(["# Fields: game_type=gomoku|xiangqi, cell=destination coordinate, "
                             "count=number of moves landing on the cell"])
            writer.writerow(["game_type", "cell", "count"])
            for gtype in types:
                for cell, count in sorted(self.get_opening_heatmap(gtype).items()):
                    writer.writerow([gtype, cell, count])
            writer.writerow([])

            writer.writerow(["# Section: frequent move sequences"])
            writer.writerow(["# Fields: game_type=gomoku|xiangqi, sequence=contiguous moves, "
                             "support=number of battles containing the sequence"])
            writer.writerow(["game_type", "sequence", "support"])
            for gtype in types:
                for seq, support in self.mine_frequent_sequences(gtype):
                    writer.writerow([gtype, seq, support])
        return {
            "format": "CSV",
            "filePath": os.path.abspath(file_path),
            "includesHeader": True,
        }
