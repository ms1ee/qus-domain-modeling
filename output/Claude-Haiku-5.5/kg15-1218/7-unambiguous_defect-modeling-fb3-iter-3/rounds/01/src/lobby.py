"""Command-line lobby: main menu, battles, history, analysis centre and system configuration."""

import time
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

MENU_ITEMS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]
GAME_TYPE_BY_CHOICE = {1: "gomoku", 2: "xiangqi"}
STYLE_BY_CHOICE = {1: "compact", 2: "standard", 3: "expanded"}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Main menu and all sub-menus of the application."""

    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.inp = input_func
        self.out = output_func
        self.players = PlayerManager(db_manager, config_manager.max_player_profiles)
        self.analytics = AnalyticsCenter(db_manager)
        self.running = False

    # ------------------------------------------------------------ utils
    def say(self, text=""):
        self.out(text)

    def ask(self, prompt):
        try:
            return (self.inp(prompt) or "").strip()
        except EOFError:
            self.running = False
            return "0"

    def ask_choice(self, prompt, low, high):
        while True:
            raw = self.ask(prompt)
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            self.say(f"输入无效，请输入 {low} 到 {high} 之间的数字。")

    def save_config(self):
        self.db.set_state("config", self.config.to_json())

    # -------------------------------------------------------- lifecycle
    def run(self):
        self.recover_on_startup()
        self.running = True
        while self.running:
            self.show_menu()
            choice = self.ask_menu_choice()
            if choice == "config":
                self.system_configuration()
            elif choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            elif choice == 5:
                self.exit_system()

    def recover_on_startup(self):
        """Detect battles left unfinished by an abnormal exit; their cached moves are recoverable."""
        unfinished = self.db.list_unfinished_battles()
        if unfinished:
            self.say(f"检测到 {len(unfinished)} 场未完成对局（可能因异常退出中断），"
                     "已从缓存恢复，可通过 Continue Battle 继续。")
        self.db.set_state("session_started_at", str(time.time()))

    def show_menu(self):
        self.say("")
        self.say("=========== Board Game Battle System ===========")
        for index, item in enumerate(MENU_ITEMS, 1):
            self.say(f"  {index}. {item}")
        self.say("  c. System Configuration (shortcut)")
        self.say("================================================")

    def ask_menu_choice(self):
        while True:
            raw = self.ask("请选择功能编号 (1-5): ").lower()
            if raw == "c":
                return "config"
            if raw.isdigit() and 1 <= int(raw) <= 5:
                return int(raw)
            self.say("输入无效，请输入 1 到 5 之间的数字。")

    def exit_system(self):
        self.db.set_state("last_exit_time", str(time.time()))
        unfinished = len(self.db.list_unfinished_battles())
        self.save_config()
        self.say(f"系统已退出。未完成对局 {unfinished} 场已保存，可在下次启动时继续。")
        self.running = False

    # ---------------------------------------------------------- battles
    def choose_game_type(self):
        self.say("请选择棋类：1. 五子棋 (Gomoku)  2. 中国象棋 (Xiangqi)  0. 返回")
        choice = self.ask_choice("请输入编号: ", 0, 2)
        return GAME_TYPE_BY_CHOICE.get(choice)

    def choose_player(self, prompt, exclude=None):
        players = self.players.list_players()
        if not players:
            self.say("当前没有玩家档案。")
            return None
        for index, player in enumerate(players, 1):
            self.say(f"  {index}. {player.name} ({player.player_id})")
        while True:
            raw = self.ask(prompt)
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                player = players[int(raw) - 1]
                if exclude is not None and player.player_id == exclude.player_id:
                    self.say("两名玩家不能相同，请重新选择。")
                    continue
                return player
            self.say("输入无效，请输入列表中的玩家编号（0 取消）。")

    def create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def start_new_battle(self):
        if len(self.players.list_players()) < 2:
            self.say("至少需要两名玩家档案，请先在系统配置中创建玩家。")
            return
        game_type = self.choose_game_type()
        if game_type is None:
            return
        self.say("请选择玩家1：")
        player1 = self.choose_player("玩家1编号 (0 取消): ")
        if player1 is None:
            return
        self.say("请选择玩家2：")
        player2 = self.choose_player("玩家2编号 (0 取消): ", exclude=player1)
        if player2 is None:
            return
        game = self.create_game(game_type, player1, player2)
        self.play(game)

    def continue_battle(self):
        unfinished = self.db.list_unfinished_battles()
        if not unfinished:
            self.say("没有可继续的未完成对局。")
            return
        for index, battle in enumerate(unfinished, 1):
            cached = len(self.db.get_cached_moves(battle["battle_id"]))
            self.say(f"  {index}. [#{battle['battle_id']}] {battle['game_type']} "
                     f"{battle['player1_name'] or battle['player1_id']} vs "
                     f"{battle['player2_name'] or battle['player2_id']} "
                     f"已走 {cached} 手 开始于 {format_time(battle['start_time'])}")
        choice = self.ask_choice("请选择要继续的对局编号 (0 返回): ", 0, len(unfinished))
        if choice == 0:
            return
        battle = unfinished[choice - 1]
        player1 = self.players.get_player(battle["player1_id"]) or Player(
            battle["player1_id"], battle["player1_name"] or battle["player1_id"])
        player2 = self.players.get_player(battle["player2_id"]) or Player(
            battle["player2_id"], battle["player2_name"] or battle["player2_id"])
        game = self.create_game(battle["game_type"], player1, player2)
        try:
            game.resume(battle["battle_id"], self.db.get_cached_moves(battle["battle_id"]))
        except ValueError as error:
            self.say(f"无法恢复该对局：{error}")
            return
        self.say("对局已恢复。")
        self.play(game)

    def play(self, game):
        self.say(f"对局开始：{game.player1.name} vs {game.player2.name}")
        result = game.run(self.inp, self.out)
        if result == "finished":
            self.say(f"对局已结束，记录编号 #{game.game_id}。")
        else:
            self.say("对局已暂存，可在 Continue Battle 中继续。")

    # ---------------------------------------------------------- history
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            self.say("暂无历史对局记录。")
            return
        self.say("ID   类型      玩家1          玩家2          开始时间             结束时间             "
                 "手数  结果        胜者        状态")
        for b in battles:
            self.say(f"{b['battle_id']:<4} {b['game_type']:<9} {str(b['player1_name'] or b['player1_id']):<14} "
                     f"{str(b['player2_name'] or b['player2_id']):<14} {format_time(b['start_time']):<20} "
                     f"{format_time(b['end_time']):<20} {b['total_moves']:<5} "
                     f"{str(b['victory_result'] or '-'):<12} {str(b['winner_name'] or '-'):<11} {b['status']}")
        raw = self.ask("输入对局 ID 查看详情（直接回车返回）: ")
        if not raw.isdigit():
            return
        battle = self.db.get_battle(int(raw))
        if battle is None:
            self.say("未找到该对局。")
            return
        self.say(f"对局 #{battle['battle_id']} 走法序列：{battle['key_move_sequence'] or '-'}")
        for log in self.db.get_operation_logs(battle["battle_id"]):
            self.say(f"  [{format_time(log['timestamp'])}] {log['action']} {log['details']}")

    # --------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            self.say("")
            self.say("---------- Data Analysis Center ----------")
            self.say("  1. 7-day battle frequency ranking")
            self.say("  2. Win rate statistics")
            self.say("  3. Opening patterns & heatmap")
            self.say("  4. Export analysis to CSV")
            self.say("  0. Back")
            choice = self.ask_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self.show_ranking()
            elif choice == 2:
                self.show_win_rate()
            elif choice == 3:
                self.show_opening()
            elif choice == 4:
                self.export_analysis()

    def show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        self.say("7 日对战频次排行（滑动窗口）：")
        if not ranking:
            self.say("暂无玩家数据。")
            return
        for position, (name, count) in enumerate(ranking, 1):
            self.say(f"  {position}. {name}: {count} 场")

    def show_win_rate(self):
        player = self.choose_player("请选择玩家编号 (0 取消): ")
        if player is None:
            return
        self.say("选择棋类：0. 全部  1. 五子棋  2. 中国象棋")
        choice = self.ask_choice("请输入编号: ", 0, 2)
        game_type = {0: None, 1: "gomoku", 2: "xiangqi"}[choice]
        self.say(f"{player.name} 总胜率：{self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            self.say(f"按{'周' if period == 'weekly' else '月'}统计：")
            if not stats:
                self.say("  暂无数据")
            for key, rate in stats.items():
                self.say(f"  {key}: {rate:.2%}")
        self.say("按对手等级统计：")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not levels:
            self.say("  暂无数据")
        for level, rate in levels.items():
            self.say(f"  {level}: {rate:.2%}")

    def show_opening(self):
        self.say("选择棋类：1. 五子棋  2. 中国象棋")
        choice = self.ask_choice("请输入编号: ", 1, 2)
        game_type = GAME_TYPE_BY_CHOICE[choice]
        patterns = self.analytics.get_opening_patterns(game_type)
        self.say("高频开局序列（PrefixSpan，支持度 ≥ 20%）：")
        if not patterns:
            self.say("  暂无足够的已完成对局数据。")
        for sequence, support in patterns[:20]:
            self.say(f"  {sequence}  (support {support:.2%})")
        self.say(self.analytics.build_opening_heatmap(game_type))

    def export_analysis(self):
        path = self.ask("导出路径（默认 analysis_export.csv）: ") or "analysis_export.csv"
        try:
            self.analytics.export_csv(path, days=7)
            self.say(f"分析结果已导出到：{path}")
        except OSError as error:
            self.say(f"导出失败：{error}")

    # ------------------------------------------------------ configuration
    def system_configuration(self):
        while True:
            self.say("")
            self.say("---------- System Configuration ----------")
            self.say("  1. 管理玩家档案")
            self.say(f"  2. 棋盘显示样式（当前：{self.config.display_style}）")
            self.say("  3. 清空所有数据并恢复默认")
            self.say("  0. 返回")
            choice = self.ask_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self.manage_players()
            elif choice == 2:
                self.choose_display_style()
            elif choice == 3:
                self.clear_all_data()

    def manage_players(self):
        while True:
            players = self.players.list_players()
            self.say("---------- 玩家档案 ----------")
            if not players:
                self.say("  （暂无玩家）")
            for index, player in enumerate(players, 1):
                self.say(f"  {index}. {player.name} ({player.player_id})")
            self.say(f"已有 {len(players)} / 上限 {self.config.max_player_profiles}")
            self.say("  c. 创建玩家   d. 删除玩家   0. 返回")
            raw = self.ask("请选择: ").lower()
            if raw == "0":
                return
            if raw == "c":
                name = self.ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self.say("创建失败：名称为空、过长或重复，或已达到玩家档案上限。")
                else:
                    self.say(f"已创建玩家 {player.name} ({player.player_id})")
            elif raw == "d":
                if not players:
                    self.say("没有可删除的玩家。")
                    continue
                index = self.ask_choice("请输入要删除的玩家编号 (0 取消): ", 0, len(players))
                if index == 0:
                    continue
                target = players[index - 1]
                if self.players.delete_player(target.player_id):
                    self.say(f"已删除玩家 {target.name}。")
            else:
                self.say("输入无效，请重新选择。")

    def choose_display_style(self):
        self.say(f"当前显示样式：{self.config.display_style}")
        self.say("  1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = self.ask_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        style = STYLE_BY_CHOICE[choice]
        if self.config.set_display_style(style) and style in DISPLAY_STYLES:
            self.save_config()
            self.say(f"显示样式已切换为 {style}。")

    def clear_all_data(self):
        self.say("警告：此操作将删除所有玩家、对局记录、日志并恢复默认设置。")
        if self.ask("请输入 YES 确认: ") != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self.save_config()
        self.say("所有数据已清空，系统已恢复默认状态。")
