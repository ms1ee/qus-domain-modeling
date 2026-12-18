"""Command line lobby: main menu, system configuration, history and analysis menus."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_OPTIONS = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
DEFAULT_EXPORT_PATH = os.path.join("data", "analysis_export.csv")

MAIN_MENU = """
==== 棋类对战与数据统计系统 ====
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
"""


class GameApp:
    """Top-level application controller."""

    def __init__(self, config=None, db=None, input_func=None, output_func=None):
        self.config = config or ConfigManager()
        self.db = db or DatabaseManager(self.config.get_db_path())
        self._input = input_func or input
        self._output = output_func or print
        self.players = PlayerManager(self.db, self.config.max_players)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ helpers
    def close(self):
        self.db.close()

    def _out(self, text=""):
        self._output(text)

    def _ask(self, prompt=""):
        return self._input(prompt).strip()

    def _choose(self, prompt, options):
        while True:
            raw = self._ask(prompt)
            if raw in options:
                return raw
            self._out("输入无效，请输入菜单中给出的数字选项。")

    @staticmethod
    def _format_time(ts):
        if ts is None:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))

    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _report_unfinished(self):
        count = len(self.db.list_games(status="ongoing"))
        if count:
            self._out(f"提示：检测到 {count} 局未完成的对局，可通过【继续对局】恢复。")

    # --------------------------------------------------------------- main loop
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._out(MAIN_MENU)
                choice = self._choose("请选择功能 (1-5): ", {"1", "2", "3", "4", "5"})
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                else:
                    self._out("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            self._out("\n检测到退出信号，系统已退出。")

    # ------------------------------------------------------------- battle menus
    def _start_new_battle(self):
        while True:
            self._out("\n--- 开始新对局 ---\n1. 五子棋\n2. 中国象棋\n3. 系统配置\n0. 返回主菜单")
            choice = self._choose("请选择: ", {"0", "1", "2", "3"})
            if choice == "0":
                return
            if choice == "3":
                self._system_config()
                continue
            game_type = "gomoku" if choice == "1" else "xiangqi"
            pair = self._select_two_players()
            if pair is None:
                continue
            player1, player2 = pair
            game = GAME_CLASSES[game_type](
                player1, player2, self.db, self.config,
                input_func=self._input, output_func=self._out,
            )
            game.run()
            return

    def _select_two_players(self):
        players = self.players.list_players()
        if len(players) < 2:
            self._out("玩家数量不足两人，请先在【系统配置】中创建玩家。")
            return None
        self._out("\n当前玩家列表:")
        for idx, p in enumerate(players, 1):
            self._out(f"  {idx}. {p.name} (ID: {p.player_id})")
        while True:
            raw = self._ask("请输入两位不同玩家的编号（如 1 2），输入 0 返回: ")
            if raw == "0":
                return None
            parts = raw.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                self._out("输入无效，请输入两个数字编号。")
                continue
            i, j = int(parts[0]), int(parts[1])
            if not (1 <= i <= len(players) and 1 <= j <= len(players)):
                self._out("编号超出范围。")
                continue
            if i == j:
                self._out("两名玩家不能相同。")
                continue
            return players[i - 1], players[j - 1]

    def _continue_battle(self):
        ongoing = self.db.list_games(status="ongoing")
        if not ongoing:
            self._out("当前没有未完成的对局。")
            return
        names = self._name_map()
        self._out("\n未完成的对局:")
        for idx, g in enumerate(ongoing, 1):
            self._out(
                f"  {idx}. 对局ID {g['game_id']} | {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                f"{names.get(g['player1_id'], g['player1_id'])} vs {names.get(g['player2_id'], g['player2_id'])} | "
                f"开始于 {self._format_time(g['start_time'])} | 已走 {g['total_moves']} 步"
            )
        while True:
            raw = self._ask("请选择要继续的对局编号，输入 0 返回: ")
            if raw == "0":
                return
            if raw.isdigit() and 1 <= int(raw) <= len(ongoing):
                record = ongoing[int(raw) - 1]
                break
            self._out("输入无效，请重新选择。")
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            self._out("该对局的玩家信息已缺失，无法恢复。")
            return
        game_cls = GAME_CLASSES.get(record["game_type"])
        if game_cls is None:
            self._out("未知的游戏类型，无法恢复。")
            return
        game = game_cls(p1, p2, self.db, self.config,
                        input_func=self._input, output_func=self._out)
        game.restore_from_snapshot(record["game_id"])
        game.run()

    # ------------------------------------------------------------------ history
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            self._out("暂无历史对局记录。")
            return
        names = self._name_map()
        self._out("\n==== 历史对局记录 ====")
        for g in games:
            key_moves = " ".join(g["move_sequence"].split()[:10]) or "-"
            if g["victory_result"] == "draw":
                result = "和棋"
            elif g["victory_result"]:
                result = f"{names.get(g['victory_result'], g['victory_result'])} 获胜"
            else:
                result = "未决"
            self._out(
                f"[{g['game_id']}] {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                f"{names.get(g['player1_id'], g['player1_id'])} vs {names.get(g['player2_id'], g['player2_id'])} | "
                f"开始 {self._format_time(g['start_time'])} | 结束 {self._format_time(g['end_time'])} | "
                f"步数 {g['total_moves']} | 结果 {result} | 状态 {g['status']} | 关键走法 {key_moves}"
            )

    # --------------------------------------------------------- analysis center
    def _analysis_center(self):
        while True:
            self._out("\n--- 数据分析中心 ---\n1. 玩家活跃度排行（近7天）\n2. 胜率统计\n"
                      "3. 开局高频走法与热力图\n4. 导出分析结果（CSV）\n0. 返回主菜单")
            choice = self._choose("请选择: ", {"0", "1", "2", "3", "4"})
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_openings()
            else:
                self._export_analysis()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        self._out("\n玩家活跃度排行（近7天对局次数）:")
        for rank, (name, count) in enumerate(ranking, 1):
            self._out(f"  第{rank}名  {name}: {count} 局")

    def _choose_player(self):
        players = self.players.list_players()
        if not players:
            self._out("暂无玩家。")
            return None
        for idx, p in enumerate(players, 1):
            self._out(f"  {idx}. {p.name} (ID: {p.player_id})")
        while True:
            raw = self._ask("请选择玩家编号，输入 0 返回: ")
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                return players[int(raw) - 1]
            self._out("输入无效，请重新选择。")

    def _show_win_rate(self):
        player = self._choose_player()
        if player is None:
            return
        self._out("游戏类型: 0. 全部  1. 五子棋  2. 中国象棋")
        choice = self._choose("请选择: ", {"0", "1", "2"})
        game_type = None if choice == "0" else ("gomoku" if choice == "1" else "xiangqi")
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self._out(f"{player.name} 总胜率: {rate:.2%}")
        for period in ("weekly", "monthly"):
            label = "周" if period == "weekly" else "月"
            self._out(f"按{label}统计:")
            for period_label, p_rate, total in self.analytics.get_win_rate_by_period(
                    player.player_id, period, game_type):
                self._out(f"  {period_label}: {p_rate:.2%} ({total} 局)")
        self._out("按对手等级统计:")
        level_names = {"beginner": "新手", "intermediate": "进阶", "advanced": "高手"}
        for level, (l_rate, total) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            self._out(f"  {level_names.get(level, level)}: {l_rate:.2%} ({total} 局)")

    def _show_openings(self):
        self._out("游戏类型: 1. 五子棋  2. 中国象棋")
        choice = self._choose("请选择: ", {"1", "2"})
        game_type = "gomoku" if choice == "1" else "xiangqi"
        patterns = self.analytics.get_frequent_sequences(game_type, min_support=2, length=3)
        self._out("\n高频连续走法（前10条）:")
        if not patterns:
            self._out("  暂无满足支持度的走法序列。")
        for seq, support in patterns[:10]:
            self._out(f"  {seq}  (出现于 {support} 局)")
        self._out("\n开局热力图:")
        self._out(self.analytics.build_opening_heatmap(game_type))

    def _export_analysis(self):
        raw = self._ask(f"请输入导出路径（直接回车使用 {DEFAULT_EXPORT_PATH}）: ")
        path = raw or DEFAULT_EXPORT_PATH
        try:
            result = self.analytics.export_analysis_csv(path)
            self._out(f"分析结果已导出到: {result}")
        except OSError as exc:
            self._out(f"导出失败: {exc}")

    # ---------------------------------------------------------- system config
    def _system_config(self):
        while True:
            self._out(f"\n--- 系统配置 ---\n1. 玩家管理\n2. 棋盘显示样式（当前：{STYLE_NAMES.get(self.config.get_board_style())}）\n"
                      "3. 清空所有数据\n0. 返回")
            choice = self._choose("请选择: ", {"0", "1", "2", "3"})
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._board_style()
            else:
                self._clear_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            self._out(f"\n--- 玩家管理（{len(players)}/{self.config.max_players}）---")
            for p in players:
                self._out(f"  {p.name} (ID: {p.player_id})")
            self._out("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._choose("请选择: ", {"0", "1", "2"})
            if choice == "0":
                return
            if choice == "1":
                name = self._ask("请输入玩家名称（1-20个字符）: ")
                player = self.players.create_player(name)
                if player is None:
                    self._out(f"创建失败：名称无效或玩家数量已达上限（{self.config.max_players}）。")
                else:
                    self._out(f"已创建玩家 {player.name}（编号 {player.player_id}）。")
            else:
                pid = self._ask("请输入要删除的玩家ID: ")
                if self.players.delete_player(pid):
                    self._out("玩家已删除。")
                else:
                    self._out("未找到该玩家。")

    def _board_style(self):
        self._out("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._choose("请选择棋盘显示样式: ", {"0", "1", "2", "3"})
        if choice == "0":
            return
        self.config.set_board_style(STYLE_OPTIONS[choice])
        self._out(f"棋盘样式已切换为：{STYLE_NAMES[STYLE_OPTIONS[choice]]}")

    def _clear_data(self):
        confirm = self._ask("此操作将删除全部玩家与对局数据并恢复默认设置，请输入 YES 确认: ")
        if confirm != "YES":
            self._out("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self._out("所有数据已清空，系统已恢复默认状态。")
