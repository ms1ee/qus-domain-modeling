"""Analytics center: activity ranking, win rates, move heatmap, sequence mining, CSV export.

Sequence mining uses a support-threshold contiguous sequential pattern miner
(GSP/SPMF style): every contiguous subsequence of length 2..3 is counted once
per game, and sequences meeting the minimum support are reported.
"""

import csv
import time
from collections import defaultdict, deque
from datetime import datetime

SECONDS_PER_DAY = 86400
BOARD_SIZE = 15
HEATMAP_SHADES = " .:-=+*#%@"
OPENING_LENGTH = 10
SEQUENCE_LENGTHS = (2, 3)
NOVICE_MAX_BATTLES = 5
INTERMEDIATE_MAX_BATTLES = 20
LEVEL_NOVICE = "novice"
LEVEL_INTERMEDIATE = "intermediate"
LEVEL_ADVANCED = "advanced"


def parse_move_tokens(move_sequence):
    return [token for token in (move_sequence or "").split(";") if token]


def gomoku_label(token):
    row_text, col_text = token.split(",")
    return f"{chr(ord('A') + int(col_text))}{int(row_text) + 1}"


def xiangqi_label(token):
    fr, fc, tr, tc = (int(value) for value in token.split(","))
    return f"{chr(ord('a') + fc)}{fr}-{chr(ord('a') + tc)}{tr}"


def label_for(game_type, token):
    return gomoku_label(token) if game_type == "gomoku" else xiangqi_label(token)


def opponent_level(battle_count):
    if battle_count < NOVICE_MAX_BATTLES:
        return LEVEL_NOVICE
    if battle_count < INTERMEDIATE_MAX_BATTLES:
        return LEVEL_INTERMEDIATE
    return LEVEL_ADVANCED


def _resolve_id(player):
    """Accept either a raw player id or a Player-like object with a player_id attribute."""
    return getattr(player, "player_id", player)


