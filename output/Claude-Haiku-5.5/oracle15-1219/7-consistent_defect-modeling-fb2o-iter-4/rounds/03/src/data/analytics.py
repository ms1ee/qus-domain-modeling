"""Data analysis center: activity ranking, win rates, opening heatmap,
frequent move-sequence mining (PrefixSpan style) and CSV export."""

import csv
import math
import time
from collections import defaultdict

from game.gomoku import BOARD_SIZE, COLUMN_LETTERS, parse_coordinate
from game.xiangqi import COL_LETTERS, COLS, ROWS, parse_move_token

DAY_SECONDS = 24 * 60 * 60
RANKING_WINDOW_DAYS = 7
HEATMAP_RAMP = ":-=+*#%@"
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_TYPE_ALIASES = {
    "gomoku": "gomoku",
    "五子棋": "gomoku",
    "xiangqi": "xiangqi",
    "chinese chess": "xiangqi",
    "中国象棋": "xiangqi",
}


def _player_key(value):
    if value is None:
        return None
    if hasattr(value, "player_id"):
        value = value.player_id
    return str(value)


def _normalize_game_type(game_type):
    """Map a user supplied game type (any case, or Chinese name) to 'gomoku'/'xiangqi'."""
    if game_type is None:
        return None
    raw = str(game_type).strip()
    key = raw.lower()
    if key in GAME_TYPE_ALIASES:
        return GAME_TYPE_ALIASES[key]
    if raw in GAME_TYPE_ALIASES:
        return GAME_TYPE_ALIASES[raw]
    raise ValueError(f"unsupported game type: {game_type}")


def _opponent_level(finished_count):
    """Classify an opponent by how many finished battles they have played."""
    if finished_count < 5:
        return "Beginner"
    if finished_count < 20:
        return "Intermediate"
    return "Advanced"


def _prefix_span(sequences, min_count, max_length):
    """Mine frequent sequential patterns (PrefixSpan projection).

    Returns a dict mapping pattern tuples to the number of sequences containing them.
    """
    results = {}

    def mine(prefix, projected):
        if len(prefix) >= max_length:
            return
        candidates = defaultdict(list)
        for seq_index, position in projected:
            sequence = sequences[seq_index]
            first_seen = {}
            for j in range(position, len(sequence)):
                item = sequence[j]
                if item not in first_seen:
                    first_seen[item] = j + 1
            for item, next_position in first_seen.items():
                candidates[item].append((seq_index, next_position))
        for item, projection in candidates.items():
            if len(projection) < min_count:
                continue
            pattern = prefix + (item,)
            results[pattern] = len(projection)
            mine(pattern, projection)

    mine((), [(index, 0) for index in range(len(sequences))])
    return results


