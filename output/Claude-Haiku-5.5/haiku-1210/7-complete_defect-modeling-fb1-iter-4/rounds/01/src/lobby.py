"""Command line lobby: main menu, system configuration, history and analysis screens."""
import os
import time

from data.database import DatabaseManager, DEFAULT_DB_PATH
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES
import json

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
MENU_ITEMS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameLobby:
    def __init__(self, db_path=None):
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.config = ConfigManager()
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True
        self.active_game = None

    # ----- input helpers -----
    def _read_choice(self, prompt, low, high):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print(f"输入无效, 请输入 {low}-{high} 之间的数字。")

    # ----- lifecycle -----
    def run(self):
        try:
            self._show_recovery_notice()
            while self.running:
                self._print_menu()
                choice = self._read_choice("请选择功能 (1-5): ", 1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    self.running = False
                    print("感谢使用, 再见!")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入中断, 正在安全退出...")
        finally:
            self._shutdown()

    def _shutdown(self):
        if self.active_game is not None and not self.active_game.finished:
            try:
                self.active_game.save_state()
            except Exception as exc:  # keep shutdown robust
                print(f"保存对局失败: {exc}")
        self.active_game = None
        self.db.set_unfinished_game(self.db.get_unfinished_game_id(), time.time())
        self.db.close()

    def _show_recovery_notice(self):
        game_id = self.db.get_unfinished_game_id()
        if game_id is not None:
            print(f"检测到未完成的对局 (ID: {game_id}), 可选择“继续对局”从缓存恢复。")

    def _print_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        for idx, item in enumerate(MENU_ITEMS, start=1):
            print(f"{idx}. {item}")

    # ----- game creation -----
    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _play(self, game):
        self.active_game = game
        game.run()
        self.active_game = None

    # ----- 1. start new battle -----
    def start_new_battle(self):
        if self.db.get_unfinished_game_id() is not None:
            print("存在未完成的对局, 请先选择“继续对局”并完成或认输结束。")
            return
        while True:
            print("\n== 开始新对局 ==")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 系统配置")
            print("0. 返回")
            choice = self._read_choice("请选择 (0-3): ", 0, 3)
            if choice == 0:
                return
            if choice == 3:
                self.system_config()
                continue
            game_type = "gomoku" if choice == 1 else "xiangqi"
            player1, player2 = self._select_two_players()
            if player1 is None:
                continue
            game = self._create_game(game_type, player1, player2)
            self._play(game)
            return

    def _select_two_players(self):
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家数量不足两人, 请先在“系统配置”中创建玩家。")
            return None, None
        print("\n可选玩家:")
        for idx, p in enumerate(players, start=1):
            print(f"{idx}. {p.name} (ID: {p.player_id})")
        first = self._read_choice(f"选择玩家1 (1-{len(players)}): ", 1, len(players))
        while True:
            second = self._read_choice(f"选择玩家2 (1-{len(players)}): ", 1, len(players))
            if second != first:
                break
            print("两名玩家不能相同, 请重新选择。")
        return players[first - 1], players[second - 1]

    # ----- 2. continue battle -----
    def continue_battle(self):
        game_id = self.db.get_unfinished_game_id()
        if game_id is None:
            print("当前没有未完成的对局。")
            return
        record = self.db.get_game(game_id)
        if record is None or record["status"] == "finished":
            print("未完成对局记录异常, 已清除。")
            self.db.set_unfinished_game(None, time.time())
            return
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失, 无法恢复。")
            return
        cache = self.db.get_latest_cache(game_id)
        saved_moves = []
        if cache is not None:
            try:
                saved_moves = json.loads(cache["state_data"])
            except ValueError:
                saved_moves = []
        game = self._create_game(record["game_type"], player1, player2)
        try:
            game.restore(game_id, saved_moves)
        except (ValueError, IndexError, TypeError) as exc:
            print(f"对局恢复失败: {exc}")
            return
        print(f"已从缓存恢复对局 (ID: {game_id}), 共 {len(game.moves)} 步。")
        self._play(game)

    # ----- 3. history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.player_manager.list_players()}
        print("\nID   类型      玩家1        玩家2        开始时间             结束时间             步数  结果     状态")
        for g in games:
            p1 = names.get(g["player1_id"], g["player1_id"])
            p2 = names.get(g["player2_id"], g["player2_id"])
            if g["victory_result"] == "win" and g["winner_id"]:
                result = "胜者: " + names.get(g["winner_id"], g["winner_id"])
            elif g["victory_result"] == "draw":
                result = "平局"
            else:
                result = "进行中"
            status = "已结束" if g["status"] == "finished" else "未完成"
            print(
                f"{g['game_id']:<4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                f"{p1:<12} {p2:<12} {_fmt_time(g['start_time']):<20} {_fmt_time(g['end_time']):<20} "
                f"{g['total_moves']:<5} {result:<8} {status}"
            )
        text = input("输入对局ID查看详情 (直接回车返回): ").strip()
        if not text:
            return
        if not text.isdigit():
            print("请输入有效的对局ID。")
            return
        game_id = int(text)
        record = self.db.get_game(game_id)
        if record is None:
            print("未找到该对局。")
            return
        print(f"对局 {game_id} 详情:")
        print(f"  类型: {GAME_NAMES.get(record['game_type'], record['game_type'])}")
        print(f"  着法序列: {record['move_sequence'] or '(无)'}")
        for log in self.db.get_operation_logs(game_id):
            print(f"  [{_fmt_time(log['timestamp'])}] {log['operation']}: {log['details']}")

    # ----- 4. analysis center -----
    def analysis_center(self):
        while True:
            print("\n== 数据分析中心 ==")
            print("1. 近7日活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._read_choice("请选择 (0-4): ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对局记录。")
            return
        print("近7日对局频次排行:")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank}. {name}: {count} 局")

    def _choose_game_type(self):
        print("对局类型: 0=全部 1=五子棋 2=中国象棋")
        choice = self._read_choice("请选择 (0-2): ", 0, 2)
        return {0: None, 1: "gomoku", 2: "xiangqi"}[choice]

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        for idx, p in enumerate(players, start=1):
            print(f"{idx}. {p.name}")
        index = self._read_choice(f"选择玩家 (1-{len(players)}): ", 1, len(players))
        player = players[index - 1]
        game_type = self._choose_game_type()
        label = GAME_NAMES.get(game_type, "全部") if game_type else "全部"
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 在 {label} 中的胜率: {rate * 100:.2f}%")
        for period in ("weekly", "monthly"):
            name = "按周" if period == "weekly" else "按月"
            print(f"{name}胜率:")
            rows = self.analytics.get_win_rate_by_period(player.player_id, game_type, period)
            if not rows:
                print("  暂无数据")
            for label_p, r, total in rows:
                print(f"  {label_p}: {r * 100:.2f}% ({total} 局)")
        print("按对手等级胜率:")
        level_names = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        for level, (r, total) in self.analytics.get_win_rate_by_opponent_level(
            player.player_id, game_type
        ).items():
            print(f"  {level_names[level]}: {r * 100:.2f}% ({total} 局)")

    def _show_heatmap(self):
        game_type = self._read_choice("选择类型 (1=五子棋 2=中国象棋): ", 1, 2)
        game_type = "gomoku" if game_type == 1 else "xiangqi"
        print(self.analytics.get_opening_heatmap(game_type))
        patterns = self.analytics.mine_frequent_patterns(game_type, min_support=2, max_len=3)
        print("\n高频走法序列 (前10步, 支持度>=2):")
        if not patterns:
            print("  暂无满足条件的高频序列")
        for seq, support in patterns[:10]:
            print(f"  {seq}  (支持度 {support})")

    def _export_csv(self):
        path = input("导出文件路径 (默认 analysis_export.csv): ").strip() or "analysis_export.csv"
        try:
            self.analytics.export_csv(path, days=7)
            print(f"分析结果已导出到: {os.path.abspath(path)}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ----- 5. system configuration (reachable from 开始新对局) -----
    def system_config(self):
        while True:
            print("\n== 系统配置 ==")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回")
            choice = self._read_choice("请选择 (0-3): ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._choose_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            print("\n== 玩家管理 ==")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("0. 返回")
            choice = self._read_choice("请选择 (0-3): ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称 (1-20字符): ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败: 名称为空、超过20个字符或已存在。")
                else:
                    print(f"创建成功: {player.name} (ID: {player.player_id})")
            elif choice == 2:
                pid = input("请输入要删除的玩家ID: ").strip()
                if self.player_manager.delete_player(pid):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")
            else:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print(f"{p.player_id}  {p.name}  创建于 {_fmt_time(p.created_at)}")

    def _choose_board_style(self):
        current = self.config.get_board_style()
        print(f"当前棋盘样式: {STYLE_NAMES.get(current, current)}")
        for idx, style in enumerate(BOARD_STYLES, start=1):
            print(f"{idx}. {STYLE_NAMES[style]}")
        choice = self._read_choice("请选择 (1-3): ", 1, 3)
        self.config.set_board_style(BOARD_STYLES[choice - 1])
        print(f"棋盘样式已切换为: {STYLE_NAMES[BOARD_STYLES[choice - 1]]}")

    def _clear_all_data(self):
        confirm = input("此操作将清空所有对局、玩家与记录并恢复默认设置, 输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.active_game = None
        print("所有数据已清空, 系统已恢复默认状态。")
