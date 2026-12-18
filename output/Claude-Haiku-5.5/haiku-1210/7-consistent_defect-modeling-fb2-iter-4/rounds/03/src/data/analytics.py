"""Player activity, win-rate, sequence pattern, heatmap analytics and CSV export."""
from __future__ import annotations

import csv
import os
import time
from collections import Counter, defaultdict, deque
from datetime import datetime
from math import ceil

DAY_SECONDS = 86400
BOARD_SIZE = 15
COLUMN_LABELS = "ABCDEFGHIJKLMNO"
HEAT_LEVELS = "123456789"

GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "chinesechess": "xiangqi",
    "中国象棋": "xiangqi",
    "象棋": "xiangqi",
}


def _normalize_game_type(game_type):
    if game_type is None:
        return None
    key = str(game_type).strip().lower()
    return GAME_TYPE_ALIASES.get(key, GAME_TYPE_ALIASES.get(str(game_type).strip(), key))


def _parse_gomoku_token(token):
    text = token.strip().upper()
    if len(text) < 2 or text[0] not in COLUMN_LABELS:
        return None
    try:
        number = int(text[1:])
    except ValueError:
        return None
    row = number - 1
    col = COLUMN_LABELS.index(text[0])
    if not (0 <= row < BOARD_SIZE):
        return None
    return row, col


def _split_moves(sequence):
    return [token for token in (sequence or "").split(";") if token]


def _opponent_level(finished_games):
    if finished_games < 5:
        return "novice"
    if finished_games < 20:
        return "intermediate"
    return "expert"


