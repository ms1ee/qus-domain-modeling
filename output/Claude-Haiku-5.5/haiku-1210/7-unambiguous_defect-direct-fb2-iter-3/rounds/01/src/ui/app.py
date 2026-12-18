"""Command-line application: main menu, battle flows, history, analysis and configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.base import RESULT_TEXT
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLE_NAMES, BOARD_STYLES, DATA_DIR, ConfigManager

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}

MAIN_MENU_TEXT = """
========== 棋类对战与数据统计系统 ==========
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
（输入 S 进入系统配置）
=============================================="""


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class GameApp:
    """Top-level controller of the command line application."""

    def __init__(self, db_path=None, config_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----------------------------------------------------------- helpers
    def _read_input(self, prompt):
        return input(prompt)

    def _read_choice(self, valid, prompt="请输入选项编号: "):
        while True:
            text = self._read_input(prompt).strip()
            if text in valid:
                return text
            print(f"输入错误：请输入有效的选项编号（{'/'.join(valid)}）。")

    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    # --------------------------------------------------------------- run
    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        if self.config.was_abnormal_exit():
            self._recover_after_abnormal_exit()
        self.config.mark_running()
        while True:
            print(MAIN_MENU_TEXT)
            choice = self._read_input("请输入功能编号: ").strip()
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("感谢使用，再见！")
                break
            elif choice.lower() == "s":
                self.system_config()
            else:
                print("输入错误：请输入 1-5 之间的数字选项。")
        self.config.mark_clean_exit()
        self.db.close()

    def _recover_after_abnormal_exit(self):
        unfinished = self.db.get_unfinished_games()
        print("检测到上次为异常退出。")
        if not unfinished:
            print("没有需要恢复的未完成对局。")
            return
        print(f"发现 {len(unfinished)} 局未完成的对局，已由数据库缓存的走法保留。")
        answer = self._read_input("是否立即选择恢复对局？(y/n): ").strip().lower()
        if answer == "y":
            self.continue_battle()

    # -------------------------------------------------------- new battle
    def _create_player_interactive(self):
        name = self._read_input("请输入新玩家名称（1-12个字符，不含空格）: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称无效、已存在或玩家数量已达上限。")
        else:
            print(f"玩家创建成功，ID={player.player_id}，名称={player.name}")
        return player

    def _select_player(self, title, exclude_id=None):
        while True:
            print(f"--- {title} ---")
            players = self.players.list_players()
            if players:
                for p in players:
                    print(f"  {p.player_id}. {p.name}")
            else:
                print("  (暂无玩家)")
            text = self._read_input("输入玩家ID选择，N 新建玩家，0 取消: ").strip()
            if text == "0":
                return None
            if text.lower() == "n":
                player = self._create_player_interactive()
                if player is not None and player.player_id != exclude_id:
                    return player
                continue
            if not text.isdigit():
                print("输入错误：请输入玩家ID数字。")
                continue
            player = self.players.get_player(int(text))
            if player is None:
                print("输入错误：不存在该玩家ID。")
                continue
            if exclude_id == player.player_id:
                print("输入错误：双方不能是同一玩家。")
                continue
            return player

    def start_new_battle(self):
        print("请选择棋种: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_choice(["0", "1", "2"])
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        label1 = "黑方（先手）" if game_type == "gomoku" else "红方（先手）"
        label2 = "白方" if game_type == "gomoku" else "黑方"
        player1 = self._select_player(f"选择玩家一 {label1}")
        if player1 is None:
            return
        player2 = self._select_player(f"选择玩家二 {label2}", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.start()

    # ---------------------------------------------------- continue battle
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        print("--- 未完成的对局 ---")
        for idx, g in enumerate(unfinished, 1):
            steps = len(self.db.get_move_log(g["game_id"]))
            print(f"{idx}. [对局{g['game_id']}] {GAME_TYPE_NAMES.get(g['game_type'])} "
                  f"{names.get(g['player1_id'])} vs {names.get(g['player2_id'])} "
                  f"开始于 {format_time(g['start_time'])} 已走 {steps} 步")
        text = self._read_input("输入序号选择对局，0 返回: ").strip()
        if text == "0" or not text.isdigit() or not 1 <= int(text) <= len(unfinished):
            if text != "0":
                print("输入错误：请输入有效的序号。")
            return
        record = unfinished[int(text) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.resume(record["game_id"], self.db.get_move_log(record["game_id"]))
        except ValueError as exc:
            print(str(exc))
            return
        print("对局已恢复。")
        game.start()

    # ------------------------------------------------------------ history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无对局记录。")
            return
        names = self._name_map()
        print("--- 历史对局 ---")
        for g in games:
            if g["winner_id"] is not None:
                winner = names.get(g["winner_id"], "-")
            else:
                winner = "平局" if g["status"] == "finished" else "-"
            result = RESULT_TEXT.get(g["result_type"], g["result_type"] or "-")
            print(f"[{g['game_id']}] {GAME_TYPE_NAMES.get(g['game_type'])} "
                  f"{names.get(g['player1_id'])} vs {names.get(g['player2_id'])} | "
                  f"开始 {format_time(g['start_time'])} | 结束 {format_time(g['end_time'])} | "
                  f"时长 {g['duration'] if g['duration'] is not None else '-'}s | "
                  f"步数 {g['total_moves']} | 胜者 {winner} | 结果 {result} | "
                  f"状态 {STATUS_NAMES.get(g['status'], g['status'])}")
        text = self._read_input("输入对局ID查看走法与操作日志，直接回车返回: ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入错误：请输入对局ID数字。")
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("未找到该对局。")
            return
        moves = game["move_sequence"] or " ".join(self.db.get_move_log(game["game_id"]))
        print(f"走法: {moves if moves else '(无)'}")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  {format_time(log['timestamp'])} {log['operation']} {log['detail']}")

    # ----------------------------------------------------- analysis center
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7日对局活跃度排名")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果（CSV）")
            print("0. 返回主菜单")
            choice = self._read_choice(["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_openings()
            elif choice == "4":
                self._export_analysis()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对局数据。")
            return
        print("近7日对局活跃度排名（滑动窗口）：")
        for idx, (name, count) in enumerate(ranking, 1):
            print(f"{idx:>3}. {name:<12} {count:>3} 局 {'#' * count}")

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for p in players:
            print(f"  {p.player_id}. {p.name}")
        text = self._read_input("输入玩家ID查看胜率，0 返回: ").strip()
        if text == "0" or not text.isdigit():
            return
        player = self.players.get_player(int(text))
        if player is None:
            print("输入错误：不存在该玩家ID。")
            return
        pid = player.player_id
        print(f"总胜率: {self.analytics.get_win_rate(pid):.2%}")
        for gt, label in GAME_TYPE_NAMES.items():
            print(f"{label}胜率: {self.analytics.get_win_rate(pid, gt):.2%}")
        for period, label in (("week", "周"), ("month", "月")):
            print(f"按{label}统计:")
            rows = self.analytics.get_win_rate_by_period(pid, period)
            if not rows:
                print("  暂无数据")
            for plabel, rate, total in rows:
                print(f"  {plabel}: 胜率 {rate:.2%} （{total} 局）")
        print("按对手等级统计:")
        for level, (rate, total) in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print(f"  {level}对手: 胜率 {rate:.2%} （{total} 局）")

    def _show_openings(self):
        print(self.analytics.get_opening_heatmap("gomoku", 10))
        sequences = self.analytics.get_frequent_sequences("gomoku", min_support=2)
        print("高频开局走法序列（SPMF式序列模式挖掘）：")
        if not sequences:
            print("  暂无满足支持度的序列。")
        for pattern, support in sequences:
            print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export_analysis(self):
        print("1. 近7日活跃度排名  2. 胜率统计")
        choice = self._read_choice(["1", "2"])
        stamp = time.strftime("%Y%m%d_%H%M%S")
        kind = "ranking" if choice == "1" else "win_rate"
        default_path = os.path.join(DATA_DIR, "exports", f"{kind}_{stamp}.csv")
        path = self._read_input(f"输入导出文件路径（回车使用 {default_path}）: ").strip()
        path = path or default_path
        try:
            if choice == "1":
                self.analytics.export_ranking_csv(path, 7)
            else:
                self.analytics.export_win_rate_csv(path)
            print(f"导出成功：{os.path.abspath(path)}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ---------------------------------------------------- system config
    def system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理")
            print("2. 棋盘显示风格")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = self._read_choice(["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_board_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("--- 玩家列表 ---")
            if not players:
                print("  (暂无玩家)")
            for p in players:
                print(f"  {p.player_id}. {p.name}")
            print("c. 创建玩家  d. 删除玩家  0. 返回")
            choice = self._read_input("请选择: ").strip().lower()
            if choice == "0":
                return
            if choice == "c":
                self._create_player_interactive()
            elif choice == "d":
                text = self._read_input("输入要删除的玩家ID: ").strip()
                if not text.isdigit():
                    print("输入错误：请输入玩家ID数字。")
                elif self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或存在对局记录。")
            else:
                print("输入错误：请输入 c、d 或 0。")

    def _switch_board_style(self):
        current = self.config.get_board_style()
        print(f"当前棋盘风格: {BOARD_STYLE_NAMES[current]}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._read_choice(["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        if self.config.set_board_style(style):
            print(f"棋盘风格已切换为: {BOARD_STYLE_NAMES[style]}")
        else:
            print("切换失败。")

    def _clear_all_data(self):
        answer = self._read_input("此操作将删除所有玩家、对局和日志数据，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
