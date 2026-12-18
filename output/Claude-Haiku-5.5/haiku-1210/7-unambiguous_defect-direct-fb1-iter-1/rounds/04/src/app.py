"""Command-line application: main menu, system configuration, history and analysis screens."""

import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES, DATA_DIR

MENU_ITEMS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class Application:
    """Top-level controller for the command-line system."""

    def __init__(self, db_path=None, config=None):
        self.config = config or ConfigManager()
        self.db = DatabaseManager(db_path or self.config.db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        print("=" * 44)
        print("     欢迎使用棋类对战与数据统计系统")
        print("=" * 44)
        self._report_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = input("请输入功能编号 (1-5，输入 c 进入系统设置): ").strip().lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    break
                elif choice == "c":
                    self.system_config()
                else:
                    print("输入无效，请输入 1-5 之间的数字（或输入 c 进入系统设置）。")
        except (KeyboardInterrupt, EOFError):
            print("\n系统被中断，未完成的对局已自动保存。")
        finally:
            try:
                unfinished = self.db.get_unfinished_games()
                self.db.set_state("unfinished_count", str(len(unfinished)))
                self.db.set_state("last_exit_time", str(int(time.time())))
            finally:
                self.db.close()
        print("已退出系统，再见！")

    def _print_main_menu(self):
        print("\n----------- 主菜单 -----------")
        for idx, item in enumerate(MENU_ITEMS, start=1):
            print(f"  {idx}. {item}")
        print("------------------------------")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成对局（上次退出时记录），可选择“继续对局”恢复。")

    def _ask_choice(self, prompt, valid):
        while True:
            text = input(prompt).strip()
            if text in valid:
                return text
            print(f"输入无效，请输入以下选项之一：{' / '.join(sorted(valid))}")

    # ------------------------------------------------------------------ #
    # Battles
    # ------------------------------------------------------------------ #
    def start_new_battle(self):
        print("\n请选择棋类:\n  1. 五子棋\n  2. 中国象棋\n  0. 返回主菜单")
        choice = self._ask_choice("请输入选择: ", {"0", "1", "2"})
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"

        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足两名，请先在系统设置的“玩家管理”中创建玩家。")
            return
        self._show_players(players)
        p1 = self._pick_player("请输入玩家一（黑方/红方）编号，0 返回: ", players)
        if p1 is None:
            return
        p2 = self._pick_player("请输入玩家二（白方/黑方）编号，0 返回: ", players, exclude=p1)
        if p2 is None:
            return

        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        game.run()

    def _pick_player(self, prompt, players, exclude=None):
        valid_ids = {p.player_id: p for p in players}
        while True:
            text = input(prompt).strip()
            if text == "0":
                return None
            if not text.isdigit():
                print("输入无效，请输入玩家编号（数字）。")
                continue
            pid = int(text)
            if pid not in valid_ids:
                print("该编号不存在，请重新输入。")
                continue
            if exclude is not None and pid == exclude.player_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return valid_ids[pid]

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("暂无未完成的对局。")
            return
        print("\n未完成的对局:")
        for rec in records:
            print(f"  编号 {rec['game_id']} | {GAME_NAMES.get(rec['game_type'], rec['game_type'])} | "
                  f"{self._player_name(rec['player1_id'])} vs {self._player_name(rec['player2_id'])} | "
                  f"已走 {rec['total_moves']} 步 | 开始于 {_fmt_time(rec['start_time'])}")
        valid = {str(rec["game_id"]) for rec in records} | {"0"}
        choice = self._ask_choice("请输入要继续的对局编号，0 返回: ", valid)
        if choice == "0":
            return
        record = self.db.get_game(int(choice))
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家信息缺失，无法恢复该对局。")
            return
        game = GAME_CLASSES[record["game_type"]](p1, p2, self.db, self.config)
        try:
            game.restore(record)
        except ValueError as exc:
            print(f"对局数据恢复失败: {exc}")
            return
        print("对局已恢复。")
        game.run()

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else f"未知玩家{player_id}"

    # ------------------------------------------------------------------ #
    # History
    # ------------------------------------------------------------------ #
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n编号  类型    玩家一        玩家二        开始时间          结束时间          步数  胜者        结果   状态     关键走法")
        print("-" * 130)
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] else "-"
            seq = g["move_sequence"] or ""
            if len(seq) > 30:
                seq = seq[:30] + "..."
            print(f"{g['game_id']:<6}{GAME_NAMES.get(g['game_type'], g['game_type']):<8}"
                  f"{self._player_name(g['player1_id']):<14}{self._player_name(g['player2_id']):<14}"
                  f"{_fmt_time(g['start_time']):<18}{_fmt_time(g['end_time']):<18}"
                  f"{g['total_moves']:<6}{winner:<12}{g['result']:<7}{g['status']:<9}{seq}")
        text = input("\n输入对局编号查看详细信息（含操作日志），直接回车返回: ").strip()
        if not text:
            return
        if not text.isdigit() or self.db.get_game(int(text)) is None:
            print("对局编号不存在。")
            return
        self._show_game_detail(self.db.get_game(int(text)))

    def _show_game_detail(self, g):
        print(f"\n对局编号: {g['game_id']}")
        print(f"棋类: {GAME_NAMES.get(g['game_type'], g['game_type'])}")
        print(f"玩家一: {self._player_name(g['player1_id'])}  玩家二: {self._player_name(g['player2_id'])}")
        print(f"开始时间: {_fmt_time(g['start_time'])}  结束时间: {_fmt_time(g['end_time'])}")
        print(f"总步数: {g['total_moves']}  胜者: {self._player_name(g['winner_id']) if g['winner_id'] else '-'}")
        print(f"结果: {g['result']}  状态: {g['status']}  最后保存: {_fmt_time(g['last_saved_time'])}")
        print(f"走法序列: {g['move_sequence'] or '-'}")
        logs = self.db.get_operation_logs(g["game_id"])
        print("操作日志:")
        if not logs:
            print("  （无）")
        for entry in logs:
            print(f"  [{_fmt_time(entry['timestamp'])}] {entry['action']} {entry['detail'] or ''}")

    # ------------------------------------------------------------------ #
    # Analysis center
    # ------------------------------------------------------------------ #
    def analysis_center(self):
        while True:
            print("\n----------- 数据分析中心 -----------")
            print("  1. 活跃度排行（近7天对局频次）")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法")
            print("  4. 导出分析结果（CSV）")
            print("  0. 返回主菜单")
            choice = self._ask_choice("请输入选择: ", {"0", "1", "2", "3", "4"})
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_openings()
            elif choice == "4":
                self._export_csv()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天内暂无对局记录。")
            return
        print("\n排名  玩家          近7天对局次数")
        for idx, (name, count) in enumerate(ranking, start=1):
            print(f"{idx:<6}{name:<14}{count}")

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        self._show_players(players)
        player = self._pick_player("请输入要统计的玩家编号，0 返回: ", players)
        if player is None:
            return
        print("棋类筛选: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._ask_choice("请输入选择: ", {"1", "2", "3"})
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]
        print(f"总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period in ("weekly", "monthly"):
            label = "按周" if period == "weekly" else "按月"
            print(f"\n{label}胜率:")
            rows = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not rows:
                print("  （无数据）")
            for name, total, wins, rate in rows:
                print(f"  {name:<12} 场次 {total:<4} 胜场 {wins:<4} 胜率 {rate:.2%}")
        print("\n按对手等级胜率:")
        for name, total, wins, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type):
            print(f"  {name:<6} 场次 {total:<4} 胜场 {wins:<4} 胜率 {rate:.2%}")

    def _show_openings(self):
        print(self.analytics.build_opening_heatmap(10))
        patterns = self.analytics.mine_frequent_sequences("gomoku", opening_moves=6, min_support=2, max_length=3)
        print("\n高频开局走法序列（五子棋前6手，支持度≥2）:")
        if not patterns:
            print("  （数据不足）")
        for pattern, support in patterns:
            print(f"  {pattern}  (支持度 {support})")

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = input(f"请输入导出文件路径（回车使用默认 {default_path}）: ").strip() or default_path
        try:
            count = self.analytics.export_to_csv(path)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"导出完成，共 {count} 条玩家记录，文件: {path}")

    # ------------------------------------------------------------------ #
    # System configuration
    # ------------------------------------------------------------------ #
    def system_config(self):
        while True:
            print("\n----------- 系统设置 -----------")
            print("  1. 玩家管理")
            print("  2. 棋盘显示样式")
            print("  3. 清空所有数据（恢复默认状态）")
            print("  0. 返回主菜单")
            choice = self._ask_choice("请输入选择: ", {"0", "1", "2", "3"})
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_board_style()
            elif choice == "3":
                self._clear_all_data()

    def _show_players(self, players):
        print("\n当前玩家:")
        if not players:
            print("  （暂无玩家）")
        for p in players:
            print(f"  编号 {p.player_id}: {p.name}")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            self._show_players(players)
            print("\n玩家管理: 1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_choice("请输入选择: ", {"0", "1", "2"})
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称（1-12个字符）: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长、重复，或玩家数量已达上限（20人）。")
                else:
                    print(f"玩家 {player.name} 创建成功，编号 {player.player_id}。")
            else:
                text = input("请输入要删除的玩家编号（0 取消）: ").strip()
                if text == "0":
                    continue
                if not text.isdigit():
                    print("输入无效，请输入数字编号。")
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或正在进行未完成的对局。")

    def _switch_board_style(self):
        current = self.config.board_style
        print(f"\n当前棋盘样式: {current}")
        print("  1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = self._ask_choice("请输入选择: ", {"0", "1", "2", "3"})
        if choice == "0":
            return
        style = {"1": "compact", "2": "standard", "3": "expanded"}[choice]
        if self.config.set_board_style(style):
            print(f"棋盘样式已切换为 {style}。")
        else:
            print("切换失败。")

    def _clear_all_data(self):
        confirm = input("此操作将清空所有对局、玩家与设置数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
