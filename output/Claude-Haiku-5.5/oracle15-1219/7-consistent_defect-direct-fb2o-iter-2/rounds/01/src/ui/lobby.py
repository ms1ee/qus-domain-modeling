"""Command-line lobby: main menu, battle loop, history, analysis center and settings."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR
from utils.formatting import format_timestamp, print_table

MAIN_MENU = """
========== 棋类对战与数据统计系统 ==========
1. 开始新对局
2. 继续对局
3. 查看历史数据
4. 数据分析中心
5. 退出系统
============================================"""

BATTLE_MENU = """
---------- 开始新对局 / 系统设置 ----------
1. 五子棋 (Gomoku)
2. 中国象棋 (Xiangqi)
3. 玩家管理
4. 棋盘显示样式
5. 清空系统数据
0. 返回主菜单"""

PLAYER_MENU = """
---------- 玩家管理 ----------
1. 列出玩家
2. 新建玩家
3. 删除玩家
0. 返回"""

ANALYSIS_MENU = """
---------- 数据分析中心 ----------
1. 近7天活跃度排行
2. 胜率统计
3. 开局热力图
4. 高频走法序列
5. 导出CSV
0. 返回主菜单"""

EXPORT_MENU = """
1. 活跃度排行
2. 玩家胜率
3. 开局热力图
4. 高频走法序列"""

BATTLE_HELP = """
输入走法：五子棋如 H8；象棋如 b2e2 或 b2 e2（列字母a-i + 行号0-9）
命令：undo/悔棋 撤销上一手 | forfeit/认输 | log 操作日志 | quit 保存并返回
      tip 提示(仅象棋) | help 帮助"""

STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "象棋"}


class ExitRequested(Exception):
    """Raised when standard input is closed."""


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------ input
    def _ask(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise ExitRequested()

    def _read_choice(self, prompt, valid):
        while True:
            raw = self._ask(prompt)
            if raw in valid:
                return raw
            print(f"输入无效，请输入以下编号之一: {', '.join(valid)}")

    def _confirm(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes", "是")

    @staticmethod
    def _display_name(name):
        return name if name else "(已删除)"

    # ------------------------------------------------------- main loop
    def run(self):
        try:
            self._show_recovery_notice()
            while True:
                print(MAIN_MENU)
                choice = self._read_choice("请选择功能编号(1-5): ", ["1", "2", "3", "4", "5"])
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
        except ExitRequested:
            pass
        self._exit_system()

    def _show_recovery_notice(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可通过【继续对局】恢复。")

    def _exit_system(self):
        self.config.record_exit_time(time.time())
        print("未完成的对局已自动保存。感谢使用，再见！")

    # --------------------------------------------------- new battle / settings
    def start_new_battle(self):
        while True:
            print(BATTLE_MENU)
            choice = self._read_choice("请选择: ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._start_battle(GomokuGame)
            elif choice == "2":
                self._start_battle(XiangqiGame)
            elif choice == "3":
                self.manage_players()
            elif choice == "4":
                self.change_board_style()
            elif choice == "5":
                self.clear_all_data()

    def _start_battle(self, game_cls):
        player1 = self._select_player("请选择黑方/红方(先手)玩家")
        if player1 is None:
            return
        player2 = self._select_player("请选择白方/黑方(后手)玩家", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = game_cls(player1, player2, self.db, self.config)
        game.start()
        print(f"对局已创建: {GAME_NAMES[game.GAME_TYPE]}  {player1.name} vs {player2.name}")
        self._play(game)

    def _select_player(self, title, exclude_id=None):
        while True:
            print(title)
            for player in self.players.list_players():
                if player.player_id != exclude_id:
                    print(f"  {player.player_id}. {player.name}")
            print("  n. 新建玩家    0. 取消")
            raw = self._ask("请输入玩家ID / n / 0: ")
            if raw == "0":
                return None
            if raw.lower() == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"已创建玩家 {player.name} (ID {player.player_id})")
                return player
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None or player.player_id == exclude_id:
                    print("无效的玩家ID，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家ID、n 或 0。")

    def _play(self, game):
        print(BATTLE_HELP)
        try:
            while not game.finished:
                print(game.render())
                print(f"第 {len(game.history) + 1} 手 | 轮到 {game.current_player.name}"
                      f"（{game.current_side_name()}）")
                raw = self._ask("请输入走法或命令: ")
                if not raw:
                    continue
                cmd = raw.lower()
                if cmd in ("quit", "q", "save", "退出", "保存"):
                    game.flush()
                    print("对局已保存，可通过【继续对局】恢复。")
                    return
                if cmd in ("help", "h", "帮助"):
                    print(BATTLE_HELP)
                    continue
                if cmd in ("log", "日志"):
                    for line in game.operation_log[-20:]:
                        print(line)
                    continue
                if cmd in ("undo", "u", "悔棋"):
                    _, message = game.undo_last()
                    print(message)
                    continue
                if cmd in ("forfeit", "resign", "认输"):
                    if self._confirm("确认认输? (y/n): "):
                        print(game.forfeit())
                    continue
                if cmd in ("tip", "提示") and isinstance(game, XiangqiGame):
                    print(game.get_tip())
                    continue
                _, message = game.make_move(raw)
                print(message)
            self._show_result(game)
        finally:
            if not game.finished:
                game.flush()

    def _show_result(self, game):
        print(game.render())
        if game.winner is not None:
            print(f"对局结束！胜者: {game.winner.name}")
        else:
            print("对局结束：和棋。")

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        rows = []
        for row in unfinished:
            rows.append((
                row["battle_id"],
                GAME_NAMES.get(row["game_type"], row["game_type"]),
                self._display_name(row["player1_name"]),
                self._display_name(row["player2_name"]),
                row["total_moves"],
                format_timestamp(row["start_time"]),
            ))
        print("未完成的对局:")
        print_table(["编号", "类型", "玩家1", "玩家2", "手数", "开始时间"], rows)
        raw = self._ask("请输入要恢复的对局编号(0 取消): ")
        if raw == "0" or not raw.isdigit():
            if raw != "0":
                print("输入无效。")
            return
        selected = next((r for r in unfinished if r["battle_id"] == int(raw)), None)
        if selected is None:
            print("未找到该未完成的对局。")
            return
        player1 = self.players.get_player(selected["player1_id"])
        player2 = self.players.get_player(selected["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game_cls = GomokuGame if selected["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config)
        texts = self.db.get_moves(selected["battle_id"])
        if not texts and selected["move_sequence"]:
            texts = selected["move_sequence"].split()
        try:
            game.resume(selected["battle_id"], texts)
        except ValueError as exc:
            print(f"恢复失败: {exc}")
            return
        print(f"对局 {selected['battle_id']} 已恢复，共 {len(texts)} 手。")
        self._play(game)

    # ----------------------------------------------------------- history
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        table = []
        for row in rows:
            winner = row["winner_name"] or ("和棋" if row["status"] == "finished" else "-")
            table.append((
                row["battle_id"],
                GAME_NAMES.get(row["game_type"], row["game_type"]),
                self._display_name(row["player1_name"]),
                self._display_name(row["player2_name"]),
                format_timestamp(row["start_time"]),
                format_timestamp(row["end_time"]),
                row["total_moves"],
                "完成" if row["status"] == "finished" else "未完成",
                winner,
                row["move_sequence"],
            ))
        print_table(
            ["编号", "类型", "玩家1", "玩家2", "开始时间", "结束时间", "手数", "状态", "胜者", "关键走法"],
            table,
        )

    # --------------------------------------------------- player management
    def manage_players(self):
        while True:
            print(PLAYER_MENU)
            choice = self._read_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                else:
                    print_table(["ID", "名称"], [(p.player_id, p.name) for p in players])
            elif choice == "2":
                name = self._ask("新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"已创建玩家 {player.name} (ID {player.player_id})")
            elif choice == "3":
                raw = self._ask("要删除的玩家ID: ")
                if not raw.isdigit():
                    print("输入无效。")
                    continue
                if not self._confirm(f"确认删除玩家 {raw}? (y/n): "):
                    continue
                if self.players.delete_player(int(raw)):
                    print("玩家已删除（历史对局记录保留）。")
                else:
                    print("未找到该玩家。")

    # ------------------------------------------------------------ settings
    def change_board_style(self):
        current = self.config.get_board_style()
        print(f"当前棋盘样式: {STYLE_NAMES.get(current, current)}")
        print("1. 紧凑 (compact)\n2. 标准 (standard)\n3. 扩展 (expanded)\n0. 取消")
        choice = self._read_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = list(BOARD_STYLES)[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘样式已切换为: {STYLE_NAMES[style]}")

    def clear_all_data(self):
        print("警告: 此操作将删除所有玩家、对局记录和配置，恢复为默认状态。")
        if self._ask("请输入 YES 以确认: ") != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")

    # ----------------------------------------------------- analysis center
    def analysis_center(self):
        while True:
            print(ANALYSIS_MENU)
            choice = self._read_choice("请选择: ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_sequences()
            elif choice == "5":
                self._export_menu()

    def _pick_game_type(self, allow_all=False):
        print("请选择游戏类型: 1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        valid = ["1", "2"] + (["0"] if allow_all else [])
        choice = self._read_choice("请选择: ", valid)
        if choice == "0":
            return None
        return "gomoku" if choice == "1" else "xiangqi"

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, start=1)]
        print_table(["排名", "玩家", "近7天对局次数"], rows)

    def _select_existing_player(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return None
        for player in players:
            print(f"  {player.player_id}. {player.name}")
        raw = self._ask("请输入玩家ID(0 取消): ")
        if raw == "0" or not raw.isdigit():
            return None
        return self.players.get_player(int(raw))

    def _show_win_rates(self):
        player = self._select_existing_player()
        if player is None:
            print("未选择有效玩家。")
            return
        game_type = self._pick_game_type(allow_all=True)
        print(f"玩家 {player.name} 的胜率:")
        print(f"  总体胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if weekly:
            print("  按周:")
            for label, rate in weekly.items():
                print(f"    {label}: {rate:.2%}")
        if monthly:
            print("  按月:")
            for label, rate in monthly.items():
                print(f"    {label}: {rate:.2%}")
        if levels:
            print("  按对手等级:")
            for level, rate in levels.items():
                print(f"    {level}: {rate:.2%}")
        if not (weekly or monthly or levels):
            print("  暂无已完成的对局。")

    def _show_heatmap(self):
        game_type = self._pick_game_type()
        counts = self.analytics.get_opening_heatmap(game_type)
        print(AnalyticsCenter.render_heatmap(counts, game_type))

    def _show_sequences(self):
        game_type = self._pick_game_type()
        sequences = self.analytics.get_frequent_sequences(game_type, length=2, min_support=2)
        if not sequences:
            print("未发现满足支持度的高频走法序列。")
            return
        rows = [(" -> ".join(seq), support) for seq, support in sequences]
        print_table(["高频走法序列", "出现对局数"], rows)

    def _export_menu(self):
        print(EXPORT_MENU)
        choice = self._read_choice("请选择导出内容(0 取消): ", ["0", "1", "2", "3", "4"])
        if choice == "0":
            return
        export_dir = os.path.join(DATA_DIR, "exports")
        names = {"1": "activity_ranking", "2": "win_rates", "3": "heatmap", "4": "sequences"}
        default_path = os.path.join(export_dir, f"{names[choice]}.csv")
        raw_path = self._ask(f"导出路径(回车使用 {default_path}): ")
        path = raw_path or default_path
        if choice == "1":
            written = self.analytics.export_activity_ranking(path, 7)
        elif choice == "2":
            player = self._select_existing_player()
            if player is None:
                print("未选择有效玩家。")
                return
            written = self.analytics.export_win_rates(path, player.player_id)
        elif choice == "3":
            game_type = self._pick_game_type()
            written = self.analytics.export_heatmap(path, game_type)
        else:
            game_type = self._pick_game_type()
            written = self.analytics.export_sequences(path, game_type)
        print(f"已导出到: {written}")