class AnalyticsCenter:
    def __init__(self, db_manager, clock=None):
        self.db = db_manager
        self.clock = clock

    def _now(self):
        # Resolve the time source at call time so that patched clocks are honoured.
        if self.clock is not None:
            return self.clock()
        return time.time()

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _player_games(self, player_id, game_type=None):
        """All recorded battles (any status) in which the player took part."""
        pid = _resolve_id(player_id)
        games = self.db.list_games(game_type=game_type)
        return [g for g in games if pid in (g["player1_id"], g["player2_id"])]

    def _battle_counts(self, game_type=None):
        counts = defaultdict(int)
        for game in self.db.list_games(game_type=game_type):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        return counts

    # ----- activity -----
    def get_activity_ranking(self, days=7):
        """Sliding-window battle frequency ranking (Frequency dimension of RFM).

        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days <= 0:
            return []
        now = self._now()
        window_start = now - days * SECONDS_PER_DAY
        windows = defaultdict(deque)
        games = sorted(self.db.list_games(), key=lambda g: (g["start_time"], g["game_id"]))
        for game in games:
            ts = game["start_time"]
            if ts < window_start:
                continue
            for pid in {game["player1_id"], game["player2_id"]}:
                window = windows[pid]
                window.append(ts)
                while window and window[0] < window_start:
                    window.popleft()
        names = self._player_names()
        ranking = []
        for pid, window in windows.items():
            while window and window[0] < window_start:
                window.popleft()
            if window:
                ranking.append((names.get(pid, f"Player{pid}"), len(window)))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        pid = _resolve_id(player_id)
        games = self._player_games(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        pid = _resolve_id(player_id)
        if period == "weekly":
            fmt = "%G-W%V"
        elif period == "monthly":
            fmt = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")
        buckets = defaultdict(lambda: [0, 0])  # [wins, total]
        for game in self._player_games(pid, game_type):
            key = datetime.fromtimestamp(game["start_time"]).strftime(fmt)
            buckets[key][1] += 1
            if game["winner_id"] == pid:
                buckets[key][0] += 1
        return {key: wins / total for key, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        pid = _resolve_id(player_id)
        counts = self._battle_counts(game_type)
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_games(pid, game_type):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = opponent_level(counts.get(opponent, 0))
            buckets[level][1] += 1
            if game["winner_id"] == pid:
                buckets[level][0] += 1
        return {level: wins / total for level, (wins, total) in buckets.items()}

    # ----- behaviour analysis -----
    def get_move_heatmap(self, game_type="gomoku"):
        """Count how many times each board point was played across all games."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        if game_type != "gomoku":
            return grid
        for game in self.db.list_games(game_type="gomoku"):
            for token in parse_move_tokens(game["move_sequence"]):
                row_text, col_text = token.split(",")
                row, col = int(row_text), int(col_text)
                if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
                    grid[row][col] += 1
        return grid

    def render_heatmap(self, game_type="gomoku"):
        grid = self.get_move_heatmap(game_type)
        max_count = max(max(row) for row in grid)
        lines = [
            "Opening Heatmap (gomoku): every move played across all recorded games",
            "   " + " ".join(chr(ord("A") + c) for c in range(BOARD_SIZE)),
        ]
        levels = len(HEATMAP_SHADES) - 1
        for r in range(BOARD_SIZE):
            cells = []
            for c in range(BOARD_SIZE):
                count = grid[r][c]
                if count == 0 or max_count == 0:
                    idx = 0
                else:
                    idx = 1 + int((count / max_count) * (levels - 1))
                    idx = min(idx, levels)
                cells.append(HEATMAP_SHADES[idx])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        lines.append(f"Legend: ' ' = 0 moves, '@' = most played ({max_count} moves)")
        return "\n".join(lines)

    def mine_frequent_sequences(self, game_type="gomoku", min_support=2, top_k=10,
                                opening_only=True):
        """Return a list of (sequence tuple, support in games) for frequent move patterns."""
        support = defaultdict(int)
        for game in self.db.list_games(game_type=game_type):
            labels = [label_for(game_type, t) for t in parse_move_tokens(game["move_sequence"])]
            if opening_only:
                labels = labels[:OPENING_LENGTH]
            seen = set()
            for length in SEQUENCE_LENGTHS:
                for i in range(len(labels) - length + 1):
                    seen.add(tuple(labels[i:i + length]))
            for seq in seen:
                support[seq] += 1
        frequent = [(seq, count) for seq, count in support.items() if count >= min_support]
        frequent.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return frequent[:top_k]

    # ----- export -----
    def export_csv(self, path, days=7, game_type=None):
        """Export analysis results to CSV with field description headers."""
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# report", "Board game battle data analysis report"])
            writer.writerow(["# generated_at", time.strftime("%Y-%m-%d %H:%M:%S")])
            writer.writerow([])

            writer.writerow(["# section", "Player activity ranking (sliding window)"])
            writer.writerow([f"# fields: player_name = display name; "
                             f"battle_count = battles started in the last {days} days"])
            writer.writerow(["player_name", "battle_count"])
            for name, count in self.get_activity_ranking(days):
                writer.writerow([name, count])
            writer.writerow([])

            writer.writerow(["# section", "Win rate statistics"])
            writer.writerow(["# fields: player_id = profile id; player_name = display name; "
                             "battles = recorded battles; wins = battles won; "
                             "win_rate = wins / battles (0-1)"])
            writer.writerow(["player_id", "player_name", "battles", "wins", "win_rate"])
            names = self._player_names()
            for pid, name in names.items():
                games = self._player_games(pid, game_type)
                wins = sum(1 for g in games if g["winner_id"] == pid)
                writer.writerow([pid, name, len(games), wins,
                                 f"{self.get_win_rate(pid, game_type):.4f}"])
            writer.writerow([])

            writer.writerow(["# section", "Frequent move sequences (gomoku opening)"])
            writer.writerow(["# fields: sequence = moves joined by ' -> '; "
                             "support = number of games containing the sequence"])
            writer.writerow(["sequence", "support"])
            for seq, count in self.mine_frequent_sequences("gomoku"):
                writer.writerow([" -> ".join(seq), count])
            writer.writerow([])

            writer.writerow(["# section", "Opening heatmap (gomoku)"])
            writer.writerow(["# fields: position = board coordinate (letter column, number row); "
                             "move_count = times the point was played"])
            writer.writerow(["position", "move_count"])
            grid = self.get_move_heatmap("gomoku")
            for r in range(BOARD_SIZE):
                for c in range(BOARD_SIZE):
                    if grid[r][c] > 0:
                        writer.writerow([f"{chr(ord('A') + c)}{r + 1}", grid[r][c]])
        return path
