"""Command-line application: lobby menu, battle flow, system configuration and analysis."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter, render_heatmap
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle.db")
DEFAULT_EXPORT_PATH = os.path.join(PROJECT_ROOT, "exports", "battle_analysis.csv")

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}
MAIN_MENU = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]


def format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    """Lobby controller that wires together storage, games and analytics."""

    def __init__(self, db_path=DEFAULT_DB_PATH, input_func=input, output_func=print):
        self.inp = input_func
        self.out = output_func
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ utils
    def _read_int(self, prompt, low, high):
        while True:
            raw = self.inp(prompt).strip()
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            self.out(f"输入无效，请输入 {low}-{high} 之间的数字。")

    def _label_players(self, game_row):
        return f"{game_row['player1_name'] or '玩家#' + str(game_row['player1_id'])} vs " \
               f"{game_row['player2_name'] or '玩家#' + str(game_row['player2_id'])}"

    # ------------------------------------------------------------------ main
    def run(self):
        self.out("=" * 40)
        self.out("      棋类对战与数据统计系统")
        self.out("=" * 40)
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = self._read_main_choice()
            if choice == "1":
                self._start_new_battle()
            elif choice == "2":
                self._continue_battle()
            elif choice == "3":
                self._view_history()
            elif choice == "4":
                self._analysis_center()
            elif choice == "s":
                self._system_settings()
            elif choice == "5":
                self.out("正在退出系统，感谢使用！")
                break
        self.db.close()

    def _print_main_menu(self):
        self.out("")
        self.out("---------- 主菜单 ----------")
        for idx, label in enumerate(MAIN_MENU, start=1):
            self.out(f"  {idx}. {label}")
        self.out("  （输入 s 进入系统配置）")

    def _read_main_choice(self):
        valid = {"1", "2", "3", "4", "5", "s"}
        while True:
            raw = self.inp("请输入功能编号: ").strip().lower()
            if raw in valid:
                return raw
            self.out("输入无效，请输入 1-5 之间的数字（或 s 进入系统配置）。")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            self.out(f"检测到 {len(unfinished)} 局未完成对局（可能来自上次退出），可通过【继续对局】恢复。")

    # ------------------------------------------------------------------ battles
    def _create_player_interactive(self):
        name = self.inp("请输入新玩家名称(1-12个非空白字符): ")
        player = self.player_manager.create_player(name)
        if player is None:
            self.out("创建失败：名称无效、已重复，或玩家数量已达上限(20人)。")
        else:
            self.out(f"玩家创建成功：[{player.player_id}] {player.name}")
        return player

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            self.out(f"--- {title} ---")
            if players:
                for p in players:
                    self.out(f"  [{p.player_id}] {p.name}")
            else:
                self.out("  （暂无玩家）")
            raw = self.inp("请输入玩家编号，n=新建玩家，0=返回: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if not raw.isdigit():
                self.out("输入无效，请输入玩家编号、n 或 0。")
                continue
            player = self.player_manager.get_player(int(raw))
            if player is None:
                self.out("未找到该玩家编号。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                self.out("两位玩家不能相同，请重新选择。")
                continue
            return player

    def _start_new_battle(self):
        self.out("--- 选择游戏类型 ---")
        self.out("  1. 五子棋")
        self.out("  2. 中国象棋")
        self.out("  0. 返回")
        choice = self._read_int("请选择: ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("选择第一位玩家（先手）")
        if player1 is None:
            return
        player2 = self._select_player("选择第二位玩家", exclude_id=player1.player_id)
        if player2 is None:
            return
        game_cls = GAME_CLASSES[game_type]
        game = game_cls(player1, player2, self.db, self.config)
        game.start()
        self.out(f"对局已创建（编号 #{game.game_id}）。")
        game.run(self.inp, self.out)

    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            self.out("当前没有未完成的对局。")
            return
        self.out("--- 未完成对局 ---")
        for g in unfinished:
            self.out(f"  [#{g['game_id']}] {GAME_LABELS.get(g['game_type'], g['game_type'])} "
                     f"{self._label_players(g)} | 已走 {g['total_moves']} 手 | "
                     f"开始于 {format_time(g['start_time'])}")
        valid_ids = {g["game_id"] for g in unfinished}
        while True:
            raw = self.inp("请输入要继续的对局编号，0=返回: ").strip()
            if raw == "0":
                return
            if raw.isdigit() and int(raw) in valid_ids:
                break
            self.out("编号无效，请从列表中选择。")
        record = next(g for g in unfinished if g["game_id"] == int(raw))
        p1 = self.player_manager.get_player(record["player1_id"])
        p2 = self.player_manager.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            self.out("对局中的玩家信息缺失，无法恢复该对局。")
            return
        game = GAME_CLASSES[record["game_type"]](p1, p2, self.db, self.config)
        try:
            game.resume(record["game_id"], record["start_time"], record["move_sequence"])
        except ValueError as exc:
            self.out(f"对局数据损坏，无法恢复: {exc}")
            return
        self.out("对局已恢复。")
        game.run(self.inp, self.out)

    # ------------------------------------------------------------------ history
    def _view_history(self):
        games = self.db.get_all_games()
        if not games:
            self.out("暂无历史对局记录。")
            return
        self.out(f"=== 历史对局记录（共 {len(games)} 局）===")
        for g in games:
            winner = "-"
            if g["winner_id"] is not None:
                winner = g["player1_name"] if g["winner_id"] == g["player1_id"] else g["player2_name"]
                winner = winner or f"玩家#{g['winner_id']}"
            self.out("-" * 50)
            self.out(f"对局编号(battle_id): {g['game_id']}")
            self.out(f"游戏类型: {GAME_LABELS.get(g['game_type'], g['game_type'])}")
            self.out(f"玩家: {self._label_players(g)}")
            self.out(f"玩家编号: {g['player1_id']} / {g['player2_id']}")
            self.out(f"开始时间: {format_time(g['start_time'])}")
            self.out(f"结束时间: {format_time(g['end_time'])}")
            self.out(f"总手数: {g['total_moves']}")
            self.out(f"胜者: {winner}")
            self.out(f"状态: {'已结束' if g['status'] == 'finished' else '未完成'}")
            self.out(f"结果说明: {g['result_reason'] or '-'}")
            self.out(f"关键走法序列: {g['move_sequence'] or '-'}")
            self.out(f"记录创建时间: {format_time(g['created_at'])}")

    # ------------------------------------------------------------------ analysis
    def _analysis_center(self):
        while True:
            self.out("")
            self.out("--- 数据分析中心 ---")
            self.out("  1. 7日对局活跃度排行")
            self.out("  2. 胜率统计")
            self.out("  3. 开局序列挖掘与热力图（五子棋）")
            self.out("  4. 导出分析结果为 CSV")
            self.out("  0. 返回主菜单")
            choice = self._read_int("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_opening_report()
            elif choice == 4:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.out("最近7天没有对局记录。")
            return
        self.out("=== 最近7天对局频次排行（滑动窗口）===")
        for idx, (name, count) in enumerate(ranking, start=1):
            self.out(f"  第{idx}名  {name}: {count} 局")

    def _show_win_rates(self):
        players = self.player_manager.list_players()
        if not players:
            self.out("暂无玩家。")
            return
        for p in players:
            self.out(f"  [{p.player_id}] {p.name}")
        pid = self._read_player_id_from(players)
        if pid is None:
            return
        self.out("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = self._read_int("请选择: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[type_choice]
        rate = self.analytics.get_win_rate(pid, game_type)
        self.out(f"总胜率: {rate * 100:.1f}%")
        self.out("--- 按周统计 ---")
        for label, wins, total, r in self.analytics.get_win_rate_by_period(pid, "weekly", game_type):
            self.out(f"  {label}: {wins}/{total}  胜率 {r * 100:.1f}%")
        self.out("--- 按月统计 ---")
        for label, wins, total, r in self.analytics.get_win_rate_by_period(pid, "monthly", game_type):
            self.out(f"  {label}: {wins}/{total}  胜率 {r * 100:.1f}%")
        self.out("--- 按对手水平统计 ---")
        for level, (wins, total, r) in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            self.out(f"  {level}: {wins}/{total}  胜率 {r * 100:.1f}%")

    def _read_player_id_from(self, players):
        valid = {p.player_id for p in players}
        while True:
            raw = self.inp("请输入玩家编号，0=返回: ").strip()
            if raw == "0":
                return None
            if raw.isdigit() and int(raw) in valid:
                return int(raw)
            self.out("玩家编号无效。")

    def _show_opening_report(self):
        report = self.analytics.get_opening_report("gomoku", depth=6, min_support=2)
        self.out(f"分析的五子棋对局数: {report['game_count']}")
        if report["game_count"] == 0:
            self.out("暂无可分析的五子棋对局。")
            return
        self.out("=== 开局热力图（前6手落子频次）===")
        self.out(render_heatmap(report["heatmap"]))
        self.out("=== 高频连续走法序列 ===")
        patterns = [p for p in report["patterns"] if len(p[0]) >= 2][:10]
        if not patterns:
            self.out("未发现满足支持度的高频序列。")
        for seq, support in patterns:
            self.out(f"  {' -> '.join(seq)}  (支持度 {support})")

    def _export_csv(self):
        raw = self.inp(f"请输入导出路径(回车使用默认 {DEFAULT_EXPORT_PATH}): ").strip()
        path = raw or DEFAULT_EXPORT_PATH
        try:
            self.analytics.export_csv(path, days=7)
            self.out(f"分析结果已导出: {path}")
        except OSError as exc:
            self.out(f"导出失败: {exc}")

    # ------------------------------------------------------------------ settings
    def _system_settings(self):
        while True:
            self.out("")
            self.out("--- 系统配置 ---")
            self.out("  1. 玩家管理")
            self.out("  2. 棋盘显示风格")
            self.out("  3. 清空所有系统数据")
            self.out("  0. 返回主菜单")
            choice = self._read_int("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._set_board_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            self.out("--- 玩家管理 ---")
            if players:
                for p in players:
                    self.out(f"  [{p.player_id}] {p.name}")
            else:
                self.out("  （暂无玩家）")
            self.out("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_int("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            else:
                raw = self.inp("请输入要删除的玩家编号: ").strip()
                if not raw.isdigit():
                    self.out("输入无效。")
                    continue
                if self.player_manager.delete_player(int(raw)):
                    self.out("玩家已删除。")
                else:
                    self.out("删除失败：玩家不存在或仍有未完成的对局。")

    def _set_board_style(self):
        self.out(f"当前显示风格: {STYLE_LABELS.get(self.config.get_board_style())}")
        self.out("  1. 紧凑  2. 标准  3. 展开  0. 返回")
        choice = self._read_int("请选择: ", 0, 3)
        if choice == 0:
            return
        style = ["compact", "standard", "expanded"][choice - 1]
        self.config.set_board_style(style)
        self.config.save()
        self.out(f"棋盘显示风格已切换为: {STYLE_LABELS[style]}")

    def _clear_all_data(self):
        self.out("警告：此操作将清空所有玩家、对局和日志数据，并恢复默认配置。")
        raw = self.inp("请输入 YES 确认清空: ").strip()
        if raw != "YES":
            self.out("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self.config.save()
        self.out("系统数据已清空，已恢复默认状态。")
