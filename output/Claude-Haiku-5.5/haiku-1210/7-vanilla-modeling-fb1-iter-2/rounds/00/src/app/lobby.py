"""Main game lobby: menus, battle entry, history viewing, analysis and configuration."""
import os
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_DATA_DIR, DISPLAY_STYLES

MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_LABELS = {"ongoing": "进行中", "finished": "已结束", "abandoned": "已放弃"}
RESULT_LABELS = {
    "five_in_row": "五连获胜",
    "forfeit": "认输",
    "checkmate": "将死",
    "stalemate": "困毙",
    "draw_move_limit": "步数上限和棋",
    "draw": "和棋",
}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class _ExitRequested(Exception):
    """Raised when the input stream is closed and the system should exit."""


class GameLobby:
    """Command line lobby that dispatches the five main menu functions."""

    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.menu_options = list(MAIN_MENU)
        self.selected_option = 0
        self._input = input_func
        self._output = output_func
        self.running = False

    # ----------------------------------------------------------- helpers
    def _say(self, text=""):
        self._output(text)

    def _ask(self, prompt):
        try:
            return self._input(prompt)
        except (EOFError, KeyboardInterrupt):
            raise _ExitRequested()

    def _read_number(self, prompt, minimum, maximum):
        raw = self._ask(prompt).strip()
        if not raw.isdigit():
            self._say("输入无效，请输入数字选项。")
            return None
        value = int(raw)
        if value < minimum or value > maximum:
            self._say(f"无效选择，请输入 {minimum} 至 {maximum} 之间的数字。")
            return None
        return value

    @staticmethod
    def _fmt_time(timestamp):
        if timestamp is None:
            return "-"
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")

    def _print_players(self, players):
        for index, player in enumerate(players, start=1):
            self._say(f"  {index}. {player.name} (ID: {player.player_id})")

    def _pick_player(self, players, prompt, exclude=None):
        while True:
            raw = self._ask(prompt).strip()
            if raw == "0":
                return None
            if not raw.isdigit() or not (1 <= int(raw) <= len(players)):
                self._say("输入无效，请输入列表中的玩家编号。")
                continue
            player = players[int(raw) - 1]
            if exclude is not None and player.player_id == exclude:
                self._say("两名玩家不能相同，请重新选择。")
                continue
            return player

    # ----------------------------------------------------------- main loop
    def run(self):
        self.running = True
        self._say("=" * 44)
        self._say("  欢迎使用棋类对战与数据统计系统")
        self._say("=" * 44)
        try:
            self._report_unfinished()
            while self.running:
                self._show_main_menu()
                choice = self._read_number("请输入功能编号: ", 1, len(self.menu_options))
                if choice is None:
                    continue
                self.selected_option = choice - 1
                self._dispatch(choice)
        except _ExitRequested:
            self._say("")
        self._say("感谢使用，再见！")

    def _show_main_menu(self):
        self._say("\n========== 主菜单 ==========")
        for index, option in enumerate(self.menu_options, start=1):
            self._say(f"  {index}. {option}")

    def _dispatch(self, choice):
        if choice == 1:
            self.start_new_battle()
        elif choice == 2:
            self.continue_battle()
        elif choice == 3:
            self.view_history()
        elif choice == 4:
            self.analysis_center()
        elif choice == 5:
            self.running = False

    def _report_unfinished(self):
        record = self.db_manager.get_unfinished_game()
        if record is not None:
            label = GAME_LABELS.get(record["game_type"], record["game_type"])
            moves = record["total_moves"]
            self._say(f"检测到未完成的对局 (编号 {record['id']}, {label}, 已进行 {moves} 手)，可通过“继续对局”恢复。")

    # ----------------------------------------------------------- battles
    def start_new_battle(self):
        while True:
            self._say("\n--- 开始新对局 ---")
            self._say("  1. 五子棋  2. 中国象棋  3. 玩家管理  4. 系统设置  0. 返回")
            choice = self._read_number("请选择: ", 0, 4)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 3:
                self.manage_players()
                continue
            if choice == 4:
                self.system_settings()
                continue
            game_type = "gomoku" if choice == 1 else "xiangqi"
            pair = self._choose_two_players()
            if pair is None:
                return
            game_cls = GAME_CLASSES[game_type]
            game = game_cls(pair[0], pair[1], self.db_manager, self.config_manager)
            game.run(input_func=self._input, output_func=self._output)
            return

    def _choose_two_players(self):
        players = self.players.list_players()
        if len(players) < 2:
            self._say("至少需要 2 名玩家，请先在“玩家管理”中创建玩家。")
            return None
        self._print_players(players)
        first = self._pick_player(players, "请选择玩家1编号（0 取消）: ")
        if first is None:
            return None
        second = self._pick_player(players, "请选择玩家2编号（0 取消）: ", exclude=first.player_id)
        if second is None:
            return None
        return first, second

    def continue_battle(self):
        record = self.db_manager.get_unfinished_game()
        if record is None:
            self._say("没有可继续的未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        game_cls = GAME_CLASSES.get(record["game_type"])
        if player1 is None or player2 is None or game_cls is None:
            self._say("对局玩家信息缺失，无法恢复该对局。")
            self.db_manager.abandon_game(record["id"])
            return
        game = game_cls(player1, player2, self.db_manager, self.config_manager)
        notations = record["move_sequence"].split()
        try:
            game.resume(record["id"], record["start_time"], notations)
        except ValueError:
            self._say("对局数据损坏，无法恢复，该对局已标记为放弃。")
            self.db_manager.abandon_game(record["id"])
            return
        self._say(f"已恢复对局 #{record['id']}，共 {len(notations)} 手。")
        game.run(input_func=self._input, output_func=self._output)

    # ----------------------------------------------------------- history
    def view_history(self):
        games = list(reversed(self.db_manager.list_games()))
        if not games:
            self._say("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        for game in games:
            name1 = names.get(game["player1_id"], "已删除玩家")
            name2 = names.get(game["player2_id"], "已删除玩家")
            if game["winner_id"]:
                winner = names.get(game["winner_id"], "已删除玩家")
            elif game["status"] == "finished":
                winner = "和棋"
            else:
                winner = "-"
            result = RESULT_LABELS.get(game["victory_result"], game["victory_result"] or "-")
            self._say(f"--- 对局 #{game['id']} ---")
            self._say(f"  棋种: {GAME_LABELS.get(game['game_type'], game['game_type'])}")
            self._say(f"  玩家: {name1}({game['player1_id']}) vs {name2}({game['player2_id']})")
            self._say(f"  开始: {self._fmt_time(game['start_time'])}  结束: {self._fmt_time(game['end_time'])}")
            self._say(f"  总步数: {game['total_moves']}  状态: {STATUS_LABELS.get(game['status'], game['status'])}")
            self._say(f"  胜者: {winner}  结果: {result}")
            self._say(f"  关键走法: {game['key_moves'] or '-'}")

    # ----------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            self._say("\n--- 数据分析中心 ---")
            self._say("  1. 七日对战频率排名  2. 胜率统计  3. 开局热力图")
            self._say("  4. 高频走法序列      5. 导出CSV   0. 返回")
            choice = self._read_number("请选择: ", 0, 5)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self.show_frequency_ranking()
            elif choice == 2:
                self.show_win_rates()
            elif choice == 3:
                self._say(self.analytics.build_opening_heatmap())
            elif choice == 4:
                self.show_patterns()
            elif choice == 5:
                self.export_menu()

    def show_frequency_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        self._say("--- 七日对战频率排名（滑动窗口） ---")
        for index, (name, count) in enumerate(ranking, start=1):
            self._say(f"  {index}. {name}  {count} 场")

    def show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self._say("暂无玩家数据。")
            return
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id)
            self._say(f"--- {player.name} 总胜率: {rate:.2%} ---")
            for label, period_rate, total in self.analytics.get_win_rate_by_period(player.player_id, "weekly"):
                self._say(f"    周 {label}: {period_rate:.2%} ({total} 场)")
            for level, level_rate, total in self.analytics.get_win_rate_by_opponent_level(player.player_id):
                self._say(f"    对手水平 {level}: {level_rate:.2%} ({total} 场)")

    def show_patterns(self):
        patterns = self.analytics.mine_frequent_sequences()
        if not patterns:
            self._say("暂无满足支持度阈值的高频走法序列。")
            return
        for index, (sequence, support) in enumerate(patterns, start=1):
            self._say(f"  {index}. {sequence}  (支持度 {support})")

    def export_menu(self):
        self._say("1. 活跃度排名  2. 胜率统计  3. 高频走法序列  0. 返回")
        choice = self._read_number("请选择导出内容: ", 0, 3)
        if choice is None or choice == 0:
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        kinds = {1: "activity", 2: "win_rate", 3: "patterns"}
        default_path = os.path.join(DEFAULT_DATA_DIR, "exports", f"{kinds[choice]}_{stamp}.csv")
        raw_path = self._ask(f"请输入导出路径（回车使用 {default_path}）: ").strip()
        path = raw_path or default_path
        try:
            if choice == 1:
                result = self.analytics.export_activity_csv(path)
            elif choice == 2:
                result = self.analytics.export_win_rate_csv(path)
            else:
                result = self.analytics.export_pattern_csv(path)
        except OSError as error:
            self._say(f"导出失败: {error}")
            return
        self._say(f"导出成功: {result}")

    # ----------------------------------------------------------- management
    def manage_players(self):
        while True:
            self._say("\n--- 玩家管理（最多 10 名） ---")
            self._say("  1. 创建玩家  2. 删除玩家  3. 查看玩家  0. 返回")
            choice = self._read_number("请选择: ", 0, 3)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                name = self._ask("请输入玩家ID/名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._say("创建失败：名称为空、重复，或已达到玩家数量上限(10)。")
                else:
                    self._say(f"玩家 {player.name} 创建成功 (ID: {player.player_id})")
            elif choice == 2:
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                    continue
                self._print_players(players)
                target = self._pick_player(players, "请选择要删除的玩家编号（0 取消）: ")
                if target is None:
                    continue
                if self.players.delete_player(target.player_id):
                    self._say(f"玩家 {target.name} 已删除。")
                else:
                    self._say("删除失败。")
            elif choice == 3:
                players = self.players.list_players()
                if not players:
                    self._say("暂无玩家。")
                else:
                    self._print_players(players)

    def system_settings(self):
        while True:
            self._say("\n--- 系统设置 ---")
            self._say(f"  当前棋盘显示样式: {STYLE_LABELS.get(self.config_manager.get_display_style())}")
            self._say("  1. 切换显示样式  2. 清空所有数据  0. 返回")
            choice = self._read_number("请选择: ", 0, 2)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._say("  1. 紧凑  2. 标准  3. 扩展")
                style_choice = self._read_number("请选择样式: ", 1, 3)
                if style_choice is None:
                    continue
                style = DISPLAY_STYLES[style_choice - 1]
                if self.config_manager.set_display_style(style):
                    self._say(f"显示样式已切换为: {STYLE_LABELS[style]}")
            elif choice == 2:
                confirm = self._ask("此操作将清空所有对局和玩家数据并恢复默认设置，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db_manager.clear_all_data()
                    self.config_manager.reset_to_defaults()
                    self._say("所有数据已清空，系统已恢复默认状态。")
                else:
                    self._say("已取消清空操作。")