class AnalyticsCenter:
    """Read-only analysis over stored battle data."""

    def __init__(self, db_manager, now_func=None):
        self.db_manager = db_manager
        self.now_func = now_func or time.time

    def _player_name(self, player_id):
        row = self.db_manager.get_player(player_id)
        return row["name"] if row else str(player_id)

    def _resolve_player_id(self, player_ref):
        """Accept a player ID; if unknown, accept a unique registered player name."""
        pid = _player_key(player_ref)
        if self.db_manager.get_player(pid) is not None:
            return pid
        matches = [row["player_id"] for row in self.db_manager.list_players()
                   if row["name"] == str(player_ref)]
        if len(matches) == 1:
            return matches[0]
        return pid

    def _token_cell(self, game_type, token):
        """Map a move token to the (row, col) cell it targets."""
        if game_type == "gomoku":
            return parse_coordinate(token)
        parsed = parse_move_token(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    def get_activity_ranking(self, days=RANKING_WINDOW_DAYS):
        """Sliding-window battle frequency ranking.

        Counts battles whose start time falls inside the window
        [now - days, now] for every registered player (players with no
        battles in the window are included with count 0), sorted by count
        (descending), ties broken by player name.
        Returns list of (player name, battle count).
        """
        if days <= 0:
            raise ValueError("days must be positive")
        window_start = self.now_func() - days * DAY_SECONDS
        counts = defaultdict(int)
        names = {}
        for row in self.db_manager.list_players():
            counts[row["player_id"]] += 0
            names[row["player_id"]] = row["name"]
        for game in self.db_manager.list_games(since=window_start):
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        ranking = []
        for pid, count in counts.items():
            name = names.get(pid) or self._player_name(pid)
            ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    def get_win_rate(self, player_id, game_type=None):
        """Wins divided by all battles the player took part in (0.0 when no battles)."""
        pid = self._resolve_player_id(player_id)
        gt = _normalize_game_type(game_type)
        total = 0
        wins = 0
        for game in self.db_manager.list_games(game_type=gt):
            if pid not in (game["player1_id"], game["player2_id"]):
                continue
            total += 1
            if game["winner_id"] == pid:
                wins += 1
        return wins / total if total else 0.0

    def get_win_rate_statistics(self, game_type=None, period="weekly"):
        """Win rate per player, game type, period and opponent level."""
        if period == "weekly":
            time_format = "%G-W%V"
        elif period == "monthly":
            time_format = "%Y-%m"
        else:
            raise ValueError("period must be 'weekly' or 'monthly'")

        gt = _normalize_game_type(game_type)
        finished = self.db_manager.list_games(game_type=gt, status="finished")
        battle_counts = defaultdict(int)
        for game in finished:
            battle_counts[game["player1_id"]] += 1
            battle_counts[game["player2_id"]] += 1

        groups = defaultdict(lambda: [0, 0])  # key -> [wins, total]
        for game in finished:
            stamp = game["end_time"] or game["start_time"]
            period_key = time.strftime(time_format, time.localtime(stamp))
            pairs = (
                (game["player1_id"], game["player2_id"]),
                (game["player2_id"], game["player1_id"]),
            )
            for me, opponent in pairs:
                level = _opponent_level(battle_counts[opponent])
                key = (me, game["game_type"], period_key, level)
                groups[key][1] += 1
                if game["winner_id"] == me:
                    groups[key][0] += 1

        results = []
        for key in sorted(groups):
            wins, total = groups[key]
            results.append(
                {
                    "playerId": key[0],
                    "gameType": key[1],
                    "period": key[2],
                    "opponentLevel": key[3],
                    "winRate": round(wins / total, 4) if total else 0.0,
                    "sampleSize": total,
                }
            )
        return results

    def get_opening_heatmap(self, game_type):
        """Count every move played in all battles of the given game type."""
        gt = _normalize_game_type(game_type)
        if gt == "gomoku":
            rows = cols = BOARD_SIZE
        else:
            rows, cols = ROWS, COLS
        matrix = [[0] * cols for _ in range(rows)]
        for game in self.db_manager.list_games(game_type=gt):
            for token in game["move_sequence"].split():
                cell = self._token_cell(gt, token)
                if cell is None:
                    continue
                row, col = cell
                if 0 <= row < rows and 0 <= col < cols:
                    matrix[row][col] += 1
        return {
            "gameType": gt,
            "generatedAt": self.now_func(),
            "rows": rows,
            "columns": cols,
            "matrix": matrix,
        }

    def render_heatmap(self, heatmap):
        """Render the heatmap as ASCII art."""
        game_type = heatmap["gameType"]
        matrix = heatmap["matrix"]
        letters = COLUMN_LETTERS if game_type == "gomoku" else COL_LETTERS
        cols = heatmap["columns"]
        peak = max((max(line) for line in matrix), default=0)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(heatmap["generatedAt"]))
        lines = [f"Opening Heatmap - {GAME_NAMES.get(game_type, game_type)} ({stamp})"]
        lines.append("    " + "".join(f"{letter} " for letter in letters[:cols]).rstrip())
        for row_index, line in enumerate(matrix):
            label = row_index + 1 if game_type == "gomoku" else row_index
            cells = []
            for value in line:
                if value == 0:
                    cells.append(". ")
                else:
                    level = (value * (len(HEATMAP_RAMP) - 1) + peak - 1) // peak
                    cells.append(HEATMAP_RAMP[min(level, len(HEATMAP_RAMP) - 1)] + " ")
            lines.append(f"{label:>3} " + "".join(cells).rstrip())
        lines.append(f"Legend: '.' = 0 moves, '{HEATMAP_RAMP}' = increasing count (peak {peak})")
        return "\n".join(lines)

    def mine_opening_patterns(self, game_type, min_support=0.2, max_length=3,
                              opening_moves=12, top_k=20):
        """Mine frequent move sequences in openings (SPMF-style sequential pattern mining)."""
        gt = _normalize_game_type(game_type)
        games = self.db_manager.list_games(game_type=gt)
        sequences = [game["move_sequence"].split()[:opening_moves] for game in games]
        sequences = [seq for seq in sequences if seq]
        total = len(sequences)
        if total == 0:
            return []
        min_count = max(1, math.ceil(min_support * total))
        found = _prefix_span(sequences, min_count, max_length)
        results = [
            {
                "sequence": " ".join(pattern),
                "frequency": count,
                "support": round(count / total, 4),
            }
            for pattern, count in found.items()
            if len(pattern) >= 2
        ]
        results.sort(key=lambda r: (-r["frequency"], -len(r["sequence"].split()), r["sequence"]))
        return results[:top_k]

    def export_csv(self, file_path, game_type=None, days=RANKING_WINDOW_DAYS):
        """Export all analysis results to a CSV file with field description headers."""
        gt_filter = _normalize_game_type(game_type)
        types = [gt_filter] if gt_filter else ["gomoku", "xiangqi"]
        sections = []

        ranking = self.get_activity_ranking(days)
        sections.append((
            "ActivityRanking",
            [
                ("player_name", "Display name of the player"),
                ("battle_count", f"Battles started in the last {days} days (sliding window)"),
            ],
            ["player_name", "battle_count"],
            [[name, count] for name, count in ranking],
        ))

        win_rows = []
        for row in self.db_manager.list_players():
            for gt in types:
                win_rows.append([
                    row["player_id"], row["name"], gt,
                    round(self.get_win_rate(row["player_id"], gt), 4),
                ])
        sections.append((
            "WinRate",
            [
                ("player_id", "Unique player identifier"),
                ("player_name", "Display name of the player"),
                ("game_type", "gomoku or xiangqi"),
                ("win_rate", "Wins divided by battles played (0-1)"),
            ],
            ["player_id", "player_name", "game_type", "win_rate"],
            win_rows,
        ))

        stat_rows = []
        for gt in types:
            for period in ("weekly", "monthly"):
                for stat in self.get_win_rate_statistics(gt, period):
                    stat_rows.append([
                        stat["playerId"], stat["gameType"], stat["period"],
                        stat["opponentLevel"], stat["winRate"], stat["sampleSize"],
                    ])
        sections.append((
            "WinRateStatistics",
            [
                ("player_id", "Unique player identifier"),
                ("game_type", "gomoku or xiangqi"),
                ("period", "ISO week (weekly) or year-month (monthly)"),
                ("opponent_level", "Opponent level by finished battle count"),
                ("win_rate", "Win rate within the group (0-1)"),
                ("sample_size", "Number of battles in the group"),
            ],
            ["player_id", "game_type", "period", "opponent_level", "win_rate", "sample_size"],
            stat_rows,
        ))

        pattern_rows = []
        for gt in types:
            for pattern in self.mine_opening_patterns(gt):
                pattern_rows.append([
                    gt, pattern["sequence"], pattern["frequency"], pattern["support"],
                ])
        sections.append((
            "FrequentMoveSequences",
            [
                ("game_type", "gomoku or xiangqi"),
                ("sequence", "Ordered moves found in openings (space separated)"),
                ("frequency", "Number of battles containing the sequence"),
                ("support", "Frequency divided by number of battles"),
            ],
            ["game_type", "sequence", "frequency", "support"],
            pattern_rows,
        ))

        heat_rows = []
        for gt in types:
            heatmap = self.get_opening_heatmap(gt)
            letters = COLUMN_LETTERS if gt == "gomoku" else COL_LETTERS
            for r, line in enumerate(heatmap["matrix"]):
                for c, value in enumerate(line):
                    if value == 0:
                        continue
                    label = r + 1 if gt == "gomoku" else r
                    heat_rows.append([gt, label, letters[c], value])
        sections.append((
            "OpeningHeatmap",
            [
                ("game_type", "gomoku or xiangqi"),
                ("row", "Row label (gomoku 1-15 from top; xiangqi 0-9 from top)"),
                ("column", "Column letter"),
                ("move_count", "Number of moves played on this cell"),
            ],
            ["game_type", "row", "column", "move_count"],
            heat_rows,
        ))

        with open(file_path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["# Board Game Battle Data Analysis Export"])
            writer.writerow(["# Generated at",
                             time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.now_func()))])
            for title, fields, header, rows in sections:
                writer.writerow([])
                writer.writerow([f"# Section: {title}"])
                writer.writerow(["# Field", "Description"])
                for name, description in fields:
                    writer.writerow([f"# {name}", description])
                writer.writerow(header)
                writer.writerows(rows)
        return file_path
