"""Command line lobby: main menu, battle flow, history views, analysis and settings."""

import time

from data.analytics import AnalyticsCenter, parse_move_token
from data.database import DatabaseManager
from game.gomoku import GomokuGame, COL_LETTERS
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame, COL_LABELS
from utils.config import ConfigManager

MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {
    "five": "五连", "checkmate": "将死", "stalemate": "困毙",
    "forfeit": "认输", "king_captured": "吃将", "draw": "平局", "": "-",
}
LEVEL_NAMES = {"strong": "强", "medium": "中", "weak": "弱"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class _SessionEnded(Exception):
    """Raised when input is exhausted or interrupted."""


def format_time(stamp):
    if not stamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))


def format_move_token(game_type, token):
    cells = parse_move_token(game_type, token)
    if not cells:
        return token
    if game_type == "gomoku":
        row, col = cells[0]
        return "%s%d" % (COL_LETTERS[col], row + 1)
    (from_row, from_col), (to_row, to_col) = cells
    return "%s%d->%s%d" % (COL_LABELS[from_col], from_row, COL_LABELS[to_col], to_row)


class GameLobby:
    """Owns the database, configuration and the main menu loop."""

    def __init__(self, db_path=None, config_path=None, input_func=input, output_func=print):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or self.config.db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._input = input_func
        self._output = output_func

    # ----- io helpers -----------------------------------------------------

    def ask(self, prompt=""):
        try:
            return (self._input(prompt) or "").strip()
        except (EOFError, KeyboardInterrupt):
            raise _SessionEnded()

    def say(self, text=""):
        self._output(text)

    def _names(self):
        return {player.player_id: player.name for player in self.players.list_players()}

    def _player_or_placeholder(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, "Player %s" % player_id)

    # ----- main loop ------------------------------------------------------

    def run(self):
        self._startup_check()
        try:
            while True:
                self.say("\n===== 棋类对战与数据统计系统 =====")
                for index, title in enumerate(MAIN_MENU, 1):
                    self.say("%d. %s" % (index, title))
                choice = self.ask("请输入选项编号: ")
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    break
                else:
                    self.say("输入无效，请输入 1-5 之间的数字。")
        except _SessionEnded:
            self.say("\n输入结束，系统退出。")
        self.config.set("clean_exit", True)
        self.db.close()

    def _startup_check(self):
        if not self.config.get("clean_exit", True):
            self.say("检测到上次异常退出。")
            unfinished = self.db.get_unfinished_games()
            if unfinished:
                self.say("已保留 %d 局未完成对局，可通过【继续对局】恢复。" % len(unfinished))
        self.config.set("clean_exit", False)

    # ----- new battle -----------------------------------------------------

    def start_new_battle(self):
        while True:
            self.say("\n--- 开始新对局 ---")
            self.say("1. 五子棋\n2. 中国象棋\n3. 玩家与系统设置\n0. 返回主菜单")
            choice = self.ask("请选择: ")
            if choice == "0":
                return
            if choice in ("1", "2"):
                game_type = "gomoku" if choice == "1" else "xiangqi"
                self._start_game(game_type)
                return
            if choice == "3":
                self.settings_menu()
                continue
            self.say("输入无效，请输入菜单中的数字。")

    def _start_game(self, game_type):
        if game_type == "gomoku":
            first_title = "玩家一（黑方●，先手）"
            second_title = "玩家二（白方○）"
        else:
            first_title = "玩家一（红方，先手）"
            second_title = "玩家二（黑方）"
        player1 = self._select_player(first_title)
        if player1 is None:
            return
        player2 = self._select_player(second_title, exclude=player1)
        if player2 is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.play(input_func=self.ask, output_func=self.say)

    def _select_player(self, title, exclude=None):
        while True:
            self.say("\n--- 选择%s ---" % title)
            players = self.players.list_players()
            if not players:
                self.say("（暂无玩家档案）")
            for player in players:
                self.say("  [%d] %s" % (player.player_id, player.name))
            self.say("  N. 新建玩家    0. 取消")
            choice = self.ask("请输入玩家ID或选项: ")
            if choice == "0":
                return None
            if choice.lower() == "n":
                name = self.ask("请输入新玩家名称: ")
                candidate = self.players.create_player(name)
                if candidate is None:
                    self.say("玩家名称无效（不能为空，且不超过20个字符）。")
                    continue
                self.say("已创建玩家 [%d] %s" % (candidate.player_id, candidate.name))
            else:
                candidate = self.players.get_player(int(choice)) if choice.isdigit() else None
                if candidate is None:
                    self.say("无效的玩家ID，请重新选择。")
                    continue
            if exclude is not None and candidate.player_id == exclude.player_id:
                self.say("不能选择同一玩家作为对手。")
                continue
            return candidate

    # ----- continue battle ------------------------------------------------

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            self.say("没有可继续的未完成对局。")
            return
        names = self._names()
        self.say("\n--- 未完成对局 ---")
        for index, row in enumerate(rows, 1):
            p1 = names.get(row["player1_id"], "Player %s" % row["player1_id"])
            p2 = names.get(row["player2_id"], "Player %s" % row["player2_id"])
            self.say("%d. [对局%d] %s %s vs %s 已走%d手 开始于 %s" % (
                index, row["game_id"], GAME_NAMES.get(row["game_type"], row["game_type"]),
                p1, p2, row["total_moves"], format_time(row["start_time"])))
        choice = self.ask("请选择对局编号(0取消): ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(rows):
            if choice != "0":
                self.say("输入无效。")
            return
        row = rows[int(choice) - 1]
        player1 = self._player_or_placeholder(row["player1_id"])
        player2 = self._player_or_placeholder(row["player2_id"])
        if row["game_type"] == "gomoku":
            game = GomokuGame.from_record(row, player1, player2, self.db, self.config)
        else:
            game = XiangqiGame.from_record(row, player1, player2, self.db, self.config)
        self.say("已恢复对局 %d。" % row["game_id"])
        game.play(input_func=self.ask, output_func=self.say)

    # ----- history --------------------------------------------------------

    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        names = self._names()

        def name_of(player_id):
            return names.get(player_id, "Player %s" % player_id)

        self.say("\n--- 历史对局 ---")
        for game in games:
            winner = name_of(game["winner_id"]) if game["winner_id"] is not None else "-"
            status = "已结束" if game["status"] == "finished" else "进行中"
            self.say(
                "[对局%d] %s | %s vs %s | 开始 %s | 结束 %s | 手数 %d | 胜者 %s | 结果 %s | %s" % (
                    game["game_id"], GAME_NAMES.get(game["game_type"], game["game_type"]),
                    name_of(game["player1_id"]), name_of(game["player2_id"]),
                    format_time(game["start_time"]), format_time(game["end_time"]),
                    game["total_moves"], winner, RESULT_NAMES.get(game["result"], game["result"]),
                    status))

    # ----- analysis center ------------------------------------------------

    def analysis_center(self):
        while True:
            self.say("\n--- 数据分析中心 ---")
            self.say("1. 近7天活跃度排名\n2. 胜率统计\n3. 开局热力图\n"
                     "4. 高频走法序列\n5. 导出CSV\n0. 返回主菜单")
            choice = self.ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_patterns()
            elif choice == "5":
                self._export()
            else:
                self.say("输入无效，请输入菜单中的数字。")

    def _choose_game_type(self):
        self.say("1. 五子棋  2. 中国象棋  0. 取消")
        choice = self.ask("请选择对局类型: ")
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            self.say("近7天暂无对局数据。")
            return
        for rank, (name, count) in enumerate(ranking, 1):
            self.say("%d. %s  %d 局" % (rank, name, count))

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家档案。")
            return
        for player in players:
            for game_type in (None, "gomoku", "xiangqi"):
                label = GAME_NAMES.get(game_type, "全部")
                rate = self.analytics.get_win_rate(player.player_id, game_type)
                self.say("%s [%s] 胜率: %.1f%%" % (player.name, label, rate * 100))
            levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
            if levels:
                self.say("  对手强度胜率: " + ", ".join(
                    "%s %.1f%%" % (LEVEL_NAMES[level], rate * 100)
                    for level, rate in levels.items()))
            monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly")
            for period, rate in monthly.items():
                self.say("  %s 月度胜率: %.1f%%" % (period, rate * 100))

    def _show_heatmap(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        grid = self.analytics.get_opening_heatmap(game_type)
        if game_type == "gomoku":
            text = AnalyticsCenter.render_heatmap(grid, row_offset=1,
                                                  col_labels=COL_LETTERS)
        else:
            text = AnalyticsCenter.render_heatmap(grid, row_offset=0,
                                                  col_labels=COL_LABELS)
        self.say(text)

    def _show_patterns(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        patterns = self.analytics.get_frequent_move_sequences(game_type, min_support=2)
        if not patterns:
            self.say("未发现满足支持度阈值的高频走法序列。")
            return
        for pattern, support in patterns:
            text = " -> ".join(format_move_token(game_type, token) for token in pattern)
            self.say("%s  （出现于 %d 局）" % (text, support))

    def _export(self):
        path = self.ask("导出文件路径 [analysis_report.csv]: ") or "analysis_report.csv"
        try:
            count = self.analytics.export_analysis_csv(path)
        except OSError as exc:
            self.say("导出失败: %s" % exc)
            return
        self.say("已导出 %d 行到 %s" % (count, path))

    # ----- settings -------------------------------------------------------

    def settings_menu(self):
        while True:
            self.say("\n--- 玩家与系统设置 ---")
            self.say("1. 新建玩家\n2. 删除玩家\n3. 查看玩家列表\n4. 切换棋盘样式\n"
                     "5. 清空所有数据\n0. 返回")
            choice = self.ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                name = self.ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self.say("玩家名称无效（不能为空，且不超过20个字符）。")
                else:
                    self.say("已创建玩家 [%d] %s" % (player.player_id, player.name))
            elif choice == "2":
                self._list_players()
                target = self.ask("请输入要删除的玩家ID: ")
                if target.isdigit() and self.players.delete_player(int(target)):
                    self.say("玩家已删除（历史对局记录保留）。")
                else:
                    self.say("未找到该玩家。")
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                current = STYLE_NAMES.get(self.config.get_board_style(), "标准")
                self.say("当前棋盘样式: %s" % current)
                self.say("1. 紧凑  2. 标准  3. 扩展")
                style_choice = self.ask("请选择样式: ")
                style = STYLE_CHOICES.get(style_choice)
                if style and self.config.set_board_style(style):
                    self.say("棋盘样式已切换为 %s。" % STYLE_NAMES[style])
                else:
                    self.say("输入无效，样式未改变。")
            elif choice == "5":
                confirm = self.ask("此操作将清空所有对局与玩家数据，输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset()
                    self.say("所有数据已清空，系统已恢复默认设置。")
                else:
                    self.say("已取消。")
            else:
                self.say("输入无效，请输入菜单中的数字。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家档案。")
        for player in players:
            self.say("  [%d] %s" % (player.player_id, player.name))
