"""Command-line lobby: main menu, battles, history, analysis and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ANALYSIS_EXPORT_PATH, STYLES, ConfigManager

INVALID_CHOICE_MSG = "输入无效，请输入菜单中列出的数字选项。"
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    """Top-level interactive menu controller."""

    def __init__(self, db_manager, config_manager=None, player_manager=None, analytics=None):
        self.db = db_manager
        self.config = config_manager or ConfigManager()
        self.players = player_manager or PlayerManager(db_manager)
        self.analytics = analytics or AnalyticsCenter(db_manager)
        self.input_func = input
        self.output_func = print

    # ----- io helpers -----
    def _out(self, text=""):
        self.output_func(text)

    def _ask(self, prompt):
        try:
            return self.input_func(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            self._out("")
            raise SystemExit(0)

    def _read_choice(self, prompt, options):
        """Repeat until the user enters one of the valid option strings."""
        while True:
            raw = self._ask(prompt)
            if raw in options:
                return raw
            self._out(INVALID_CHOICE_MSG)

    def _player_name(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"已删除玩家#{player_id}"

    # ----- main loop -----
    def run(self):
        self._check_unfinished()
        while True:
            self._show_main_menu()
            choice = self._ask("请输入选项编号: ").lower()
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self._out("已退出系统，未完成的对局已保存，可在下次'继续对局'中恢复。")
                break
            elif choice == "s":
                self.system_config()
            else:
                self._out(INVALID_CHOICE_MSG)

    def _show_main_menu(self):
        self._out("")
        self._out("==========  棋类对战与数据统计系统  ==========")
        self._out("1. 开始新对局")
        self._out("2. 继续对局")
        self._out("3. 查看历史数据")
        self._out("4. 数据分析中心")
        self._out("5. 退出系统")
        self._out("(输入 s 进入系统设置)")

    def _check_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            self._out(f"检测到 {len(unfinished)} 局未完成的对局，可通过'继续对局'恢复。")

    # ----- battles -----
    def start_new_battle(self):
        self._out("请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice("请输入选项编号: ", ("0", "1", "2"))
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"

        player1 = self._select_player("选择玩家一", None)
        if player1 is None:
            return
        player2 = self._select_player("选择玩家二", player1)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        self._play(game)

    def _select_player(self, title, exclude):
        while True:
            self._out(f"--- {title} ---")
            for player in self.players.list_players():
                self._out(f"  [{player.player_id}] {player.name}")
            raw = self._ask("输入玩家ID选择，N 新建玩家，0 返回: ")
            if raw == "0":
                return None
            if raw.lower() == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._out("玩家名称无效或已存在（最长20个字符）。")
                    continue
                self._out(f"已创建玩家：{player.name} (ID {player.player_id})")
                if exclude is not None and player == exclude:
                    continue
                return player
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    self._out("未找到该玩家ID。")
                    continue
                if exclude is not None and player == exclude:
                    self._out("两名玩家不能相同。")
                    continue
                return player
            self._out(INVALID_CHOICE_MSG)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _play(self, game):
        result = game.play()
        if result == "suspended":
            self._out("对局已保存为未完成状态。")
        else:
            self._out("对局已结束并记录。")

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self._out("当前没有未完成的对局。")
            return
        self._out("--- 未完成的对局 ---")
        for index, row in enumerate(unfinished, 1):
            self._out(f"  {index}. [{row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])}  "
                      f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])}  "
                      f"已走 {row['total_moves']} 步  开始于 {_format_time(row['start_time'])}")
        valid = ["0"] + [str(i) for i in range(1, len(unfinished) + 1)]
        choice = self._read_choice("选择要继续的对局编号(0返回): ", valid)
        if choice == "0":
            return
        row = unfinished[int(choice) - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            self._out("该对局的玩家信息已不存在，无法恢复。")
            return
        game = self._create_game(row["game_type"], player1, player2)
        try:
            game.restore(row["game_id"], row["move_sequence"])
        except ValueError as exc:
            self._out(f"对局数据恢复失败：{exc}")
            return
        game.start_time = row["start_time"]
        self._out("对局已恢复。")
        self._play(game)

    # ----- history -----
    def view_history(self):
        games = self.db.get_games()
        if not games:
            self._out("暂无历史对局记录。")
            return
        self._out("ID | 类型 | 玩家一 | 玩家二 | 开始时间 | 结束时间 | 总步数 | 胜者 | 状态 | 关键走法")
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] is not None else "-"
            sequence = g["move_sequence"] or ""
            if len(sequence) > 40:
                sequence = sequence[:37] + "..."
            self._out(f"{g['game_id']} | {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                      f"{self._player_name(g['player1_id'])} | {self._player_name(g['player2_id'])} | "
                      f"{_format_time(g['start_time'])} | {_format_time(g['end_time'])} | "
                      f"{g['total_moves']} | {winner} | "
                      f"{'已结束' if g['status'] == 'finished' else '未完成'} | {sequence}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            self._out("--- 数据分析中心 ---")
            self._out("1. 近7天对局频率排名")
            self._out("2. 胜率统计")
            self._out("3. 开局热力图与高频走法序列")
            self._out("4. 导出分析结果为CSV")
            self._out("0. 返回")
            choice = self._read_choice("请输入选项编号: ", ("0", "1", "2", "3", "4"))
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self._out("近7天没有对局记录。")
            return
        self._out("近7天对局频率排名：")
        for index, (name, count) in enumerate(ranking, 1):
            self._out(f"  {index}. {name}  对局次数: {count}")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            self._out("暂无玩家。")
            return
        for player in players:
            self._out(f"  [{player.player_id}] {player.name}")
        raw = self._ask("输入玩家ID查看胜率(0返回): ")
        if raw == "0":
            return
        if not raw.isdigit() or self.players.get_player(int(raw)) is None:
            self._out("未找到该玩家ID。")
            return
        player_id = int(raw)
        for game_type in (None, "gomoku", "xiangqi"):
            label = GAME_NAMES.get(game_type, "全部")
            rate = self.analytics.get_win_rate(player_id, game_type)
            battles, wins = self.analytics.get_player_stats(player_id, game_type)
            self._out(f"{label}: 胜率 {rate:.2%} （{wins}/{battles}）")
        for period in ("week", "month"):
            self._out(f"按{'周' if period == 'week' else '月'}统计：")
            for key, rate in self.analytics.get_win_rate_by_period(player_id, period).items():
                self._out(f"  {key}: {rate:.2%}")
        self._out("按对手等级统计（beginner<5场, intermediate<20场, advanced>=20场）：")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player_id).items():
            self._out(f"  {level}: {rate:.2%}")

    def _show_heatmap(self):
        self._out(self.analytics.get_opening_heatmap())
        sequences = self.analytics.get_frequent_sequences(game_type="gomoku", min_support=2)
        if not sequences:
            self._out("暂无满足最小支持度的高频走法序列。")
            return
        self._out("高频开局走法序列（PrefixSpan）：")
        for pattern, support in sequences[:20]:
            self._out(f"  {' -> '.join(pattern)}  支持度: {support}")

    def _export(self):
        raw = self._ask(f"导出路径(回车使用默认 {ANALYSIS_EXPORT_PATH}): ")
        path = raw or ANALYSIS_EXPORT_PATH
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            self._out(f"导出失败：{exc}")
            return
        self._out(f"分析结果已导出至：{os.path.abspath(path)}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            self._out("--- 系统设置 ---")
            self._out("1. 玩家管理")
            self._out("2. 棋盘显示样式切换")
            self._out("3. 清空所有系统数据")
            self._out("0. 返回")
            choice = self._read_choice("请输入选项编号: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()

    def _manage_players(self):
        while True:
            self._out("--- 玩家管理 ---")
            for player in self.players.list_players():
                self._out(f"  [{player.player_id}] {player.name}")
            self._out("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_choice("请输入选项编号: ", ("0", "1", "2"))
            if choice == "0":
                return
            if choice == "1":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                self._out("创建成功。" if player else "玩家名称无效或已存在。")
            else:
                raw = self._ask("请输入要删除的玩家ID: ")
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    self._out("删除成功。")
                else:
                    self._out("未找到该玩家ID。")

    def _switch_style(self):
        self._out(f"当前样式：{STYLE_NAMES.get(self.config.get_style(), self.config.get_style())}")
        self._out("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._read_choice("请输入选项编号: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = STYLES[int(choice) - 1]
        self.config.set_style(style)
        self.config.save()
        self._out(f"棋盘显示样式已切换为：{STYLE_NAMES[style]}")

    def _clear_all(self):
        self._out("警告：此操作将删除所有玩家、对局记录与设置，恢复为默认状态。")
        confirm = self._ask("请输入 YES 确认清空: ")
        if confirm != "YES":
            self._out("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self.config.save()
        self._out("系统数据已清空，恢复为默认状态。")