def _shade(value, max_value):
    if value <= 0 or max_value <= 0:
        return "."
    level = max(1, ceil(value * len(HEAT_LEVELS) / max_value))
    return HEAT_LEVELS[min(level, len(HEAT_LEVELS)) - 1]


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.fetch_all("SELECT player_id, name FROM players")}

    def _resolve_player_id(self, player):
        """Accept a Player object, a player_id, or a player name."""
        if player is None:
            return None
        if hasattr(player, "player_id"):
            return str(player.player_id)
        text = str(player)
        if self.db.get_player(text) is not None:
            return text
        for pid, name in self._player_names().items():
            if name == text:
                return pid
        return text

    def _games(self, game_type=None, finished_only=False):
        sql = "SELECT * FROM games WHERE 1 = 1"
        params = []
        if finished_only:
            sql += " AND status = 'finished'"
        normalized = _normalize_game_type(game_type)
        if normalized:
            sql += " AND game_type = ?"
            params.append(normalized)
        sql += " ORDER BY start_time, game_id"
        return self.db.fetch_all(sql, params)

    def _finished_counts(self):
        counts = Counter()
        for game in self._games(finished_only=True):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        return counts

    @staticmethod
    def _period_label(timestamp, period_type):
        moment = datetime.fromtimestamp(timestamp)
        if period_type == "weekly":
            iso_year, iso_week, _ = moment.isocalendar()
            return f"{iso_year}-W{iso_week:02d}"
        if period_type == "monthly":
            return moment.strftime("%Y-%m")
        raise ValueError("period_type must be 'weekly' or 'monthly'")

    # ----- activity ranking (sliding window) -----
    def get_activity_ranking(self, days=7, now=None):
        """Return [(player name, battle count)] for every registered player within the
        sliding window, sorted by battle count (descending) then name."""
        now = time.time() if now is None else now
        window = days * DAY_SECONDS
        names = self._player_names()
        windows = defaultdict(deque)
        games = self.db.fetch_all(
            "SELECT player1_id, player2_id, start_time FROM games WHERE start_time <= ? "
            "ORDER BY start_time, game_id",
            (now,),
        )
        for game in games:
            ts = game["start_time"]
            for pid in (game["player1_id"], game["player2_id"]):
                dq = windows[pid]
                dq.append(ts)
                while dq and dq[0] < ts - window:
                    dq.popleft()
        ranking = []
        for pid in set(names) | set(windows):
            dq = windows.get(pid, deque())
            count = sum(1 for ts in dq if ts >= now - window)
            ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rate -----
    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by finished battles the player took part in (optionally filtered by game type)."""
        pid = self._resolve_player_id(player_id)
        total = 0
        wins = 0
        for game in self._games(game_type, finished_only=True):
            if pid in (game["player1_id"], game["player2_id"]):
                total += 1
                if game["winner_id"] == pid:
                    wins += 1
        return wins / total if total else 0.0

    def win_rate_statistics(self, period_type="monthly", game_type=None):
        """Win rate grouped by player, game type, time period and opponent level."""
        names = self._player_names()
        finished = self._finished_counts()
        aggregate = defaultdict(lambda: [0, 0])
        for game in self._games(game_type, finished_only=True):
            period = self._period_label(game["start_time"], period_type)
            pairs = ((game["player1_id"], game["player2_id"]), (game["player2_id"], game["player1_id"]))
            for me, opponent in pairs:
                level = _opponent_level(finished.get(opponent, 0))
                key = (me, game["game_type"], period, level)
                aggregate[key][1] += 1
                if game["winner_id"] == me:
                    aggregate[key][0] += 1
        rows = []
        for (me, gtype, period, level), (wins, total) in sorted(aggregate.items()):
            rows.append({
                "player_id": me,
                "player_name": names.get(me, me),
                "game_type": gtype,
                "period_type": period_type,
                "period": period,
                "opponent_level": level,
                "wins": wins,
                "games": total,
                "win_rate": round(wins / total, 4) if total else 0.0,
            })
        return rows

    # ----- sequence pattern mining (PrefixSpan style) -----
    @staticmethod
    def _prefixspan(sequences, min_count, max_length):
        results = []

        def project(projection, item):
            new_projection = []
            for idx, pos in projection:
                seq = sequences[idx]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projection.append((idx, j + 1))
                        break
            return new_projection

        def grow(prefix, projection):
            if len(prefix) >= max_length:
                return
            counts = Counter()
            for idx, pos in projection:
                counts.update(set(sequences[idx][pos:]))
            for item in sorted(counts):
                count = counts[item]
                if count >= min_count:
                    new_prefix = prefix + (item,)
                    results.append((new_prefix, count))
                    grow(new_prefix, project(projection, item))

        grow((), [(i, 0) for i in range(len(sequences))])
        return results

    def mine_sequence_patterns(self, min_support=0.3, max_length=3, opening_length=10, game_type="gomoku"):
        """Find frequent move sequences across the opening phase of finished games."""
        sequences = []
        for game in self._games(game_type, finished_only=True):
            sequences.append(_split_moves(game["move_sequence"])[:opening_length])
        total = len(sequences)
        if total == 0:
            return []
        min_count = max(1, ceil(min_support * total))
        found = self._prefixspan(sequences, min_count, max_length)
        patterns = []
        for pattern, count in found:
            if len(pattern) < 2:
                continue
            patterns.append({
                "pattern_id": "",
                "move_sequence": " -> ".join(pattern),
                "frequency": count,
                "support": round(count / total, 4),
            })
        patterns.sort(key=lambda p: (-p["frequency"], -len(p["move_sequence"]), p["move_sequence"]))
        for index, pattern in enumerate(patterns, 1):
            pattern["pattern_id"] = f"SP{index:03d}"
        return patterns

    # ----- opening heatmap -----
    def build_opening_heatmap(self):
        """Count how many times each gomoku intersection was played across finished games."""
        counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self._games("gomoku", finished_only=True):
            for token in _split_moves(game["move_sequence"]):
                position = _parse_gomoku_token(token)
                if position is not None:
                    row, col = position
                    counts[row][col] += 1
        return counts

    @staticmethod
    def render_heatmap(counts):
        size = len(counts)
        max_value = max((max(row) for row in counts), default=0)
        lines = ["Opening Heatmap (count of every move played; '.' = 0, 1-9 = intensity)"]
        lines.append("   " + "".join(f"{ch} " for ch in COLUMN_LABELS[:size]))
        for r in range(size):
            cells = "".join(f"{_shade(counts[r][c], max_value)} " for c in range(size))
            lines.append(f"{r + 1:>2} " + cells)
        lines.append(f"Max count in one intersection: {max_value}")
        return "\n".join(lines)

    # ----- export -----
    def export_csv(self, file_path, days=7):
        folder = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(folder, exist_ok=True)
        ranking = self.get_activity_ranking(days)
        win_rates = self.win_rate_statistics("monthly")
        patterns = self.mine_sequence_patterns()
        heatmap = self.build_opening_heatmap()
        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            handle.write("# Section 1: player activity ranking (sliding window)\n")
            handle.write(f"# Fields: rank=position; player_name=display name; "
                         f"window_days={days} (window length); battle_count=battles inside the window\n")
            writer.writerow(["rank", "player_name", "window_days", "battle_count"])
            for rank, (name, count) in enumerate(ranking, 1):
                writer.writerow([rank, name, days, count])
            writer.writerow([])

            handle.write("# Section 2: win rate statistics\n")
            handle.write("# Fields: player_name=display name; game_type=gomoku|xiangqi; period_type=weekly|monthly; "
                         "period=time bucket; opponent_level=novice|intermediate|expert; "
                         "wins=won games; games=finished games; win_rate=wins/games\n")
            writer.writerow(["player_name", "game_type", "period_type", "period",
                             "opponent_level", "wins", "games", "win_rate"])
            for row in win_rates:
                writer.writerow([row["player_name"], row["game_type"], row["period_type"], row["period"],
                                 row["opponent_level"], row["wins"], row["games"], row["win_rate"]])
            writer.writerow([])

            handle.write("# Section 3: frequent move sequences (opening phase)\n")
            handle.write("# Fields: pattern_id=identifier; move_sequence=ordered moves; "
                         "frequency=games containing the pattern; support=frequency/games\n")
            writer.writerow(["pattern_id", "move_sequence", "frequency", "support"])
            for pattern in patterns:
                writer.writerow([pattern["pattern_id"], pattern["move_sequence"],
                                 pattern["frequency"], pattern["support"]])
            writer.writerow([])

            handle.write("# Section 4: opening heatmap (gomoku, non-zero cells)\n")
            handle.write("# Fields: coordinate=board position (column letter + row number); "
                         "play_count=number of times played in all finished games\n")
            writer.writerow(["coordinate", "play_count"])
            for r, row in enumerate(heatmap):
                for c, value in enumerate(row):
                    if value:
                        writer.writerow([f"{COLUMN_LABELS[c]}{r + 1}", value])
        return file_path
