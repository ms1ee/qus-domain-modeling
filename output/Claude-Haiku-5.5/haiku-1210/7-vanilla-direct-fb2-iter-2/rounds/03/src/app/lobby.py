"""Command line lobby, configuration and analysis menus."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜利", "forfeit": "认输", "draw": "平局", "unfinished": "未完成"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

MAIN_MENU = """
========== 棋类对战与数据统计系统 ==========
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
（输入 c 进入系统配置）
============================================"""


class Lobby:
    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.input = input_func
        self.out = output_func

    # ----- input helpers -----
    def _ask(self, prompt):
        return self.input(prompt).strip()

    def _ask_int(self, prompt, options):
        options = list(options)
        while True:
            text = self._ask(prompt)
            if text.isdigit() and int(text) in options:
                return int(text)
            self.out("输入错误，请输入以下编号之一: %s" % ", ".join(str(o) for o in options))

    def _pick_player(self, prompt, players, exclude=None):
        while True:
            text = self._ask(prompt)
            if text.isdigit():
                for player in players:
                    if player.player_id == int(text) and player.player_id != exclude:
                        return player
            self.out("玩家ID无效或与已选玩家重复，请重新输入。")

    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _print_players(self, players):
        if not players:
            self.out("（当前没有玩家，请先在系统配置中创建玩家）")
            return
        self.out("当前玩家列表:")
        for p in players:
            self.out("  ID %d: %s" % (p.player_id, p.name))

    def _format_time(self, ts):
        if not ts:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))

    def _notify_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            self.out("检测到 %d 局未完成的对局，可通过'继续对局'恢复。" % count)

    # ----- main loop -----
    def run(self):
        self._notify_unfinished()
        while True:
            self.out(MAIN_MENU)
            choice = self._ask("请选择功能编号: ")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.out("感谢使用，再见！")
                return
            elif choice.lower() == "c":
                self.system_config()
            else:
                self.out("输入错误：请输入 1-5 之间的数字（或 c 进入系统配置）。")

    # ----- battles -----
    def _run_game(self, game):
        try:
            result = game.run(self.input, self.out)
        except (KeyboardInterrupt, EOFError):
            game.save_progress()
            self.out("对局已中断，进度已保存。")
            return "suspended"
        if result == "suspended":
            self.out("对局已暂存，返回主菜单。")
        return result

    def start_new_battle(self):
        self.out("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        kind = self._ask_int("请输入编号: ", (0, 1, 2))
        if kind == 0:
            return
        players = self.players.list_players()
        if len(players) < 2:
            self.out("玩家数量不足两人，请先在系统配置-玩家管理中创建玩家。")
            return
        self._print_players(players)
        p1 = self._pick_player("请输入玩家1(红方/黑方先手)的ID: ", players)
        p2 = self._pick_player("请输入玩家2的ID: ", players, exclude=p1.player_id)
        if kind == 1:
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self.out("当前没有可恢复的未完成对局。")
            return
        names = self._name_map()
        self.out("未完成的对局:")
        for row in unfinished:
            self.out(
                "  编号 %d | %s | %s vs %s | 开始 %s | 已走 %d 手"
                % (
                    row["game_id"],
                    GAME_NAMES.get(row["game_type"], row["game_type"]),
                    names.get(row["player1_id"], "已删除玩家"),
                    names.get(row["player2_id"], "已删除玩家"),
                    self._format_time(row["start_time"]),
                    row["total_moves"],
                )
            )
        valid = [0] + [row["game_id"] for row in unfinished]
        choice = self._ask_int("请输入要恢复的对局编号(0返回): ", valid)
        if choice == 0:
            return
        row = next(r for r in unfinished if r["game_id"] == choice)
        p1 = self.players.get_player(row["player1_id"])
        p2 = self.players.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            self.out("对战玩家已被删除，无法恢复该对局。")
            return
        if row["game_type"] == "gomoku":
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        moves = [m for m in (row["move_sequence"] or "").split(";") if m]
        try:
            game.restore(row["game_id"], moves)
        except ValueError as exc:
            self.out("对局数据损坏，无法恢复: %s" % exc)
            return
        self.out("对局已恢复，继续进行。")
        self._run_game(game)

    def view_history(self):
        games = self.db.get_games()
        if not games:
            self.out("暂无历史对局记录。")
            return
        names = self._name_map()
        self.out("========== 历史对局记录 ==========")
        for g in games:
            p1 = names.get(g["player1_id"], "已删除玩家")
            p2 = names.get(g["player2_id"], "已删除玩家")
            if g["winner_id"] is None:
                winner = "无" if g["status"] == "unfinished" else "平局"
            else:
                winner = names.get(g["winner_id"], "已删除玩家")
            moves = [m for m in (g["move_sequence"] or "").split(";") if m]
            self.out("--- 对局 ID: %d ---" % g["game_id"])
            self.out("游戏类型: %s" % GAME_NAMES.get(g["game_type"], g["game_type"]))
            self.out("玩家: %s vs %s" % (p1, p2))
            self.out("开始时间: %s | 结束时间: %s" % (self._format_time(g["start_time"]), self._format_time(g["end_time"])))
            self.out("总步数: %d | 胜者: %s | 结果: %s" % (g["total_moves"], winner, RESULT_NAMES.get(g["result"], g["result"])))
            self.out("状态: %s" % ("已结束" if g["status"] == "finished" else "未完成"))
            self.out("关键走法(前10手): %s" % (" ".join(moves[:10]) if moves else "-"))

    # ----- analysis -----
    def analysis_center(self):
        while True:
            self.out(
                "========== 数据分析中心 ==========\n"
                "1. 七日活跃度排行\n"
                "2. 胜率统计\n"
                "3. 开局行为分析与热力图\n"
                "4. 导出分析结果(CSV)\n"
                "0. 返回上级菜单"
            )
            choice = self._ask_int("请选择功能编号: ", (0, 1, 2, 3, 4))
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_behaviour()
            elif choice == 4:
                self._export()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.out("近7天暂无对局数据。")
            return
        self.out("近7天对局频次排行（滑动窗口）:")
        for i, (name, count) in enumerate(ranking, start=1):
            self.out("  %d. %s  %d 局" % (i, name, count))

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            self.out("暂无玩家数据。")
            return
        self._print_players(players)
        player = self._pick_player("请输入要查询的玩家ID: ", players)
        self.out("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask_int("请输入编号: ", (1, 2, 3))
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        self.out("总胜率: %.2f%%" % (self.analytics.get_win_rate(player.player_id, game_type) * 100))
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        self.out("按周胜率:")
        for key, rate in weekly.items():
            self.out("  %s: %.2f%%" % (key, rate * 100))
        self.out("按月胜率:")
        for key, rate in monthly.items():
            self.out("  %s: %.2f%%" % (key, rate * 100))
        self.out("按对手水平胜率:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            self.out("  %s: %.2f%%" % (level, rate * 100))

    def _show_behaviour(self):
        patterns = self.analytics.get_frequent_sequences("gomoku", opening_moves=6, min_support=2, max_length=3)
        if patterns:
            self.out("五子棋高频开局走法序列（前6手，支持度>=2）:")
            for pattern, support in patterns[:10]:
                self.out("  %s  支持度 %d" % ("->".join(pattern), support))
        else:
            self.out("暂无满足条件的高频走法序列。")
        self.out(self.analytics.get_opening_heatmap("gomoku", opening_moves=10))

    def _export(self):
        prefix = self._ask("请输入导出文件名前缀(默认 analysis): ") or "analysis"
        folder = os.getcwd()
        activity = self.analytics.export_activity_csv(os.path.join(folder, prefix + "_activity.csv"), 7)
        winrate = self.analytics.export_win_rate_csv(os.path.join(folder, prefix + "_winrate.csv"))
        sequences = self.analytics.export_sequence_csv(os.path.join(folder, prefix + "_sequences.csv"))
        self.out("导出完成:")
        for path in (activity, winrate, sequences):
            self.out("  " + path)

    # ----- system configuration -----
    def system_config(self):
        while True:
            style = self.config.board_style
            self.out(
                "========== 系统配置 ==========\n"
                "1. 玩家管理\n"
                "2. 棋盘显示风格（当前: %s）\n"
                "3. 清空所有数据\n"
                "0. 返回主菜单" % STYLE_NAMES.get(style, style)
            )
            choice = self._ask_int("请选择功能编号: ", (0, 1, 2, 3))
            if choice == 0:
                return
            if choice == 1:
                self._player_admin()
            elif choice == 2:
                self._style_menu()
            elif choice == 3:
                confirm = self._ask("此操作将删除所有对局与玩家数据并恢复默认设置，输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset()
                    self.out("所有数据已清空，系统已恢复默认状态。")
                else:
                    self.out("已取消清空操作。")

    def _style_menu(self):
        self.out("棋盘显示风格: 1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._ask_int("请输入编号: ", (0, 1, 2, 3))
        if choice == 0:
            return
        style = STYLE_CHOICES[str(choice)]
        if style in BOARD_STYLES and self.config.set_board_style(style):
            self.out("棋盘风格已切换为: %s" % STYLE_NAMES[style])

    def _player_admin(self):
        while True:
            players = self.players.list_players()
            self._print_players(players)
            self.out("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_int("请输入编号: ", (0, 1, 2))
            if choice == 0:
                return
            if choice == 1:
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self.out("创建失败：名称为空、名称过长、名称已存在或玩家数已达上限(10人)。")
                else:
                    self.out("创建成功，玩家ID为 %d。" % player.player_id)
            else:
                text = self._ask("请输入要删除的玩家ID: ")
                if text.isdigit() and self.players.delete_player(int(text)):
                    self.out("玩家已删除。")
                else:
                    self.out("未找到该玩家。")
