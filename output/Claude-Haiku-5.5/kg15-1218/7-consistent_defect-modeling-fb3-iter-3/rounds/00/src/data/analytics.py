"""Data analysis center: activity ranking, win rates, opening heatmap,
frequent move-sequence mining and CSV export."""
import collections
import csv
import itertools
import time

from game.gomoku import BOARD_SIZE, parse_gomoku_coordinate

SECONDS_PER_DAY = 24 * 60 * 60
REPORT_TYPES = ("activity", "winrate", "heatmap", "patterns")
HEATMAP_SHADES = " .:-=+*#%@"


def opponent_level(finished_game_count):
    """Opponent level bucket based on how many finished battles the opponent has played."""
    if finished_game_count < 5:
        return "novice"
    if finished_game_count < 20:
        return "intermediate"
    return "expert"


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db_manager = db_manager

    def _player_name(self, player_id):
        name = self.db_manager.get_player_name(player_id)
        return name if name is not None else str(player_id)

    # ---------------- activity ranking ----------------
    def get_activity_ranking(self, days=7, now=None):
        """Battle frequency ranking within the last `days` days using a sliding window.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        span = days * SECONDS_PER_DAY
        games = sorted(
            (g for g in self.db_manager.get_all_games() if g["start_time"] <= now),
            key=lambda g: g["start_time"],
        )
        window = collections.deque()
        counts = collections.Counter()

        def slide(boundary):
            # Expire battles that fell out of the window ending at the boundary's right edge.
            while window and window[0]["start_time"] < boundary:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1

        for game in games:
            slide(game["start_time"] - span)
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        slide(now - span)

        ranking = [(self._player_name(pid), n) for pid, n in counts.items() if n > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ---------------- win rates ----------------
    def get_win_rate(self, player_id, game_type=None):
        pid = str(player_id)
        games = [
            g for g in self.db_manager.get_finished_games(game_type)
            if pid in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    @staticmethod
    def _period_key(timestamp, period_type):
        if period_type == "weekly":
            return time.strftime("%G-W%V", time.localtime(timestamp))
        return time.strftime("%Y-%m", time.localtime(timestamp))

    def get_win_rate_statistics(self, game_type=None, period_type="weekly", player_id=None):
        """Win rate grouped by game type, weekly/monthly period and opponent level."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        games = self.db_manager.get_finished_games(game_type)
        finished_counts = collections.Counter()
        for g in games:
            finished_counts[g["player1_id"]] += 1
            finished_counts[g["player2_id"]] += 1

        groups = collections.defaultdict(lambda: [0, 0])
        for g in games:
            for pid, opp in ((g["player1_id"], g["player2_id"]),
                             (g["player2_id"], g["player1_id"])):
                if player_id is not None and str(player_id) != pid:
                    continue
                period = self._period_key(g["start_time"], period_type)
                level = opponent_level(finished_counts[opp])
                key = (g["game_type"], period, level)
                groups[key][1] += 1
                if g["winner_id"] == pid:
                    groups[key][0] += 1

        stats = []
        for (gt, period, level) in sorted(groups):
            wins, total = groups[(gt, period, level)]
            stats.append({
                "gameType": gt,
                "periodType": period_type,
                "period": period,
                "opponentLevel": level,
                "wins": wins,
                "totalGames": total,
                "winRate": round(wins / total, 4) if total else 0.0,
            })
        return stats

    # ---------------- opening heatmap ----------------
    def get_opening_heatmap(self, game_type="gomoku", max_moves=None):
        """Count how often each board cell was played across all recorded games."""
        if game_type != "gomoku":
            raise ValueError("opening heatmap is only available for gomoku")
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for game in self.db_manager.get_all_games():
            if game["game_type"] != game_type:
                continue
            tokens = (game["move_sequence"] or "").split()
            if max_moves is not None:
                tokens = tokens[:max_moves]
            for token in tokens:
                pos = parse_gomoku_coordinate(token)
                if pos is not None:
                    grid[pos[0]][pos[1]] += 1
        return {"gameType": game_type, "generatedAt": time.time(), "grid": grid}

    @staticmethod
    def render_heatmap(grid):
        """Render a heatmap grid as ASCII art using shading characters."""
        size = len(grid)
        max_count = max(max(row) for row in grid) or 1
        lines = ["    " + "".join(f"{chr(65 + c)} " for c in range(size))]
        for r in range(size):
            chars = []
            for value in grid[r]:
                if value == 0:
                    shade = " "
                else:
                    idx = 1 + int((value / max_count) * (len(HEATMAP_SHADES) - 2))
                    shade = HEATMAP_SHADES[min(idx, len(HEATMAP_SHADES) - 1)]
                chars.append(shade * 2)
            lines.append(f"{r + 1:>2}  " + "".join(ch[0] + " " for ch in chars))
        lines.append(f"Legend: ' '=0  '.'=low  '@'=max ({max_count} plays)")
        return "\n".join(lines)

    # ---------------- sequence pattern mining ----------------
    def mine_frequent_sequences(self, game_type="gomoku", lengths=(2, 3),
                                min_support=2, top_k=10, max_moves=10):
        """Mine frequent (order-preserving) move subsequences from opening moves.

        Support is the number of games in which a subsequence appears.
        Returns a list of (sequence text, support) sorted by support descending.
        """
        support = collections.Counter()
        for game in self.db_manager.get_all_games():
            if game["game_type"] != game_type:
                continue
            tokens = (game["move_sequence"] or "").split()[:max_moves]
            seen = set()
            for k in lengths:
                for combo in itertools.combinations(range(len(tokens)), k):
                    seen.add(tuple(tokens[i] for i in combo))
            support.update(seen)
        patterns = [
            (" -> ".join(seq), count)
            for seq, count in support.items() if count >= min_support
        ]
        patterns.sort(key=lambda item: (-item[1], item[0]))
        return patterns[:top_k]

    # ---------------- export ----------------
    def export_csv(self, report_type, file_path):
        """Export an analysis result to CSV with a description header block."""
        if report_type not in REPORT_TYPES:
            raise ValueError(f"unknown report type: {report_type}")

        if report_type == "activity":
            description = [
                "player: player name",
                "battle_count: battles started within the last 7 days",
                "rank: 1-based ranking position",
            ]
            header = ["rank", "player", "battle_count"]
            rows = [[i, name, count] for i, (name, count)
                    in enumerate(self.get_activity_ranking(7), start=1)]
        elif report_type == "winrate":
            description = [
                "game_type: gomoku or xiangqi",
                "period: ISO week or year-month of the battles",
                "opponent_level: novice (<5 finished), intermediate (<20), expert (>=20)",
                "wins: battles won by the player perspective",
                "total_games: battles counted in the group",
                "win_rate: wins divided by total_games",
            ]
            header = ["game_type", "period_type", "period", "opponent_level",
                      "wins", "total_games", "win_rate"]
            rows = [[s["gameType"], s["periodType"], s["period"], s["opponentLevel"],
                     s["wins"], s["totalGames"], s["winRate"]]
                    for s in self.get_win_rate_statistics(period_type="weekly")]
        elif report_type == "heatmap":
            description = [
                "row: 1-based board row number",
                "column: board column letter",
                "move_count: number of times a move was played on this cell",
            ]
            header = ["row", "column", "move_count"]
            grid = self.get_opening_heatmap("gomoku")["grid"]
            rows = [[r + 1, chr(65 + c), grid[r][c]]
                    for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)]
        else:
            description = [
                "sequence: frequent move subsequence (first 10 moves)",
                "support: number of games containing the subsequence",
            ]
            header = ["sequence", "support"]
            rows = [[seq, support] for seq, support in self.mine_frequent_sequences()]

        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            for line in description:
                handle.write(f"# {line}\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return file_path
