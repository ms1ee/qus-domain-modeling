"""Interactive command-line menus: lobby, battle setup, history, analytics and configuration."""
import time

from data.analytics import AnalyticsCenter, GAME_LABELS
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from game.player import PlayerManager
from utils.config import DISPLAY_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
DEFAULT_EXPORT_PATH = "analysis_export.csv"


class ExitRequested(Exception):
    """Raised when standard input is closed; the menu then exits cleanly."""


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class MainMenu:
    """Top-level lobby with the five main functions and sub-menus."""

    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.input_func = input_func
        self.output_func = output_func
        self.players = PlayerManager(db_manager, config_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----------------------------------------------------------- utilities
    def say(self, text=""):
        self.output_func(text)

    def ask(self, prompt):
        try:
            return self.input_func(prompt).strip()
        except EOFError:
            raise ExitRequested()

    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _attach_io(self, game):
        game.input_func = self.input_func
        game.output_func = self.output_func

    # ----------------------------------------------------------- main loop
    def run(self):
        try:
            self._startup_recovery_notice()
            while True:
                self._print_main_menu()
                choice = self.ask("请输入功能编号 (1-5): ")
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.say("感谢使用，再见！")
                    return
                else:
                    self.say("输入错误：请输入 1 到 5 之间的数字。")
        except ExitRequested:
            self.say("\n输入结束，已退出系统。")

    def _print_main_menu(self):
        self.say("")
        self.say("========== 棋类对战与数据统计系统 ==========")
        self.say("  1. 开始新对局")
        self.say("  2. 继续对局")
        self.say("  3. 查看历史数据")
        self.say("  4. 数据分析中心")
        self.say("  5. 退出系统")
        self.say("============================================")

    def _startup_recovery_notice(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            ids = ", ".join(str(g["game_id"]) for g in unfinished)
            self.say("检测到未完成对局（编号: %s），可通过“继续对局”恢复。" % ids)

    # ------------------------------------------------------ new battle flow
    def start_new_battle(self):
        while True:
            self.say("请选择对局类型：")
            self.say("  1. 五子棋")
            self.say("  2. 中国象棋")
            self.say("  c. 系统配置（玩家管理/显示样式/清空数据）")
            self.say("  0. 返回主菜单")
            choice = self.ask("请输入选项: ").lower()
            if choice == "0":
                return
            if choice == "c":
                self.system_config()
                continue
            if choice in ("1", "2"):
                break
            self.say("输入错误：请输入 1、2、c 或 0。")
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("先手玩家（五子棋黑子 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._select_player("后手玩家（五子棋白子 / 象棋黑方）", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._attach_io(game)
        self._play(game)

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            self.say("--- %s ---" % title)
            for index, player in enumerate(players, 1):
                self.say("  %d. %s (%s)" % (index, player.name, player.player_id))
            self.say("  n. 新建玩家    0. 取消")
            choice = self.ask("请选择: ").lower()
            if choice == "0":
                return None
            if choice == "n":
                created = self._create_player_interactive()
                if created is None:
                    continue
                if exclude is not None and created == exclude:
                    continue
                return created
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude is not None and player == exclude:
                    self.say("该玩家已作为对手选中，请选择其他玩家。")
                    continue
                return player
            self.say("输入错误：请输入列表中的编号、n 或 0。")

    def _create_player_interactive(self):
        name = self.ask("请输入新玩家名称(1-12个字符): ")
        player = self.players.create_player(name)
        if player is None:
            self.say("创建失败：名称为空、过长或已存在。")
            return None
        self.say("已创建玩家 %s（ID: %s）" % (player.name, player.player_id))
        if self.players.profile_limit_reached():
            self.say("提示：当前玩家档案已达到建议上限（%d）。"
                     % getattr(self.config, "max_player_profiles", 10))
        return player

    def _play(self, game):
        status = game.run()
        if status == "finished":
            self.say("对局已结束，结果已保存。")
        else:
            self.say("对局已保存为未完成，可通过“继续对局”恢复。")

    # ------------------------------------------------------ continue flow
    def _find_resumable(self):
        battle_id = getattr(self.config, "unfinished_battle_id", None)
        if battle_id and str(battle_id).isdigit():
            record = self.db.get_game(int(battle_id))
            if record and record["status"] == "in_progress":
                return record
        unfinished = self.db.get_unfinished_games()
        return unfinished[-1] if unfinished else None

    def continue_battle(self):
        record = self._find_resumable()
        if record is None:
            self.say("当前没有可继续的未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        game_class = GAME_CLASSES.get(record["game_type"])
        if player1 is None or player2 is None or game_class is None:
            self.say("无法恢复：对局玩家档案缺失或对局类型未知。")
            return
        game = game_class(player1, player2, self.db, self.config)
        self._attach_io(game)
        game.resume(record)
        self.say("已恢复 %s 对局 #%d，共 %d 手。"
                 % (GAME_LABELS.get(record["game_type"], ""), record["game_id"],
                    len(record.get("move_sequence", "").split())))
        self._play(game)

    # ----------------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        names = self._name_map()
        for game in games:
            finished = game["status"] == "finished"
            self.say("-" * 60)
            self.say("对局编号: %d   类型: %s   状态: %s"
                     % (game["game_id"], GAME_LABELS.get(game["game_type"], game["game_type"]),
                        "已结束" if finished else "未完成"))
            self.say("玩家: %s vs %s"
                     % (names.get(game["player1_id"], game["player1_id"]),
                        names.get(game["player2_id"], game["player2_id"])))
            self.say("开始时间: %s   结束时间: %s"
                     % (format_time(game["start_time"]), format_time(game["end_time"])))
            self.say("总手数: %d" % game["total_moves"])
            if not finished:
                result = "未结束"
            elif game["winner_id"]:
                result = "%s 胜" % names.get(game["winner_id"], game["winner_id"])
            else:
                result = "平局"
            self.say("胜负结果: %s" % result)
            self.say("关键走法(前10手): %s" % (game["key_move_sequence"] or "-"))
            logs = self.db.get_operation_logs(game["game_id"])
            self.say("操作日志条数: %d" % len(logs))
        self.say("-" * 60)
        self.ask("按回车返回主菜单...")

    # --------------------------------------------------------- analytics
    def analysis_center(self):
        while True:
            self.say("")
            self.say("========== 数据分析中心 ==========")
            self.say("  1. 近7日对局频次排行")
            self.say("  2. 胜率统计")
            self.say("  3. 开局热力图与高频走法模式")
            self.say("  4. 导出分析结果 (CSV)")
            self.say("  0. 返回主菜单")
            choice = self.ask("请输入选项: ")
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmaps()
            elif choice == "4":
                self._export()
            elif choice == "0":
                return
            else:
                self.say("输入错误：请输入 0 到 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("近7天暂无对局数据。")
            return
        self.say("近7日对局频次排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            self.say("%2d. %-12s %3d 场 %s" % (rank, name, count, "#" * count))

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家数据。")
            return
        for index, player in enumerate(players, 1):
            self.say("  %d. %s (%s)" % (index, player.name, player.player_id))
        self.say("  0. 全部玩家概览")
        choice = self.ask("请选择玩家: ")
        if choice == "0":
            for player in players:
                self.say("%-12s 总胜率: %.2f%%  五子棋: %.2f%%  象棋: %.2f%%" % (
                    player.name,
                    self.analytics.get_win_rate(player.player_id) * 100,
                    self.analytics.get_win_rate(player.player_id, "gomoku") * 100,
                    self.analytics.get_win_rate(player.player_id, "xiangqi") * 100,
                ))
            return
        if not (choice.isdigit() and 1 <= int(choice) <= len(players)):
            self.say("输入错误：无效的玩家编号。")
            return
        player = players[int(choice) - 1]
        self.say("玩家 %s 胜率统计:" % player.name)
        for game_type in (None, "gomoku", "xiangqi"):
            label = GAME_LABELS.get(game_type, "全部") if game_type else "全部"
            self.say("  %s: %.2f%%" % (label, self.analytics.get_win_rate(player.player_id, game_type) * 100))
        for game_type in ("gomoku", "xiangqi"):
            for period in ("weekly", "monthly"):
                periods = self.analytics.get_win_rate_by_period(game_type, period, player.player_id)
                if not periods:
                    continue
                self.say("  %s 按%s统计:" % (GAME_LABELS[game_type], "周" if period == "weekly" else "月"))
                for item in periods:
                    self.say("    %s  %d 场 %d 胜  胜率 %.2f%%"
                             % (item["periodStart"], item["games"], item["wins"], item["winRate"] * 100))
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if levels:
            self.say("  按对手等级统计:")
            for level, stats in levels.items():
                self.say("    等级 %d: %d 场 %d 胜  胜率 %.2f%%"
                         % (level, stats["games"], stats["wins"], stats["winRate"] * 100))

    def _show_heatmaps(self):
        for game_type in ("gomoku", "xiangqi"):
            heatmap = self.analytics.get_opening_heatmap(game_type)
            self.say("")
            self.say(heatmap["heatmapData"])
            patterns = self.analytics.mine_move_patterns(game_type)
            self.say("高频走法序列 (SPMF式支持度挖掘):")
            if not patterns:
                self.say("  暂无满足支持度阈值的走法序列。")
            for pattern in patterns:
                self.say("  %-24s 出现 %d 场  支持度 %.2f"
                         % (pattern["sequence"], pattern["frequency"], pattern["support"]))

    def _export(self):
        path = self.ask("导出文件路径(默认 %s): " % DEFAULT_EXPORT_PATH) or DEFAULT_EXPORT_PATH
        try:
            report = self.analytics.export_csv(path)
        except OSError as exc:
            self.say("导出失败: %s" % exc)
            return
        self.say("已导出 %s 格式文件: %s（生成时间 %s）"
                 % (report["format"], report["filePath"], report["generatedAt"]))

    # ----------------------------------------------------- system config
    def system_config(self):
        while True:
            self.say("")
            self.say("========== 系统配置 ==========")
            self.say("  1. 玩家管理")
            self.say("  2. 棋盘显示样式（当前: %s）" % STYLE_LABELS.get(self.config.display_style, ""))
            self.say("  3. 清空全部数据并恢复默认")
            self.say("  0. 返回")
            choice = self.ask("请输入选项: ")
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._choose_style()
            elif choice == "3":
                self._clear_data()
            elif choice == "0":
                return
            else:
                self.say("输入错误：请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            self.say("当前玩家档案（共 %d 个）:" % len(players))
            for player in players:
                self.say("  %s  %s" % (player.player_id, player.name))
            self.say("  c. 新建玩家    d. 删除玩家    0. 返回")
            choice = self.ask("请输入选项: ").lower()
            if choice == "c":
                self._create_player_interactive()
            elif choice == "d":
                player_id = self.ask("请输入要删除的玩家ID: ")
                if self.players.delete_player(player_id):
                    self.say("已删除玩家 %s。" % player_id)
                else:
                    self.say("未找到玩家 %s。" % player_id)
            elif choice == "0":
                return
            else:
                self.say("输入错误：请输入 c、d 或 0。")

    def _choose_style(self):
        options = list(DISPLAY_STYLES)
        for index, style in enumerate(options, 1):
            self.say("  %d. %s" % (index, STYLE_LABELS[style]))
        choice = self.ask("请选择显示样式: ")
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            self.config.set_display_style(options[int(choice) - 1])
            self.say("显示样式已切换为: %s" % STYLE_LABELS[self.config.display_style])
        else:
            self.say("输入错误：无效的样式编号。")

    def _clear_data(self):
        confirm = self.ask("此操作将删除全部数据，输入 YES 确认: ")
        if confirm != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.say("已清空所有数据并恢复默认状态。")
