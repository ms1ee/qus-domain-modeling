"""Command line game lobby: main menu and all interactive flows."""

import time
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}
RESULT_NAMES = {"win": "有胜负", "draw": "和棋", "pending": "-"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class GameLobby:
    MENU_OPTIONS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")

    def __init__(self, db_manager, config_manager, player_manager,
                 analytics_center=None, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics_center or AnalyticsCenter(db_manager)
        self.input_func = input_func
        self.output_func = output_func

    # ----- io helpers ----------------------------------------------------
    def ask(self, prompt):
        return self.input_func(prompt).strip()

    def out(self, text=""):
        self.output_func(text)

    @staticmethod
    def is_choice(text, low, high):
        return text.isdigit() and low <= int(text) <= high

    def choose_index(self, prompt, count, allow_back=True):
        """Ask for a 1-based index; returns 0-based index or None when backing out."""
        while True:
            text = self.ask(prompt)
            if allow_back and text == "0":
                return None
            if self.is_choice(text, 1, count):
                return int(text) - 1
            hint = f"请输入 1-{count} 之间的数字" + ("，0 返回" if allow_back else "")
            self.out(f"输入错误：{hint}。")

    # ----- main loop -----------------------------------------------------
    def show_main_menu(self):
        self.out("")
        self.out("========== 棋类对战与数据统计系统 ==========")
        for index, option in enumerate(self.MENU_OPTIONS, 1):
            self.out(f"  {index}. {option}")
        self.out("=============================================")

    def run(self):
        try:
            self.report_recovery()
            while True:
                self.show_main_menu()
                choice = self.ask("请输入功能编号 (1-5): ")
                if not self.is_choice(choice, 1, 5):
                    self.out("输入错误：请输入 1 到 5 之间的数字编号。")
                    continue
                option = int(choice)
                if option == 5:
                    break
                if option == 1:
                    self.start_new_battle()
                elif option == 2:
                    self.continue_battle()
                elif option == 3:
                    self.view_history()
                elif option == 4:
                    self.analysis_center()
        except EOFError:
            self.out("\n输入结束，准备退出。")
        self.save_system_state()
        self.out("感谢使用，系统已退出。")

    # ----- state persistence --------------------------------------------
    def report_recovery(self):
        unfinished = self.db.fetch_unfinished_games()
        if unfinished:
            ids = ", ".join(f"#{g['game_id']}" for g in unfinished)
            self.out(f"检测到上次退出时存在未完成对局: {ids}，可通过【继续对局】恢复。")

    def save_system_state(self):
        self.db.set_state("last_exit_time", str(time.time()))
        ids = [str(game["game_id"]) for game in self.db.fetch_unfinished_games()]
        self.db.set_state("unfinished_battle_id", ",".join(ids))

    # ----- players -------------------------------------------------------
    def select_player(self, title, exclude=None):
        players = self.player_manager.list_players()
        available = [p for p in players if exclude is None or p.player_id != exclude.player_id]
        if not available:
            self.out("没有可选玩家，请先在【系统设置】中创建玩家。")
            return None
        self.out(title)
        for index, player in enumerate(available, 1):
            self.out(f"  {index}. {player.name} ({player.player_id})")
        index = self.choose_index("请选择玩家编号(0返回): ", len(available))
        return available[index] if index is not None else None

    def _player_name_map(self):
        return {p.player_id: p.name for p in self.player_manager.list_players()}

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, f"未知玩家({player_id})")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        self.out("请选择对局类型:")
        self.out("  1. 五子棋")
        self.out("  2. 中国象棋")
        self.out("  3. 玩家管理与系统设置")
        choice = self.ask("请输入编号(0返回): ")
        if choice == "0":
            return
        if choice == "3":
            self.system_config_menu()
            return
        if choice not in ("1", "2"):
            self.out("输入错误：请输入 0-3 之间的数字。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self.select_player("选择先手" + ("(黑方)" if game_type == "gomoku" else "(红方)"))
        if player1 is None:
            return
        player2 = self.select_player("选择后手" + ("(白方)" if game_type == "gomoku" else "(黑方)"),
                                     exclude=player1)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        result = game.play(self.input_func, self.output_func)
        if result == "suspended":
            self.out("对局已暂停保存。")

    def continue_battle(self):
        unfinished = self.db.fetch_unfinished_games()
        if not unfinished:
            self.out("没有未完成的对局。")
            return
        names = self._player_name_map()
        self.out("未完成对局列表:")
        for index, game in enumerate(unfinished, 1):
            self.out(f"  {index}. #{game['game_id']} {GAME_NAMES.get(game['game_type'], game['game_type'])} "
                     f"{names.get(game['player1_id'], game['player1_id'])} vs "
                     f"{names.get(game['player2_id'], game['player2_id'])}  "
                     f"开始于 {format_time(game['start_time'])}")
        index = self.choose_index("请选择要继续的对局编号(0返回): ", len(unfinished))
        if index is None:
            return
        record = unfinished[index]
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        game = self._create_game(record["game_type"], player1, player2)
        moves = self.db.fetch_game_moves(record["game_id"])
        replayed = game.resume(record["game_id"], record["start_time"], moves)
        self.out(f"已恢复对局 #{record['game_id']}，重放 {replayed} 手。")
        result = game.play(self.input_func, self.output_func)
        if result == "suspended":
            self.out("对局已暂停保存。")

    def view_history(self):
        games = self.db.fetch_games()
        if not games:
            self.out("暂无历史对局记录。")
            return
        names = self._player_name_map()
        self.out("编号  类型      先手          后手          开始时间             结束时间             步数  结果      状态")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            self.out(
                f"{g['game_id']:<6}{GAME_NAMES.get(g['game_type'], g['game_type']):<10}"
                f"{names.get(g['player1_id'], g['player1_id']):<14}"
                f"{names.get(g['player2_id'], g['player2_id']):<14}"
                f"{format_time(g['start_time']):<21}{format_time(g['end_time']):<21}"
                f"{g['total_moves']:<6}{RESULT_NAMES.get(g['result'], g['result'])}"
                f"({winner})  {STATUS_NAMES.get(g['status'], g['status'])}"
            )
        text = self.ask("输入对局编号查看走法详情(回车返回): ")
        if not text:
            return
        if not text.isdigit():
            self.out("输入错误：对局编号应为数字。")
            return
        game = self.db.fetch_game(int(text))
        if game is None:
            self.out("未找到该对局。")
            return
        moves = self.db.fetch_game_moves(game["game_id"])
        self.out("走法: " + (" ".join(coord for _, coord in moves) or "无"))
        for log in self.db.fetch_operation_logs(game["game_id"]):
            self.out(f"  [{format_time(log['timestamp'])}] {log['operation_type']} {log['details']}")

    # ----- analysis center -----------------------------------------------
    def analysis_center(self):
        while True:
            self.out("")
            self.out("---------- 数据分析中心 ----------")
            self.out("  1. 近7日对战频率排行")
            self.out("  2. 胜率统计")
            self.out("  3. 开局热力图与高频走法")
            self.out("  4. 导出分析结果(CSV)")
            self.out("  0. 返回主菜单")
            choice = self.ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self.show_ranking()
            elif choice == "2":
                self.show_win_rates()
            elif choice == "3":
                self.show_heatmap()
            elif choice == "4":
                self.export_menu()
            else:
                self.out("输入错误：请输入 0-4 之间的数字。")

    def _select_game_type(self, allow_all):
        options = [("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")] if allow_all \
            else [("五子棋", "gomoku"), ("中国象棋", "xiangqi")]
        for index, (label, _) in enumerate(options, 1):
            self.out(f"  {index}. {label}")
        index = self.choose_index("请选择游戏类型(0返回): ", len(options))
        return None, False if index is None else (options[index][1], True)

    def show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.out("近7日暂无对战数据。")
            return
        self.out("排名  玩家              近7日场次")
        for rank, (name, count) in enumerate(ranking, 1):
            self.out(f"{rank:<6}{name:<18}{count}")

    def show_win_rates(self):
        self.out("请选择游戏类型:")
        game_type, ok = self._select_game_type(allow_all=True)[1] if False else (None, True)
        self.out("  1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = self.ask("请输入编号: ")
        mapping = {"1": None, "2": "gomoku", "3": "xiangqi"}
        if type_choice not in mapping:
            self.out("输入错误。")
            return
        self.out("  1. 按周  2. 按月")
        period_choice = self.ask("请输入统计周期编号: ")
        if period_choice not in ("1", "2"):
            self.out("输入错误。")
            return
        period = "week" if period_choice == "1" else "month"
        stats = self.analytics.get_win_rate_statistics(mapping[type_choice], period)
        if not stats:
            self.out("暂无已结束的对局数据。")
        else:
            self.out("类型      周期        对手等级       胜率     对局数")
            for s in stats:
                self.out(f"{GAME_NAMES.get(s.game_type, s.game_type):<10}{s.period:<12}"
                         f"{s.opponent_level:<15}{s.win_rate * 100:>6.1f}%  {s.games}")
        player = self.select_player("选择玩家查看个人胜率(0返回):")
        if player is not None:
            rate = self.analytics.get_win_rate(player.player_id, mapping[type_choice])
            self.out(f"{player.name} 的胜率: {rate * 100:.1f}%")

    def show_heatmap(self):
        self.out("请选择游戏类型: 1. 五子棋  2. 中国象棋")
        choice = self.ask("请输入编号(0返回): ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            self.out("输入错误。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        heatmap = self.analytics.get_opening_heatmap(game_type)
        self.out("开局热力图(落点频次):")
        self.out(heatmap.ascii_output)
        if heatmap.frequent_sequences:
            self.out("高频开局序列:")
            for seq, support in heatmap.frequent_sequences:
                self.out(f"  {seq}  (支持度 {support})")
        else:
            self.out("暂无足够的高频走法数据。")

    def export_menu(self):
        self.out("请选择导出内容: 1. 对战频率排行  2. 胜率统计  3. 高频开局序列")
        choice = self.ask("请输入编号(0返回): ")
        if choice == "0":
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"analysis_{stamp}.csv"
        path = self.ask(f"请输入导出文件路径(回车默认 {default_name}): ") or default_name
        try:
            if choice == "1":
                result = self.analytics.export_activity_ranking(path, 7)
            elif choice == "2":
                result = self.analytics.export_win_rates(path)
            elif choice == "3":
                game_type = "gomoku" if self.ask("游戏类型 1.五子棋 2.中国象棋: ") != "2" else "xiangqi"
                result = self.analytics.export_opening_sequences(path, game_type)
            else:
                self.out("输入错误。")
                return
        except OSError as exc:
            self.out(f"导出失败: {exc}")
            return
        self.out(f"已导出到 {result.file_path}（字段说明见文件头部注释）。")

    # ----- system configuration -----------------------------------------
    def system_config_menu(self):
        while True:
            self.out("")
            self.out("---------- 玩家管理与系统设置 ----------")
            self.out("  1. 创建玩家")
            self.out("  2. 删除玩家")
            self.out("  3. 查看玩家列表")
            self.out("  4. 切换棋盘显示样式")
            self.out("  5. 清空所有数据")
            self.out("  0. 返回")
            choice = self.ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self.create_player_flow()
            elif choice == "2":
                self.delete_player_flow()
            elif choice == "3":
                self.list_players_flow()
            elif choice == "4":
                self.switch_style_flow()
            elif choice == "5":
                self.clear_data_flow()
            else:
                self.out("输入错误：请输入 0-5 之间的数字。")

    def create_player_flow(self):
        name = self.ask("请输入玩家名称(1-12个字符): ")
        player = self.player_manager.create_player(name)
        if player is not None:
            self.out(f"玩家创建成功: {player.name} ({player.player_id})")
        elif self.player_manager.is_full():
            self.out(f"创建失败：玩家数量已达上限 {self.player_manager.max_profiles}。")
        else:
            self.out("创建失败：玩家名称无效（需为 1-12 个字符）。")

    def delete_player_flow(self):
        players = self.player_manager.list_players()
        if not players:
            self.out("当前没有玩家。")
            return
        self.list_players_flow()
        index = self.choose_index("请选择要删除的玩家编号(0返回): ", len(players))
        if index is None:
            return
        target = players[index]
        if self.ask(f"确认删除玩家 {target.name}？(y/n): ").lower() != "y":
            self.out("已取消删除。")
            return
        if self.player_manager.delete_player(target.player_id):
            self.out(f"已删除玩家 {target.name}。")
        else:
            self.out("删除失败。")

    def list_players_flow(self):
        players = self.player_manager.list_players()
        if not players:
            self.out("当前没有玩家。")
            return
        self.out(f"玩家列表（上限 {self.player_manager.max_profiles}）:")
        for index, player in enumerate(players, 1):
            self.out(f"  {index}. {player.name} ({player.player_id})")

    def switch_style_flow(self):
        current = self.config.get_display_style()
        self.out(f"当前显示样式: {STYLE_NAMES.get(current, current)}")
        for index, style in enumerate(DISPLAY_STYLES, 1):
            self.out(f"  {index}. {STYLE_NAMES[style]} ({style})")
        index = self.choose_index("请选择样式编号(0返回): ", len(DISPLAY_STYLES))
        if index is None:
            return
        self.config.set_display_style(DISPLAY_STYLES[index])
        self.out(f"已切换为 {STYLE_NAMES[DISPLAY_STYLES[index]]} 样式。")

    def clear_data_flow(self):
        self.out("警告: 此操作将清空所有玩家、对局、走法与统计数据，并恢复默认设置。")
        if self.ask("请输入 CLEAR 确认清空: ") != "CLEAR":
            self.out("已取消清空。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.out("系统数据已清空，已恢复默认状态。")
