"""Command line application: game lobby, system configuration and menus."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_DB_PATH, SAVE_DIR, ConfigManager

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束", "abandoned": "已放弃"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def split_moves(sequence):
    return [m for m in (sequence or "").split(";") if m.strip()]


class BattleApp:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_choice(self, prompt, options):
        while True:
            raw = self._ask(prompt)
            if raw in options:
                return raw
            print("输入无效，请输入菜单中列出的数字编号。")

    def _load_player(self, player_id):
        row = self.db.get_player(player_id)
        if row:
            return Player(player_id, row["name"])
        return Player(player_id, f"Player#{player_id}")

    def _player_name_map(self):
        return {r["id"]: r["name"] for r in self.db.list_players_rows()} \
            if hasattr(self.db, "list_players_rows") else \
            {r["id"]: r["name"] for r in self.db.list_players()}

    # --------------------------------------------------------------- main loop
    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        self._show_recovery_notice()
        try:
            while self.running:
                self._print_main_menu()
                choice = self._ask_choice("请选择功能编号: ", {"1", "2", "3", "4", "5"})
                if choice == "1":
                    self._menu_new_battle()
                elif choice == "2":
                    self._menu_continue_battle()
                elif choice == "3":
                    self._menu_history()
                elif choice == "4":
                    self._menu_analysis()
                else:
                    self.running = False
        except (KeyboardInterrupt, EOFError):
            print("\n检测到程序中断，未完成对局已保存，可在下次启动时继续。")
        finally:
            self.db.close()
        print("感谢使用，再见!")

    def _show_recovery_notice(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成对局，可通过 '2. 继续对局' 恢复。")

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    # ------------------------------------------------------------- new battle
    def _menu_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Chinese Chess)")
        print("3. 系统配置 (System Configuration)")
        print("0. 返回")
        choice = self._ask_choice("请选择: ", {"0", "1", "2", "3"})
        if choice == "0":
            return
        if choice == "3":
            self._menu_system_config()
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        p1 = self._select_player("请选择玩家1 (五子棋执黑 / 象棋执红)")
        if p1 is None:
            return
        p2 = self._select_player("请选择玩家2 (五子棋执白 / 象棋执黑)", exclude_id=p1.player_id)
        if p2 is None:
            return
        self._start_game(game_type, p1, p2)

    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n--- {label} ---")
            if players:
                for p in players:
                    print(f"  ID {p.player_id}: {p.name}")
            else:
                print("  (暂无玩家档案)")
            raw = self._ask("输入玩家ID选择，输入 N 新建玩家，输入 0 返回: ")
            if raw == "0":
                return None
            if raw.upper() == "N":
                name = self._ask("请输入新玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空或过长）。")
                    continue
                print(f"已创建玩家 {player.name} (ID {player.player_id})")
                return player
            if raw.isdigit():
                player = self.player_manager.get_player(int(raw))
                if player is None:
                    print("未找到该玩家ID。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请重新输入。")

    def _start_game(self, game_type, p1, p2, game_id=None, moves=None):
        if game_type == "gomoku":
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        try:
            if game_id is not None:
                game.game_id = game_id
                game.replay(moves or [])
        except ValueError as exc:
            print(f"对局数据无法恢复: {exc}")
            self.db.mark_game_abandoned(game_id)
            return
        status = game.run()
        if status == "finished":
            print(f"\n对局结束: {game.result_summary()}")
        else:
            print("对局已暂存，可在 '2. 继续对局' 中恢复。")

    # ---------------------------------------------------------- continue game
    def _menu_continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._player_name_map()
        print("\n--- 未完成对局 ---")
        print(f"{'ID':<6}{'类型':<10}{'玩家1':<14}{'玩家2':<14}{'步数':<8}{'开始时间':<18}")
        for g in unfinished:
            print(f"{g['id']:<6}{GAME_NAMES.get(g['game_type'], g['game_type']):<10}"
                  f"{names.get(g['player1_id'], '?'):<14}{names.get(g['player2_id'], '?'):<14}"
                  f"{g['total_moves']:<8}{fmt_time(g['start_time']):<18}")
        raw = self._ask("输入对局ID继续对局；输入 D<ID> 放弃对局；输入 0 返回: ")
        if raw == "0":
            return
        if raw.upper().startswith("D") and raw[1:].isdigit():
            gid = int(raw[1:])
            if any(g["id"] == gid for g in unfinished):
                self.db.mark_game_abandoned(gid)
                print("对局已放弃。")
            else:
                print("未找到该未完成对局。")
            return
        if not raw.isdigit():
            print("输入无效。")
            return
        row = next((g for g in unfinished if g["id"] == int(raw)), None)
        if row is None:
            print("未找到该未完成对局。")
            return
        p1 = self._load_player(row["player1_id"])
        p2 = self._load_player(row["player2_id"])
        self._start_game(row["game_type"], p1, p2, game_id=row["id"],
                         moves=split_moves(row["move_sequence"]))

    # ------------------------------------------------------------ history
    def _menu_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_name_map()
        print("\n--- 历史对局记录 ---")
        print(f"{'ID':<5}{'类型':<8}{'玩家1':<12}{'玩家2':<12}{'开始时间':<18}"
              f"{'结束时间':<18}{'胜者':<12}{'步数':<6}{'状态':<8}{'原因':<12}关键走法")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] is not None else "-"
            moves = split_moves(g["move_sequence"])
            key = " ".join(moves[:8]) + (" ..." if len(moves) > 8 else "")
            print(f"{g['id']:<5}{GAME_NAMES.get(g['game_type'], ''):<8}"
                  f"{names.get(g['player1_id'], '?'):<12}{names.get(g['player2_id'], '?'):<12}"
                  f"{fmt_time(g['start_time']):<18}{fmt_time(g['end_time']):<18}"
                  f"{winner:<12}{g['total_moves']:<6}{STATUS_NAMES.get(g['status'], ''):<8}"
                  f"{g['result_reason'] or '-':<12}{key}")

    # ---------------------------------------------------------- analysis
    def _menu_analysis(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7日活跃度排行 (滑动窗口)")
            print("2. 胜率统计")
            print("3. 开局热力图 (五子棋)")
            print("4. 高频走法序列挖掘")
            print("5. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._ask_choice("请选择: ", {"0", "1", "2", "3", "4", "5"})
            if choice == "0":
                return
            if choice == "1":
                ranking = self.analytics.get_activity_ranking(7)
                if not ranking:
                    print("最近7天内没有对局记录。")
                for i, (name, count) in enumerate(ranking, 1):
                    print(f"{i:>3}. {name:<16} 对局次数: {count}")
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                counts = self.analytics.get_opening_heatmap("gomoku")
                print(self.analytics.render_heatmap(counts))
            elif choice == "4":
                patterns = self.analytics.mine_frequent_sequences("gomoku")
                if not patterns:
                    print("未发现满足支持度阈值的高频走法序列。")
                for pattern, support in patterns:
                    print(f"  {pattern:<30} 支持度: {support}")
            elif choice == "5":
                self._menu_export()

    def _show_win_rate(self):
        raw = self._ask("请输入玩家ID: ")
        if not raw.isdigit():
            print("玩家ID无效。")
            return
        pid = int(raw)
        game_type = self._ask("游戏类型 (gomoku/xiangqi，留空为全部): ") or None
        if game_type not in (None, "gomoku", "xiangqi"):
            print("游戏类型无效。")
            return
        print(f"总胜率: {self.analytics.get_win_rate(pid, game_type):.2%}")
        for period in ("weekly", "monthly"):
            stats = self.analytics.get_win_rate_by_period(pid, period, game_type)
            for bucket, rate in stats.items():
                print(f"  {period} {bucket}: {rate:.2%}")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid, game_type).items():
            print(f"  对手水平 {level}: {rate:.2%}")

    def _menu_export(self):
        print("1. 活跃度排行  2. 胜率统计  3. 开局热力图")
        choice = self._ask_choice("请选择导出内容: ", {"1", "2", "3"})
        stamp = time.strftime("%Y%m%d_%H%M%S")
        try:
            if choice == "1":
                path = os.path.join(SAVE_DIR, f"activity_{stamp}.csv")
                count = self.analytics.export_activity_ranking_csv(path, 7)
            elif choice == "2":
                path = os.path.join(SAVE_DIR, f"winrate_{stamp}.csv")
                count = self.analytics.export_win_rate_csv(path)
            else:
                path = os.path.join(SAVE_DIR, f"heatmap_{stamp}.csv")
                count = self.analytics.export_heatmap_csv(path, "gomoku")
            print(f"导出完成，共 {count} 条记录: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ------------------------------------------------------- system config
    def _menu_system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家档案管理")
            print("2. 切换棋盘显示样式 (当前: "
                  f"{STYLE_NAMES.get(self.config.get_board_style(), '')})")
            print("3. 清空全部数据")
            print("0. 返回")
            choice = self._ask_choice("请选择: ", {"0", "1", "2", "3"})
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
                idx = self._ask_choice("请选择样式: ", {"1", "2", "3"})
                style = list(BOARD_STYLES)[int(idx) - 1]
                if self.config.set_board_style(style):
                    print(f"已切换为 {STYLE_NAMES[style]} 样式。")
            elif choice == "3":
                confirm = self._ask("此操作将删除全部对局与玩家数据，输入 YES 确认: ")
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_defaults()
                    print("系统数据已恢复为默认状态。")
                else:
                    print("已取消。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n--- 玩家档案 ---")
            if not players:
                print("  (暂无玩家)")
            for p in players:
                print(f"  ID {p.player_id}: {p.name}")
            raw = self._ask("输入 C 创建玩家，D 删除玩家，0 返回: ").upper()
            if raw == "0":
                return
            if raw == "C":
                name = self._ask("请输入玩家名称: ")
                p = self.player_manager.create_player(name)
                print("玩家创建失败，名称无效。" if p is None else f"已创建 ID {p.player_id}。")
            elif raw == "D":
                pid = self._ask("请输入要删除的玩家ID: ")
                if pid.isdigit() and self.player_manager.delete_player(int(pid)):
                    print("已删除。")
                else:
                    print("删除失败，未找到该玩家。")
            else:
                print("输入无效。")


__all__ = ["BattleApp"]
_unused = (time, Player)
