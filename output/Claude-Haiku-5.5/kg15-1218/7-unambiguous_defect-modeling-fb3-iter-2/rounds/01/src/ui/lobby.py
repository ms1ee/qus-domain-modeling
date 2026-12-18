"""Command line lobby: main menu, battle launching, history, analytics and system configuration."""

import os
import time
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.base_game import MoveError
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"finished": "已完成", "unfinished": "未完成", "in_progress": "进行中"}
RESULT_NAMES = {
    "win": "胜负已分",
    "draw": "和棋",
    "forfeit": "认输",
    "checkmate": "将死",
    "stalemate": "困毙",
}
DISPLAY_STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Main menu controller for the whole system."""

    def __init__(self, db_manager, config_manager, input_func=None, output_func=None):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager, config_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self._in = input_func if input_func is not None else input
        self._out = output_func if output_func is not None else print

    # ----- input/output helpers ---------------------------------------
    def _say(self, text):
        self._out(text)

    def _read(self, prompt):
        return self._in(prompt)

    def _ask_choice(self, prompt, options):
        while True:
            answer = self._read(prompt).strip()
            if answer in options:
                return answer
            self._say("输入错误: 请输入有效的编号 (可选: %s)。" % " / ".join(options))

    # ----- main loop ---------------------------------------------------
    def run(self):
        self._say("=========== 棋类对战与数据统计系统 ===========")
        self._report_startup_state()
        try:
            while True:
                self._print_main_menu()
                choice = self._ask_choice(
                    "请选择功能编号 (1-5, 输入 c 进入系统配置): ",
                    ["1", "2", "3", "4", "5", "c", "C"],
                )
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "5":
                    break
                else:
                    self._system_config()
        except (EOFError, KeyboardInterrupt):
            self._say("\n输入中断, 正在退出系统。")
        self._record_exit_state()
        self._say("感谢使用, 再见!")

    def _print_main_menu(self):
        self._say("")
        self._say("============ 主菜单 ============")
        self._say("1. 开始新对局")
        self._say("2. 继续对局")
        self._say("3. 查看历史数据")
        self._say("4. 数据分析中心")
        self._say("5. 退出系统")
        self._say("================================")

    def _report_startup_state(self):
        last_exit = self.db.get_state("last_exit_time")
        if last_exit:
            try:
                self._say("上次退出时间: %s" % format_time(float(last_exit)))
            except (TypeError, ValueError):
                pass
        unfinished = self.db.get_unfinished_game()
        if unfinished:
            self._say("检测到未完成的对局: %s %s, 可选择“继续对局”恢复。" % (
                GAME_NAMES.get(unfinished["game_type"], unfinished["game_type"]),
                unfinished["battle_id"],
            ))

    def _record_exit_state(self):
        self.db.set_state("last_exit_time", str(time.time()))
        self.db.set_state("has_unfinished", "1" if self.db.get_unfinished_game() else "0")

    # ----- players -----------------------------------------------------
    def _create_player_interactive(self):
        name = self._read("请输入新玩家昵称 (1-12 个字符, 留空取消): ").strip()
        if not name:
            return None
        player = self.players.create_player(name)
        if player is None:
            self._say("创建失败: 昵称为空或重复、过长, 或已达到玩家档案上限。")
        else:
            self._say("创建成功: %s (ID: %s)" % (player.name, player.player_id))
        return player

    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            self._say("请选择%s:" % label)
            if not players:
                self._say("  (暂无玩家档案)")
            for index, player in enumerate(players, 1):
                self._say("  %d. %s (%s)" % (index, player.name, player.player_id))
            self._say("  n. 新建玩家    0. 取消")
            choice = self._read("请输入编号: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n":
                self._create_player_interactive()
                continue
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if player.player_id == exclude_id:
                    self._say("同一玩家不能同时占据两个座位, 请重新选择。")
                    continue
                return player
            self._say("输入错误: 请输入列表中的有效编号。")

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        if player is not None:
            return player
        return Player(player_id, self.db.player_name(player_id))

    # ----- battles -----------------------------------------------------
    def _build_game(self, game_type, player1, player2):
        game_class = GAME_CLASSES[game_type]
        return game_class(player1, player2, self.db, self.config,
                          input_func=self._in, output_func=self._out)

    def _start_new_battle(self):
        self._say("请选择棋类: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask_choice("请输入编号: ", ["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("玩家一 (先手/黑方/红方)")
        if player1 is None:
            return
        player2 = self._select_player("玩家二 (后手/白方/黑方)", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        game.run()

    def _continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            self._say("当前没有未完成的对局。")
            return
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game = self._build_game(record["game_type"], player1, player2)
        try:
            game.resume(record["game_id"], record["start_time"], self.db.get_moves(record["game_id"]))
        except MoveError as error:
            self._say("无法恢复对局: %s" % error.message)
            return
        self._say("已恢复对局 %s, 共 %d 手。" % (record["battle_id"], len(game.moves)))
        game.run()

    # ----- history -----------------------------------------------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            self._say("暂无对战记录。")
            return
        self._say("========== 历史对战记录 (共 %d 条) ==========" % len(games))
        for game in games:
            player1 = self.db.player_name(game["player1_id"])
            player2 = self.db.player_name(game["player2_id"])
            winner = self.db.player_name(game["winner_id"]) if game["winner_id"] else "-"
            self._say("编号: %s  棋类: %s" % (
                game["battle_id"] or game["game_id"],
                GAME_NAMES.get(game["game_type"], game["game_type"]),
            ))
            self._say("  对阵: %s vs %s" % (player1, player2))
            self._say("  开始: %s  结束: %s" % (
                format_time(game["start_time"]), format_time(game["end_time"])
            ))
            self._say("  总步数: %d  状态: %s  结果: %s  胜者: %s" % (
                game["total_moves"],
                STATUS_NAMES.get(game["status"], game["status"]),
                RESULT_NAMES.get(game["result"], game["result"] or "-"),
                winner,
            ))
            self._say("  关键步序列: %s" % (game["key_move_sequence"] or "-"))
        self._say("==========================================")

    # ----- analytics ---------------------------------------------------
    def _analysis_center(self):
        while True:
            self._say("")
            self._say("========== 数据分析中心 ==========")
            self._say("1. 7日对战频率排行")
            self._say("2. 胜率统计")
            self._say("3. 开局序列挖掘与热力图")
            self._say("4. 导出分析结果为 CSV")
            self._say("0. 返回主菜单")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_patterns_and_heatmap()
            else:
                self._export_menu()

    def _choose_game_type(self):
        self._say("棋类范围: 0. 全部  1. 五子棋  2. 中国象棋")
        choice = self._ask_choice("请输入编号: ", ["0", "1", "2"])
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        self._say("---- 7日对战频率排行 ----")
        if not ranking:
            self._say("近7日没有对战记录。")
            return
        for index, (name, count) in enumerate(ranking, 1):
            self._say("%2d. %s  对战次数: %d" % (index, name, count))

    def _show_win_rates(self):
        self._say("统计周期: 1. 周  2. 月")
        period = "weekly" if self._ask_choice("请输入编号: ", ["1", "2"]) == "1" else "monthly"
        game_type = self._choose_game_type()
        stats = self.analytics.get_win_rate_statistics(period, game_type)
        self._say("---- 胜率统计 (按棋类/周期/对手等级) ----")
        if not stats:
            self._say("暂无已完成的对局数据。")
        for item in stats:
            self._say("%s | %s | 对手等级 %s | 场次 %d | 胜率 %.2f%%" % (
                GAME_NAMES.get(item["game_type"], item["game_type"]),
                item["period"],
                item["opponent_level"],
                item["games"],
                item["win_rate"] * 100,
            ))
        self._say("---- 玩家总胜率 ----")
        for player in self.players.list_players():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            self._say("%s: %.2f%%" % (player.name, rate * 100))

    def _show_patterns_and_heatmap(self):
        game_type = self._choose_game_type()
        patterns = self.analytics.get_sequence_patterns(game_type, min_support=2, max_length=3, top_k=15)
        self._say("---- 高频开局序列 (SPMF/PrefixSpan 风格挖掘) ----")
        if not patterns:
            self._say("没有满足最小支持度的开局序列。")
        for item in patterns:
            self._say("[%s] %s  (支持度 %d)" % (
                GAME_NAMES.get(item["game_type"], item["game_type"]),
                item["sequence"],
                item["support"],
            ))
        types = [game_type] if game_type else ["gomoku", "xiangqi"]
        for current in types:
            self._say("")
            self._say(self.analytics.generate_opening_heatmap(current))

    def _export_menu(self):
        self._say("导出内容: 1. 7日对战频率排行  2. 胜率统计  3. 开局序列模式")
        kind = self._ask_choice("请输入编号: ", ["1", "2", "3"])
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = "analysis_%s_%s.csv" % (kind, stamp)
        path = self._read("输出文件路径 (留空默认 %s): " % default_name).strip() or default_name
        directory = os.path.dirname(os.path.abspath(path))
        if not os.path.isdir(directory):
            self._say("导出失败: 目录不存在。")
            return
        try:
            if kind == "1":
                result = self.analytics.export_activity_ranking(path, 7)
            elif kind == "2":
                result = self.analytics.export_win_rates(path, "weekly", None)
            else:
                result = self.analytics.export_sequence_patterns(path, None)
        except OSError as error:
            self._say("导出失败: %s" % error)
            return
        self._say("导出成功: %s (包含字段说明与表头)" % result["file_path"])

    # ----- system configuration ----------------------------------------
    def _system_config(self):
        while True:
            self._say("")
            self._say("========== 系统配置 ==========")
            self._say("1. 查看/管理玩家档案")
            self._say("2. 切换棋盘显示风格 (当前: %s)" % STYLE_NAMES.get(
                self.config.get_display_style(), self.config.get_display_style()))
            self._say("3. 清空所有系统数据 (恢复默认状态)")
            self._say("0. 返回主菜单")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_display_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            self._say("---- 玩家档案 (%d/%d) ----" % (
                len(players), self.config.get_max_player_profiles()))
            for index, player in enumerate(players, 1):
                self._say("%d. %s (%s)" % (index, player.name, player.player_id))
            self._say("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            else:
                self._delete_player_interactive()

    def _delete_player_interactive(self):
        players = self.players.list_players()
        if not players:
            self._say("没有可删除的玩家。")
            return
        answer = self._read("请输入要删除的玩家编号 (0 取消): ").strip()
        if answer == "0":
            return
        if not (answer.isdigit() and 1 <= int(answer) <= len(players)):
            self._say("输入错误: 请输入列表中的有效编号。")
            return
        player = players[int(answer) - 1]
        confirm = self._read("确认删除玩家 %s? (y/n): " % player.name).strip().lower()
        if confirm not in ("y", "yes", "是"):
            self._say("已取消删除。")
            return
        if self.players.delete_player(player.player_id):
            self._say("已删除玩家 %s。" % player.name)
        else:
            self._say("删除失败。")

    def _change_display_style(self):
        self._say("棋盘显示风格: 1. 紧凑  2. 标准  3. 扩展")
        choice = self._ask_choice("请选择: ", list(DISPLAY_STYLE_CHOICES))
        style = DISPLAY_STYLE_CHOICES[choice]
        if self.config.set_display_style(style):
            self._say("显示风格已切换为: %s" % STYLE_NAMES[style])
        else:
            self._say("切换失败。")

    def _clear_all_data(self):
        self._say("警告: 此操作将删除所有对局、玩家与日志数据, 并恢复默认配置。")
        answer = self._read("请输入 YES 确认清空: ").strip()
        if answer != "YES":
            self._say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self._say("系统数据已清空, 已恢复默认状态。")
