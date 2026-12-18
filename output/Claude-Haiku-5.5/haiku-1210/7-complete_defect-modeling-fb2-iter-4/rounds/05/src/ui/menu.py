"""Command line menus: main lobby, battle setup, history, analysis and system configuration."""

import datetime
import os

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (DATA_DIR, DEFAULT_DB_PATH, DISPLAY_STYLE_NAMES, DISPLAY_STYLES,
                          ConfigManager)
from data.database import DatabaseManager as _DB  # noqa: F401  (kept for type clarity)

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束", "abandoned": "已放弃"}
MAIN_MENU_ITEMS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
MAIN_MENU_VALID = ["1", "2", "3", "4", "5"]


class MenuExit(Exception):
    """Raised when the input stream is closed and the program must stop."""


def format_timestamp(value):
    if value is None:
        return "-"
    return datetime.datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S")


class MainMenu:
    """Main game lobby and all sub-menus."""

    def __init__(self, db_manager=None, config_manager=None, input_func=None, output_func=None):
        self.config_manager = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(DEFAULT_DB_PATH)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.input_func = input_func or input
        self.output_func = output_func or print

    # ----- basic I/O -----
    def say(self, text=""):
        self.output_func(text)

    def ask(self, prompt=""):
        try:
            return self.input_func(prompt)
        except (EOFError, KeyboardInterrupt):
            raise MenuExit() from None

    def _read_choice(self, prompt, valid):
        while True:
            text = self.ask(prompt).strip()
            if text in valid:
                return text
            self.say("输入无效，请输入菜单中列出的有效编号。")

    def _attach(self, game):
        game.input_func = self.input_func
        game.output_func = self.output_func
        return game

    def _player_names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    # ----- lobby -----
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._show_main_menu()
                choice = self._read_choice("请输入功能编号: ", MAIN_MENU_VALID)
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    break
        except MenuExit:
            self.say("")
        finally:
            self.db.close()
        self.say("系统已退出，未完成的对局已自动保存，感谢使用！")

    def _show_main_menu(self):
        self.say("")
        self.say("==============================")
        self.say("     棋类对战与数据分析系统")
        self.say("==============================")
        for index, item in enumerate(MAIN_MENU_ITEMS, start=1):
            self.say(f"  {index}. {item}")
        self.say("------------------------------")

    def _report_unfinished(self):
        count = len(self.db.list_games(status=DatabaseManager.STATUS_ONGOING))
        if count:
            self.say(f"检测到 {count} 场未完成的对局，可在『继续对局』中恢复。")

    # ----- player selection -----
    def _choose_player(self, prompt, exclude=None):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家，请先在『玩家管理』中创建玩家。")
            return None
        for index, player in enumerate(players, start=1):
            self.say(f"  {index}. {player.player_id}  {player.name}")
        while True:
            text = self.ask(prompt).strip()
            if text == "0":
                return None
            chosen = None
            if text.isdigit() and 1 <= int(text) <= len(players):
                chosen = players[int(text) - 1]
            else:
                chosen = next((p for p in players if p.player_id.upper() == text.upper()), None)
            if chosen is None:
                self.say("输入无效，请输入列表中的编号或玩家ID（0 取消）。")
                continue
            if exclude is not None and chosen == exclude:
                self.say("该玩家已被选为对手，请选择其他玩家。")
                continue
            return chosen

    def _ask_game_type(self, allow_all=True):
        prompt = "请选择游戏类型: 1-五子棋 2-中国象棋"
        valid = ["1", "2"]
        if allow_all:
            prompt += " 0-全部"
            valid.append("0")
        self.say(prompt)
        choice = self._read_choice("请选择: ", valid)
        if choice == "0":
            return None
        return "gomoku" if choice == "1" else "xiangqi"

    # ----- start new battle -----
    def start_new_battle(self):
        while True:
            self.say("")
            self.say("== 开始新对局 ==")
            self.say("  1. 开始新对局")
            self.say("  2. 玩家管理")
            self.say("  3. 系统配置")
            self.say("  0. 返回主菜单")
            choice = self._read_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._new_match()
            elif choice == "2":
                self._player_management()
            else:
                self._system_config()

    def _new_match(self):
        self.say("请选择游戏: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice("请选择: ", ["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        if len(self.players.list_players()) < 2:
            self.say("至少需要两名玩家，请先在『玩家管理』中创建玩家。")
            return
        self.say("请选择先手玩家（五子棋执黑，象棋执红）:")
        first = self._choose_player("请输入玩家编号或ID (0取消): ")
        if first is None:
            return
        self.say("请选择对手:")
        second = self._choose_player("请输入玩家编号或ID (0取消): ", exclude=first)
        if second is None:
            return
        game = self._attach(GAME_CLASSES[game_type](first, second, self.db, self.config_manager))
        self.say(f"开始{GAME_NAMES[game_type]}对局: {first.name} vs {second.name}")
        game.run()

    # ----- continue battle -----
    def continue_battle(self):
        records = self.db.list_games(status=DatabaseManager.STATUS_ONGOING)
        if not records:
            self.say("当前没有未完成的对局。")
            return
        names = self._player_names()
        for index, record in enumerate(records, start=1):
            self.say(f"  {index}. [{GAME_NAMES.get(record['game_type'], record['game_type'])}] "
                     f"对局#{record['game_id']}  {names.get(record['player1_id'], record['player1_id'])} "
                     f"vs {names.get(record['player2_id'], record['player2_id'])}  "
                     f"已走 {record['total_moves']} 手  开始于 {format_timestamp(record['start_time'])}")
        valid = ["0"] + [str(i) for i in range(1, len(records) + 1)]
        choice = self._read_choice("请选择要继续的对局编号 (0取消): ", valid)
        if choice == "0":
            return
        record = records[int(choice) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self.say("该对局的玩家已被删除，无法恢复。")
            return
        game_class = GAME_CLASSES[record["game_type"]]
        game = self._attach(game_class(player1, player2, self.db, self.config_manager,
                                       game_id=record["game_id"]))
        moves = record["move_sequence"].split()
        if not game.load_notations(moves):
            self.say("对局记录无法还原，已标记为放弃。")
            self.db.abandon_game(record["game_id"])
            return
        self.say("对局已恢复。")
        game.run()

    # ----- history -----
    def view_history(self):
        records = self.db.list_games()
        if not records:
            self.say("暂无历史对局记录。")
            return
        names = self._player_names()
        self.say("编号  类型     玩家1        玩家2        开始时间             结束时间             步数  结果        状态")
        for record in records:
            p1 = names.get(record["player1_id"], record["player1_id"])
            p2 = names.get(record["player2_id"], record["player2_id"])
            if record["status"] == DatabaseManager.STATUS_ONGOING:
                outcome = "进行中"
            elif record["winner_id"]:
                outcome = f"{names.get(record['winner_id'], record['winner_id'])} 胜"
            elif record["status"] == DatabaseManager.STATUS_ABANDONED:
                outcome = "-"
            else:
                outcome = "平局"
            self.say(f"{record['game_id']:<6}{GAME_NAMES.get(record['game_type'], record['game_type']):<9}"
                     f"{p1:<13}{p2:<13}{format_timestamp(record['start_time']):<21}"
                     f"{format_timestamp(record['end_time']):<21}{record['total_moves']:<6}"
                     f"{outcome:<12}{STATUS_NAMES.get(record['status'], record['status'])}")
            if record["key_move_sequence"]:
                self.say(f"        关键走法: {record['key_move_sequence']}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self.say("")
            self.say("== 数据分析中心 ==")
            self.say("  1. 近7天对局活跃度排名")
            self.say("  2. 玩家胜率统计（按游戏类型）")
            self.say("  3. 玩家胜率统计（按周/月时间段）")
            self.say("  4. 玩家胜率统计（按对手等级）")
            self.say("  5. 开局高频走法与热力图")
            self.say("  6. 导出分析结果（CSV）")
            self.say("  0. 返回主菜单")
            choice = self._read_choice("请选择: ", ["0", "1", "2", "3", "4", "5", "6"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_period_win_rate()
            elif choice == "4":
                self._show_level_win_rate()
            elif choice == "5":
                self._show_opening_analysis()
            else:
                self._export_analysis()

    def _show_activity_ranking(self):
        entries = self.analytics.get_activity_ranking_entries(7)
        if not entries:
            self.say("近7天暂无对局记录。")
            return
        for entry in entries:
            self.say(f"第{entry['rank']}名  {entry['name']}({entry['player_id']})  "
                     f"近7天对局 {entry['battle_count']} 场")

    def _show_win_rate(self):
        player = self._choose_player("请选择玩家编号或ID (0取消): ")
        if player is None:
            return
        game_type = self._ask_game_type(allow_all=True)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self.say(f"{player.name} 胜率: {rate * 100:.2f}%")

    def _ask_period(self):
        choice = self._read_choice("请选择时间段: 1-按周 2-按月: ", ["1", "2"])
        return "weekly" if choice == "1" else "monthly"

    def _show_period_win_rate(self):
        player = self._choose_player("请选择玩家编号或ID (0取消): ")
        if player is None:
            return
        period = self._ask_period()
        game_type = self._ask_game_type(allow_all=True)
        rates = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
        if not rates:
            self.say("暂无已结束的对局数据。")
            return
        for label, rate in rates.items():
            self.say(f"  {label}: {rate * 100:.2f}%")

    def _show_level_win_rate(self):
        player = self._choose_player("请选择玩家编号或ID (0取消): ")
        if player is None:
            return
        game_type = self._ask_game_type(allow_all=True)
        rates = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not rates:
            self.say("暂无已结束的对局数据。")
            return
        for level, rate in rates.items():
            self.say(f"  对手等级 {level}: 胜率 {rate * 100:.2f}%")

    def _show_opening_analysis(self):
        game_type = self._ask_game_type(allow_all=False)
        patterns = self.analytics.get_opening_patterns(game_type)
        self.say("高频开局序列（前20）:")
        if not patterns:
            self.say("  暂无足够的对局数据。")
        for pattern in patterns[:20]:
            self.say(f"  {pattern['sequence']}  次数={pattern['frequency']}  "
                     f"支持度={pattern['support'] * 100:.2f}%")
        heatmap = self.analytics.get_opening_heatmap(game_type)
        self.say("开局热力图:")
        self.say(heatmap["asciiRepresentation"])

    def _export_analysis(self):
        self.say("  1. 近7天活跃度排名  2. 玩家胜率（按月）  3. 开局高频序列  0. 取消")
        choice = self._read_choice("请选择导出内容: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        export_dir = os.path.join(DATA_DIR, "exports")
        if choice == "1":
            path = self.analytics.export_activity_ranking(
                os.path.join(export_dir, f"activity_ranking_{stamp}.csv"))
        elif choice == "2":
            player = self._choose_player("请选择玩家编号或ID (0取消): ")
            if player is None:
                return
            path = self.analytics.export_win_rate(
                player.player_id, os.path.join(export_dir, f"win_rate_{stamp}.csv"), "monthly")
        else:
            game_type = self._ask_game_type(allow_all=False)
            path = self.analytics.export_opening_patterns(
                game_type, os.path.join(export_dir, f"opening_{game_type}_{stamp}.csv"))
        self.say(f"分析结果已导出: {path}")

    # ----- player management -----
    def _player_management(self):
        while True:
            self.say("")
            self.say("== 玩家管理 ==")
            self.say("  1. 创建玩家")
            self.say("  2. 删除玩家")
            self.say("  3. 查看玩家")
            self.say("  0. 返回")
            choice = self._read_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                name = self.ask("请输入玩家名称（1-12个非空白字符）: ")
                player = self.players.create_player(name)
                if player:
                    self.say(f"创建成功: {player.player_id} {player.name}")
                else:
                    self.say("创建失败: 名称为空、包含空白、过长或已存在。")
            elif choice == "2":
                player = self._choose_player("请输入要删除的玩家编号或ID (0取消): ")
                if player is None:
                    continue
                if self.players.delete_player(player.player_id):
                    self.say(f"已删除玩家 {player.name}。")
                else:
                    self.say("删除失败。")
            else:
                players = self.players.list_players()
                if not players:
                    self.say("暂无玩家。")
                for player in players:
                    self.say(f"  {player.player_id}  {player.name}")

    # ----- system configuration -----
    def _system_config(self):
        while True:
            current = self.config_manager.get_display_style()
            self.say("")
            self.say("== 系统配置 ==")
            self.say(f"  当前棋盘显示样式: {DISPLAY_STYLE_NAMES.get(current, current)}")
            self.say("  1. 切换棋盘显示样式")
            self.say("  2. 清空所有数据并恢复默认设置")
            self.say("  0. 返回")
            choice = self._read_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                self.say("  1. 紧凑模式  2. 标准模式  3. 扩展模式")
                index = self._read_choice("请选择显示样式: ", ["1", "2", "3"])
                style = DISPLAY_STYLES[int(index) - 1]
                if self.config_manager.set_display_style(style):
                    self.say(f"已切换为{DISPLAY_STYLE_NAMES[style]}。")
                else:
                    self.say("切换失败。")
            else:
                confirm = self.ask("此操作将删除所有玩家与对局数据，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all()
                    self.config_manager.reset_to_default()
                    self.say("所有数据已清空，系统已恢复默认状态。")
                else:
                    self.say("已取消清空操作。")
