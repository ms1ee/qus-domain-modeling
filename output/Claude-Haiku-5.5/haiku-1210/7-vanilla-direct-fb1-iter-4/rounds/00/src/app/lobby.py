"""Main menu, battle entry points, history viewer, analysis center and settings."""
from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager
from utils.console import ask_choice, read_line, InputClosed
from utils.display import format_timestamp, VALID_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}


class Lobby:
    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.active_game = None

    # ----- main loop -----
    def run(self):
        print("=" * 44)
        print("     棋类对战与数据统计系统")
        print("=" * 44)
        try:
            while True:
                self.show_main_menu()
                choice = ask_choice("请输入功能编号: ", ("1", "2", "3", "4", "5"))
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except InputClosed:
            print("\n输入已关闭，系统退出。")
        finally:
            self.shutdown()

    def shutdown(self):
        if self.active_game is not None and not self.active_game.finished:
            self.active_game.pause()
            self.active_game = None
        self.db.close()

    @staticmethod
    def show_main_menu():
        print("\n========== 主菜单 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    @staticmethod
    def _name(names, player_id):
        if player_id is None:
            return "无"
        return names.get(player_id, "玩家#%s" % player_id)

    def _play(self, game):
        self.active_game = game
        status = game.run()
        if game.finished:
            self.active_game = None
        elif status == "paused":
            self.active_game = None

    # ----- battles -----
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回")
        choice = ask_choice("请选择: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        if choice == "3":
            self.system_config_menu()
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足两名，请先在“系统配置”中创建玩家。")
            return
        player1 = self._select_player("请选择玩家一编号(黑方/红方): ", players)
        others = [p for p in players if p.player_id != player1.player_id]
        player2 = self._select_player("请选择玩家二编号(白方/黑方): ", others)
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        state = self.config.load_unfinished_battle()
        if not state:
            print("没有可以继续的未完成对局。")
            return
        record = self.db.get_game(state.get("game_id"))
        if record is None or record["status"] == "finished":
            print("未完成对局数据已失效，已自动清除。")
            self.config.clear_unfinished_battle()
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        game_class = GAME_CLASSES.get(record["game_type"])
        if player1 is None or player2 is None or game_class is None:
            print("对局玩家已被删除，无法继续该对局。")
            return
        game = game_class(player1, player2, self.db, self.config)
        tokens = self.db.load_cached_moves(record["game_id"])
        if not tokens and record["move_sequence"]:
            tokens = record["move_sequence"].split()
        try:
            game.resume(record["game_id"], tokens)
        except ValueError as exc:
            print("对局数据恢复失败: %s" % exc)
            self.config.clear_unfinished_battle()
            return
        print("已恢复%s对局，共%d手。" % (GAME_NAMES[record["game_type"]], len(tokens)))
        self._play(game)

    def _select_player(self, prompt, candidates):
        print("可选玩家:")
        for player in candidates:
            print("  %d. %s" % (player.player_id, player.name))
        valid = {str(p.player_id): p for p in candidates}
        while True:
            text = read_line(prompt).strip()
            if text in valid:
                return valid[text]
            print("输入无效，请输入列表中的玩家编号。")

    # ----- history -----
    def view_history(self):
        records = self.db.list_games()
        if not records:
            print("暂无历史对战记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        for rec in records:
            sequence = " ".join((rec["move_sequence"] or "").split()[:20]) or "无"
            print("-" * 50)
            print("对局编号: %d" % rec["game_id"])
            print("棋类: %s" % GAME_NAMES.get(rec["game_type"], rec["game_type"]))
            print("玩家: %s vs %s" % (self._name(names, rec["player1_id"]),
                                    self._name(names, rec["player2_id"])))
            print("开始时间: %s" % format_timestamp(rec["start_time"]))
            print("结束时间: %s" % format_timestamp(rec["end_time"]))
            print("总步数: %d" % rec["total_moves"])
            print("胜者: %s" % self._name(names, rec["winner_id"]))
            print("对局结果: %s" % rec["result"])
            print("状态: %s" % rec["status"])
            print("创建时间: %s" % format_timestamp(rec["created_at"]))
            print("关键走法序列(前20手): %s" % sequence)

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7日对战活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图与频繁走法")
            print("4. 导出分析结果(CSV)")
            print("0. 返回")
            choice = ask_choice("请选择: ", ("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_openings()
            else:
                self._export()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对战记录。")
            return
        print("最近7天对战频次排行:")
        for index, (name, count) in enumerate(ranking, start=1):
            print("  %d. %s  %d 场" % (index, name, count))

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        print("玩家胜率总览:")
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id)
            print("  %s: %.1f%%" % (player.name, rate * 100))
        for game_type, label in GAME_NAMES.items():
            print("按棋类 - %s:" % label)
            for player in players:
                rate = self.analytics.get_win_rate(player.player_id, game_type)
                print("  %s: %.1f%%" % (player.name, rate * 100))
        selected = self._select_player("请选择需要详细分析的玩家编号: ", players)
        print("%s 按周胜率:" % selected.name)
        for label, rate in self.analytics.get_win_rate_by_period(
                selected.player_id, "week").items():
            print("  %s: %.1f%%" % (label, rate * 100))
        print("%s 按月胜率:" % selected.name)
        for label, rate in self.analytics.get_win_rate_by_period(
                selected.player_id, "month").items():
            print("  %s: %.1f%%" % (label, rate * 100))
        print("%s 按对手等级胜率:" % selected.name)
        for label, rate in self.analytics.get_win_rate_by_opponent_level(
                selected.player_id).items():
            print("  %s: %.1f%%" % (label, rate * 100))

    def _show_openings(self):
        print("1. 五子棋  2. 中国象棋")
        choice = ask_choice("请选择棋类: ", ("1", "2"))
        game_type = "gomoku" if choice == "1" else "xiangqi"
        print(self.analytics.get_opening_heatmap(game_type))
        patterns = self.analytics.get_frequent_openings(game_type)
        if not patterns:
            print("暂无足够的频繁走法数据（最小支持度为2）。")
            return
        print("高频开局走法序列:")
        for pattern, support in patterns:
            print("  %s  (支持度 %d)" % (" ".join(pattern), support))

    def _export(self):
        path = read_line("请输入导出路径(默认 data/analysis_export.csv): ").strip()
        if not path:
            path = "data/analysis_export.csv"
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            print("导出失败: %s" % exc)
            return
        print("分析结果已导出到: %s" % path)

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("4. 切换棋盘显示模式")
            print("5. 清空所有系统数据")
            print("0. 返回")
            choice = ask_choice("请选择: ", ("0", "1", "2", "3", "4", "5"))
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                self._delete_player()
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                self._switch_style()
            else:
                self._clear_all()

    def _create_player(self):
        name = read_line("请输入玩家名称: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、名称重复、超过16个字符或已达到10名玩家上限。")
        else:
            print("玩家 %s 创建成功，编号 %d。" % (player.name, player.player_id))

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for player in players:
            print("  %d. %s" % (player.player_id, player.name))

    def _delete_player(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家可删除。")
            return
        player = self._select_player("请输入要删除的玩家编号: ", players)
        if self.players.delete_player(player.player_id):
            print("玩家 %s 已删除。" % player.name)
        else:
            print("删除失败。")

    def _switch_style(self):
        print("1. 紧凑(compact)  2. 标准(standard)  3. 展开(expanded)")
        choice = ask_choice("请选择显示模式: ", ("1", "2", "3"))
        style = STYLE_NAMES[choice]
        if style in VALID_STYLES and self.config.set_board_style(style):
            print("棋盘显示模式已切换为: %s" % STYLE_LABELS[style])

    def _clear_all(self):
        answer = read_line("此操作将删除所有玩家与对局数据，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，配置已恢复默认状态。")
