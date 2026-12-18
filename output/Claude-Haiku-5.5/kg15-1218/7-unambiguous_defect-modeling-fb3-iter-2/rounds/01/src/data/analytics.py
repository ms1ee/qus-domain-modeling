"""Battle data analytics: activity ranking, win rates, sequence mining, heatmaps and CSV export."""

import csv
import re
import time
from datetime import datetime

SECONDS_PER_DAY = 86400
OPENING_MOVE_LIMIT = 6
HEAT_SCALE = ":-=+*#%@"
BOARD_SIZES = {"gomoku": (15, 15), "xiangqi": (10, 9)}
_GOMOKU_CELL = re.compile(r"^([A-O])(\d{1,2})$")
_XIANGQI_MOVE = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def _period_label(timestamp, period):
    moment = datetime.fromtimestamp(float(timestamp))
    if period == "weekly":
        year, week, _ = moment.isocalendar()
        return "%d-W%02d" % (year, week)
    if period == "monthly":
        return "%d-%02d" % (moment.year, moment.month)
    raise ValueError("period must be 'weekly' or 'monthly'")


def _opponent_level(rate):
    if rate is None:
        return "unrated"
    if rate >= 0.6:
        return "high"
    if rate >= 0.4:
        return "medium"
    return "low"


def _notation_cell(game_type, notation):
    """Return (row, col) of the cell a notation places/lands on, or None."""
    if game_type == "gomoku":
        match = _GOMOKU_CELL.match(str(notation).upper())
        if not match:
            return None
        row = int(match.group(2)) - 1
        col = ord(match.group(1)) - ord("A")
        rows, cols = BOARD_SIZES["gomoku"]
    elif game_type == "xiangqi":
        match = _XIANGQI_MOVE.match(str(notation).lower())
        if not match:
            return None
        row = int(match.group(4))
        col = ord(match.group(3)) - ord("a")
        rows, cols = BOARD_SIZES["xiangqi"]
    else:
        return None
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def _heat_char(count, peak):
    if count <= 0 or peak <= 0:
        return "."
    level = min(len(HEAT_SCALE) - 1, (count * len(HEAT_SCALE)) // peak)
    return HEAT_SCALE[level]


class AnalyticsCenter:
    """Computes statistics over the stored battle data."""

    def __init__(self, db_manager):
        self.db_manager = db_manager
        self.last_run_time = None

    def _mark_run(self):
        self.last_run_time = time.time()

    def _finished_games(self, game_type=None):
        return [
            game
            for game in self.db_manager.list_games()
            if game["status"] == "finished" and (game_type is None or game["game_type"] == game_type)
        ]

    # ----- player activity ---------------------------------------------
    def get_activity_ranking(self, days, now=None):
        """Sliding-window battle frequency ranking: list of (player name, battle count)."""
        days = int(days)
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else float(now)
        window_start = now - days * SECONDS_PER_DAY
        counts = {}
        for game in self.db_manager.list_games():
            started = game["start_time"]
            if started < window_start or started > now:
                continue
            for player_id in (game["player1_id"], game["player2_id"]):
                counts[player_id] = counts.get(player_id, 0) + 1
        ranking = [
            (self.db_manager.player_name(player_id), count)
            for player_id, count in counts.items()
        ]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        self._mark_run()
        return ranking

    # ----- win rates ---------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        total = 0
        wins = 0
        for game in self._finished_games(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            total += 1
            if game["winner_id"] == player_id:
                wins += 1
        self._mark_run()
        return wins / total if total else 0.0

    def get_win_rate_statistics(self, period="weekly", game_type=None):
        """Win rate grouped by game type, period and opponent level."""
        if period not in ("weekly", "monthly"):
            raise ValueError("period must be 'weekly' or 'monthly'")
        games = self._finished_games(game_type)
        overall = {}
        for game in games:
            for player_id in (game["player1_id"], game["player2_id"]):
                entry = overall.setdefault(player_id, [0, 0])
                entry[1] += 1
                if game["winner_id"] == player_id:
                    entry[0] += 1

        def rate_of(player_id):
            wins, total = overall.get(player_id, [0, 0])
            return wins / total if total else None

        groups = {}
        for game in games:
            label = _period_label(game["start_time"], period)
            for player_id, opponent_id in (
                (game["player1_id"], game["player2_id"]),
                (game["player2_id"], game["player1_id"]),
            ):
                level = _opponent_level(rate_of(opponent_id))
                key = (game["game_type"], label, level)
                entry = groups.setdefault(key, [0, 0])
                entry[1] += 1
                if game["winner_id"] == player_id:
                    entry[0] += 1
        results = []
        for key in sorted(groups):
            wins, total = groups[key]
            results.append(
                {
                    "game_type": key[0],
                    "period": key[1],
                    "opponent_level": key[2],
                    "games": total,
                    "win_rate": round(wins / total, 4) if total else 0.0,
                }
            )
        self._mark_run()
        return results

    # ----- sequence mining ---------------------------------------------
    def _opening_sequences(self, game_type=None):
        move_map = self.db_manager.get_all_moves()
        sequences = []
        for game in self.db_manager.list_games():
            if game_type and game["game_type"] != game_type:
                continue
            notations = move_map.get(game["game_id"], [])
            if notations:
                sequences.append((game["game_type"], notations[:OPENING_MOVE_LIMIT]))
        return sequences

    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        """PrefixSpan-style sequential pattern mining. Returns list of (pattern tuple, support)."""
        results = []

        def mine(prefix, projected):
            if len(prefix) >= max_length:
                return
            candidates = {}
            for seq_index, pos in projected:
                seq = sequences[seq_index]
                first_positions = {}
                for j in range(pos, len(seq)):
                    first_positions.setdefault(seq[j], j)
                for item, j in first_positions.items():
                    candidates.setdefault(item, []).append((seq_index, j + 1))
            for item in sorted(candidates):
                projection = candidates[item]
                support = len(projection)
                if support < min_support:
                    continue
                pattern = prefix + (item,)
                results.append((pattern, support))
                mine(pattern, projection)

        mine((), [(index, 0) for index in range(len(sequences))])
        return results

    def get_sequence_patterns(self, game_type=None, min_support=2, max_length=3, top_k=20):
        """Frequent opening move sequences. Returns list of dicts."""
        types = [game_type] if game_type else list(BOARD_SIZES)
        results = []
        for current_type in types:
            notation_lists = [notations for _, notations in self._opening_sequences(current_type)]
            if not notation_lists:
                continue
            for pattern, support in self._prefixspan(notation_lists, min_support, max_length):
                results.append(
                    {
                        "game_type": current_type,
                        "sequence": " > ".join(pattern),
                        "support": support,
                    }
                )
        results.sort(key=lambda item: (-item["support"], -len(item["sequence"]), item["game_type"], item["sequence"]))
        self._mark_run()
        return results[:top_k]

    # ----- heatmap -----------------------------------------------------
    def generate_opening_heatmap(self, game_type="gomoku"):
        if game_type not in BOARD_SIZES:
            raise ValueError("unsupported game type: %s" % game_type)
        rows, cols = BOARD_SIZES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for _, notations in self._opening_sequences(game_type):
            for notation in notations:
                cell = _notation_cell(game_type, notation)
                if cell is not None:
                    counts[cell[0]][cell[1]] += 1
        peak = max(max(row) for row in counts)
        if game_type == "gomoku":
            title = "五子棋开局热力图（前%d手落点统计）" % OPENING_MOVE_LIMIT
            letters = [chr(ord("A") + c) for c in range(cols)]
            row_order = list(range(rows - 1, -1, -1))
        else:
            title = "中国象棋开局热力图（前%d手落点统计）" % OPENING_MOVE_LIMIT
            letters = [chr(ord("a") + c) for c in range(cols)]
            row_order = list(range(rows))
        lines = [title, "   " + "".join(letter + " " for letter in letters)]
        for r in row_order:
            label = "%2d " % (r + 1) if game_type == "gomoku" else "%2d " % r
            cells = "".join(_heat_char(counts[r][c], peak) + " " for c in range(cols))
            lines.append(label + cells.rstrip())
        lines.append("图例: '.'=无落点, ':-=+*#%@' 由低到高表示热度, 最高频=@")
        self._mark_run()
        return "\n".join(lines)

    # ----- CSV export --------------------------------------------------
    def export_csv(self, file_path, title, headers, rows, descriptions):
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            handle.write("# %s\n" % title)
            handle.write("# exported_at=%s\n" % datetime.now().isoformat(timespec="seconds"))
            for name in headers:
                handle.write("# field %s: %s\n" % (name, descriptions.get(name, "")))
            writer = csv.writer(handle)
            writer.writerow(headers)
            for row in rows:
                writer.writerow(row)
        exported_at = time.time()
        self._mark_run()
        return {"file_path": file_path, "includes_header": True, "exported_at": exported_at}

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        headers = ["rank", "player_name", "battle_count"]
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        descriptions = {
            "rank": "ranking position (1 = most battles)",
            "player_name": "player display name",
            "battle_count": "number of battles in the sliding window of %d days" % days,
        }
        return self.export_csv(file_path, "7-day battle frequency ranking", headers, rows, descriptions)

    def export_win_rates(self, file_path, period="weekly", game_type=None):
        stats = self.get_win_rate_statistics(period, game_type)
        headers = ["game_type", "period", "opponent_level", "games", "win_rate"]
        rows = [
            (item["game_type"], item["period"], item["opponent_level"], item["games"], item["win_rate"])
            for item in stats
        ]
        descriptions = {
            "game_type": "game type (gomoku / xiangqi)",
            "period": "time period label (ISO week or year-month)",
            "opponent_level": "opponent level bucket by overall win rate (high/medium/low/unrated)",
            "games": "number of player-games in this group",
            "win_rate": "wins divided by games, 0-1",
        }
        return self.export_csv(file_path, "Win rate statistics", headers, rows, descriptions)

    def export_sequence_patterns(self, file_path, game_type=None):
        patterns = self.get_sequence_patterns(game_type, top_k=1000)
        headers = ["game_type", "sequence", "support"]
        rows = [(item["game_type"], item["sequence"], item["support"]) for item in patterns]
        descriptions = {
            "game_type": "game type of the opening",
            "sequence": "frequent opening move sequence joined by ' > '",
            "support": "number of games containing this sequence",
        }
        return self.export_csv(file_path, "Opening sequence patterns", headers, rows, descriptions)
