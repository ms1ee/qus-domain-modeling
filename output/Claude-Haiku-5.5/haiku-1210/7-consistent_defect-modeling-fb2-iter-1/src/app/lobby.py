"""Command line lobby: main menu and all system-level screens."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import MAX_PLAYER_PROFILES, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DB_FILE, EXPORT_DIR, ConfigManager
from utils.display import BOARD_STYLES, STYLE_NAMES_CN, format_time

MAIN_MENU = (
    "1. 开始新对局 (Start New Battle)",
    "2. 继续对局 (Continue Battle)",
    "3. 查看历史数据 (View Historical Data)",
    "4. 数据分析中心 (Data Analysis Center)",
    "5. 退出系统 (Exit System)",
)
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
LEVEL_NAMES = {
    "novice": "新手(累计<5局)",
    "intermediate": "中级(5-19局)",
    "expert": "高手(>=20局)",
}
REPORT_TYPES = {
    "1": ("activity", "玩家活跃度排行"),
    "2": ("win_rate", "胜率统计"),
    "3": ("heatmap", "开局热力图"),
    "4": ("patterns", "高频走法序列"),
}


class Lobby:
    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(DB_FILE)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- input helpers -----
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_choice(self, prompt, valid):
        while True:
            raw = self._ask(prompt)
            if raw in valid:
                return raw
            print(f"输入错误：请输入 {' / '.join(valid)} 中的编号。")

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else str(player_id)

    # ----- entry -----
    def run(self):
        previous_status = self.db.get_state("session_status", "normal")
        self.db.set_state("session_status", "running")
        print("=" * 56)
        print("   棋类对战与数据统计系统 (Board Game Battle & Statistics)")
        print("=" * 56)

        unfinished = self.db.list_games(status="ongoing")
        if previous_status == "running":
            print("提示：检测到上次异常退出，正在从数据库缓存恢复未完成对局...")
            for game in unfinished:
                steps = len(self.db.get_moves(game["game_id"]))
                print(f"  - 对局 #{game['game_id']} 已恢复至第 {steps} 步（最近缓存点）")
        elif unfinished:
            print(f"提示：上次退出时有 {len(unfinished)} 局未完成对局，可通过 '继续对局' 恢复。")

        try:
            while True:
                print("\n===== 主菜单 =====")
                for line in MAIN_MENU:
                    print(line)
                choice = self._ask_choice("请输入选项编号: ", ["1", "2", "3", "4", "5"])
                if choice == "1":
                    self.new_battle_menu()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，系统将在下次启动时从缓存恢复未完成对局。")
            self.db.close()
            return

        self.db.set_state("session_status", "normal")
        self.db.close()
        print("感谢使用，再见！")

    # ----- start new battle -----
    def new_battle_menu(self):
        while True:
            print("\n--- 开始新对局 ---")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Xiangqi)")
            print("3. 系统配置 (System Configuration)")
            print("0. 返回主菜单")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "3":
                self.config_menu()
                continue
            player1 = self.select_player()
            if player1 is None:
                continue
            player2 = self.select_player(exclude_id=player1.player_id)
            if player2 is None:
                continue
            if choice == "1":
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            game.start()
            if game.play() == "suspended":
                print("对局已保存。")
            return

    def select_player(self, exclude_id=None):
        while True:
            players = self.players.list_players()
            print("\n--- 选择玩家 ---")
            if not players:
                print("（暂无玩家档案）")
            for index, player in enumerate(players, 1):
                print(f"{index}. {player.name} [ID: {player.player_id}]")
            print("n. 新建玩家")
            print("0. 返回")
            raw = self._ask("请输入选项: ").lower()
            if raw == "0":
                return None
            if raw == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，且不超过20个字符）。")
                    continue
                print(f"已创建玩家: {player.name} [ID: {player.player_id}]")
                return player
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                chosen = players[int(raw) - 1]
                if chosen.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return chosen
            print("输入无效，请输入列表中的编号、n 或 0。")

    # ----- configuration -----
    def config_menu(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            print("2. 棋盘显示风格")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self.player_management()
            elif choice == "2":
                self.style_menu()
            else:
                self.clear_all_data()

    def player_management(self):
        while True:
            players = self.players.list_players()
            print(f"\n--- 玩家管理 (最多保存 {MAX_PLAYER_PROFILES} 个档案) ---")
            if not players:
                print("（暂无玩家档案）")
            for player in players:
                print(f"  {player.name}  [ID: {player.player_id}]")
            print("1. 新建玩家")
            print("2. 删除玩家")
            print("0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                if len(players) >= MAX_PLAYER_PROFILES:
                    print("档案已达上限，将替换最早创建的档案。")
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，且不超过20个字符）。")
                else:
                    print(f"已创建玩家: {player.name} [ID: {player.player_id}]")
            else:
                player_id = self._ask("请输入要删除的玩家ID: ")
                if self.players.delete_player(player_id):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")

    def style_menu(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘风格: {STYLE_NAMES_CN.get(current, current)}")
        for index, style in enumerate(BOARD_STYLES, 1):
            print(f"{index}. {STYLE_NAMES_CN[style]} ({style})")
        print("0. 返回")
        choice = self._ask_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘风格已切换为: {STYLE_NAMES_CN[style]}")

    def clear_all_data(self):
        confirm = self._ask("将清空所有对局、玩家与设置数据。输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.db.set_state("session_status", "running")
        print("所有数据已清空，系统已恢复默认状态。")

    # ----- continue battle -----
    def continue_battle(self):
        games = self.db.list_games(status="ongoing")
        if not games:
            print("当前没有未完成的对局。")
            return
        print("\n--- 未完成对局 ---")
        for index, game in enumerate(games, 1):
            steps = len(self.db.get_moves(game["game_id"]))
            print(
                f"{index}. [{GAME_NAMES.get(game['game_type'], game['game_type'])}] "
                f"{self._player_name(game['player1_id'])} vs {self._player_name(game['player2_id'])} "
                f"| 开始 {format_time(game['start_time'])} | 已走 {steps} 步"
            )
        print("0. 返回")
        raw = self._ask("请输入要继续的对局编号: ")
        if not raw.isdigit() or int(raw) == 0 or int(raw) > len(games):
            if raw != "0":
                print("输入无效。")
            return
        row = games[int(raw) - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家档案已不存在，无法继续该对局。")
            return
        if row["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.start(game_id=row["game_id"])
        game.play()

    # ----- history -----
    def _format_game_summary(self, game):
        if game["status"] != "finished":
            outcome = "进行中"
        elif not game["winner_id"]:
            outcome = "平局"
        else:
            outcome = f"{self._player_name(game['winner_id'])} 获胜"
        status = "已结束" if game["status"] == "finished" else "未完成"
        return (
            f"[ID {game['game_id']}] {GAME_NAMES.get(game['game_type'], game['game_type'])} | "
            f"战局码 {game['battle_id']} | "
            f"{self._player_name(game['player1_id'])} vs {self._player_name(game['player2_id'])} | "
            f"开始 {format_time(game['start_time'])} | 结束 {format_time(game['end_time'])} | "
            f"总步数 {game['total_moves']} | 结果 {outcome} | 状态 {status}"
        )

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局数据。")
            return
        print("\n--- 历史对局列表 ---")
        for game in games:
            print(self._format_game_summary(game))
        raw = self._ask("输入对局ID查看详情 (0返回): ")
        if raw == "0":
            return
        game = next((g for g in games if str(g["game_id"]) == raw), None)
        if game is None:
            print("未找到该对局ID。")
            return
        print(f"\n--- 对局 #{game['game_id']} 详情 ---")
        print(f"战局码: {game['battle_id']}")
        print(f"关键走法序列: {game['key_move_sequence'] or '-'}")
        moves = self.db.get_moves(game["game_id"])
        print("完整走法:")
        for index, move in enumerate(moves, 1):
            print(f"  {index:>3}. {move['move_text']}")
        print("操作日志:")
        for log in self.db.list_operation_logs(game["game_id"]):
            print(f"  {format_time(log['timestamp'])} [{log['operation_type']}] {log['detail']}")

    # ----- analysis -----
    def _choose_game_type(self, allow_all=False):
        print("\n--- 选择游戏类型 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        if allow_all:
            print("3. 全部")
        print("0. 返回")
        valid = ["0", "1", "2", "3"] if allow_all else ["0", "1", "2"]
        choice = self._ask_choice("请选择: ", valid)
        if choice == "0":
            return None
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        return "all"

    def analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("1. 玩家活跃度排行 (近7日)")
            print("2. 胜率统计")
            print("3. 开局热力图")
            print("4. 高频走法序列挖掘")
            print("5. 导出CSV")
            print("0. 返回")
            choice = self._ask_choice("请选择: ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                return
            if choice == "1":
                self._activity_screen()
            elif choice == "2":
                self._win_rate_screen()
            elif choice == "3":
                game_type = self._choose_game_type()
                if game_type is None:
                    continue
                grid = self.analytics.get_opening_heatmap(game_type)
                print(self.analytics.render_heatmap(grid, game_type))
            elif choice == "4":
                selected = self._choose_game_type(allow_all=True)
                if selected is None:
                    continue
                self._pattern_screen(None if selected == "all" else selected)
            else:
                self._export_screen()

    def _activity_screen(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对局记录。")
            return
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"第{rank}名  {name}  近7日对局 {count} 场")

    def _win_rate_screen(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(players, 1):
            print(f"{index}. {player.name} [ID: {player.player_id}]")
        raw = self._ask("请选择玩家编号: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(players):
            print("输入无效。")
            return
        player = players[int(raw) - 1]
        selected = self._choose_game_type(allow_all=True)
        if selected is None:
            return
        game_type = None if selected == "all" else selected
        print(f"\n玩家 {player.name} 的胜率统计:")
        print(f"总体胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        for period, label in (("weekly", "周"), ("monthly", "月")):
            print(f"按{label}统计:")
            stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not stats:
                print("  暂无数据")
            for bucket, rate in stats.items():
                print(f"  {bucket}: {rate:.2%}")
        print("按对手等级统计:")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not levels:
            print("  暂无数据")
        for level, rate in levels.items():
            print(f"  {LEVEL_NAMES.get(level, level)}: {rate:.2%}")

    def _pattern_screen(self, game_type):
        patterns = self.analytics.get_move_patterns(game_type, min_support=2, max_length=3)
        if not patterns:
            print("没有满足最小支持度的高频走法序列。")
            return
        print("高频走法序列 (序列 | 支持度):")
        for sequence, support in patterns[:20]:
            print(f"  {sequence} | {support}")

    def _export_screen(self):
        print("\n--- 导出CSV ---")
        for key, (_, label) in REPORT_TYPES.items():
            print(f"{key}. {label}")
        print("0. 返回")
        choice = self._ask_choice("请选择报告类型: ", ["0", "1", "2", "3", "4"])
        if choice == "0":
            return
        report_type = REPORT_TYPES[choice][0]
        selected = self._choose_game_type(allow_all=True)
        if selected is None:
            return
        game_type = None if selected == "all" else selected
        os.makedirs(EXPORT_DIR, exist_ok=True)
        file_name = f"{report_type}_{time.strftime('%Y%m%d_%H%M%S')}.csv"
        path = os.path.join(EXPORT_DIR, file_name)
        self.analytics.export_report(report_type, path, game_type=game_type)
        print(f"报告已导出: {path}")
