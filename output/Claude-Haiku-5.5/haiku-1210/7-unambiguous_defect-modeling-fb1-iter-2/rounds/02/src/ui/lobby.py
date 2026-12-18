"""Command line lobby: main menu, battle setup, history, analysis center and system settings."""
import datetime
import json
import os

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, ConfigManager

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Top-level interactive menu of the system."""

    MAIN_MENU = (
        "1. 开始新对局 (Start New Battle)",
        "2. 继续对局 (Continue Battle)",
        "3. 查看历史数据 (View Historical Data)",
        "4. 数据分析中心 (Data Analysis Center)",
        "5. 退出系统 (Exit System)",
    )

    def __init__(self, db_path=DB_PATH, config_path=CONFIG_PATH):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db, self.config)
        self.analytics = AnalyticsCenter(self.db)

    # ----- input helpers -----
    def _ask(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise SystemExit(0)

    def _ask_index(self, prompt, low, high):
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")

    # ----- main loop -----
    def run(self):
        try:
            self._report_unfinished()
            while True:
                print("\n====== 棋类对战与数据统计系统 ======")
                for line in self.MAIN_MENU:
                    print(line)
                choice = self._ask("请选择功能 (1-5): ")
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
                else:
                    print("输入无效，请输入 1 到 5 之间的数字。")
        finally:
            self.db.close()

    def _report_unfinished(self):
        row = self.db.get_unfinished_game()
        if row is not None:
            label = GAME_LABELS.get(row["game_type"], row["game_type"])
            print(f"提示: 上次退出时有未完成的{label}对局（已记录 {row['total_moves']} 步），"
                  "可通过「继续对局」恢复。")

    # ----- battles -----
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋   2. 中国象棋   0. 返回")
        choice = self._ask_index("请选择棋种 (0-2): ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("请选择玩家1")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}:")
            if not players:
                print("  (暂无玩家)")
            for index, player in enumerate(players, 1):
                mark = " (已选)" if exclude is not None and player.player_id == exclude.player_id else ""
                print(f"  {index}. {player.name} [{player.player_id}]{mark}")
            print("  m. 管理玩家/系统设置    b. 返回")
            raw = self._ask("请输入编号: ").lower()
            if raw == "b":
                return None
            if raw == "m":
                self.system_config_menu()
                continue
            if not raw.isdigit() or not (1 <= int(raw) <= len(players)):
                print("输入无效，请输入列表中的编号。")
                continue
            chosen = players[int(raw) - 1]
            if exclude is not None and chosen.player_id == exclude.player_id:
                print("两名玩家不能相同。")
                continue
            return chosen

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        if player is None:
            player = Player(player_id, self.db.get_player_name(player_id))
        return player

    def _recover_moves(self, row):
        """Choose the most complete move list between the cached sequence and the latest snapshot."""
        moves = row["move_sequence"].split()
        snapshot = self.db.get_latest_snapshot(row["game_id"])
        if snapshot is not None:
            try:
                snapshot_moves = json.loads(snapshot["serialized_state"]).get("moves", [])
                if isinstance(snapshot_moves, list) and len(snapshot_moves) > len(moves):
                    moves = [str(m) for m in snapshot_moves]
            except (ValueError, AttributeError):
                pass
        return moves

    def continue_battle(self):
        row = self.db.get_unfinished_game()
        if row is None:
            print("没有可以继续的未完成对局。")
            return
        game_type = row["game_type"]
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        moves = self._recover_moves(row)
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], row["start_time"], moves)
        except ValueError as exc:
            print(f"对局恢复失败: {exc}")
            return
        print(f"已恢复对局，共 {len(moves)} 步。")
        game.run()

    # ----- history -----
    def _result_label(self, row):
        if row["status"] != "finished":
            return "未完成"
        if row["winner_id"]:
            return f"{self.db.get_player_name(row['winner_id'])} 获胜"
        return "和棋"

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        header = (f"{'编号':<6}{'棋种':<10}{'玩家1':<14}{'玩家2':<14}{'开始时间':<21}"
                  f"{'结束时间':<21}{'步数':<6}{'结果':<16}{'状态'}")
        print("\n" + header)
        print("-" * len(header))
        for row in rows:
            status = "已完成" if row["status"] == "finished" else "未完成"
            print(f"{row['game_id']:<6}{GAME_LABELS.get(row['game_type'], row['game_type']):<10}"
                  f"{self.db.get_player_name(row['player1_id']):<14}"
                  f"{self.db.get_player_name(row['player2_id']):<14}"
                  f"{format_time(row['start_time']):<21}{format_time(row['end_time']):<21}"
                  f"{row['total_moves']:<6}{self._result_label(row):<16}{status}")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 七日对局活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._ask_index("请选择 (0-4): ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_patterns()
            elif choice == 4:
                self._export_report()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            print("最近 7 天没有对局记录。")
            return
        print(f"\n{'排名':<6}{'玩家':<16}{'7日对局数'}")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<6}{name:<16}{count}")

    def _show_win_rate(self):
        player = self._select_player("请选择要统计的玩家")
        if player is None:
            return
        print(f"\n玩家 {player.name} 胜率统计:")
        for game_type in (None, "gomoku", "xiangqi"):
            label = "全部棋种" if game_type is None else GAME_LABELS[game_type]
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {label}: {rate * 100:.1f}%")
        for period in ("weekly", "monthly"):
            name = "按周" if period == "weekly" else "按月"
            print(f"  {name}:")
            items = self.analytics.get_win_rate_by_period(player.player_id, period)
            if not items:
                print("    (无数据)")
            for item in items:
                print(f"    {item['period']}: {item['win_count']}/{item['total_games']} "
                      f"胜率 {item['win_rate'] * 100:.1f}%")
        print("  按对手等级:")
        levels = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        for key, stat in self.analytics.get_win_rate_by_opponent_level(player.player_id).items():
            print(f"    {levels[key]}: {stat['win_count']}/{stat['total_games']} "
                  f"胜率 {stat['win_rate'] * 100:.1f}%")

    def _show_patterns(self):
        _, ascii_map = self.analytics.get_opening_heatmap("gomoku", opening_moves=5)
        print("\n" + ascii_map)
        patterns = self.analytics.mine_sequence_patterns("gomoku", opening_moves=10,
                                                         min_support=2, max_length=3)
        print("\n高频走法序列 (Top 10):")
        if not patterns:
            print("  (暂无满足最小支持度的序列)")
        for sequence, support in patterns[:10]:
            print(f"  {sequence}  (支持度 {support})")

    def _export_report(self):
        print("1. 七日活跃度排行  2. 玩家胜率  3. 分周期胜率  4. 高频走法序列")
        choice = self._ask_index("请选择导出类型 (1-4): ", 1, 4)
        report_type = {1: "activity_ranking", 2: "win_rate",
                       3: "win_rate_by_period", 4: "opening_patterns"}[choice]
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_path = os.path.join(EXPORT_DIR, f"{report_type}_{timestamp}.csv")
        raw = self._ask(f"导出路径 (回车使用 {default_path}): ")
        path = raw or default_path
        if not os.path.isabs(path):
            path = os.path.join(EXPORT_DIR, path)
        try:
            self.analytics.export_csv(report_type, path, days=7, game_type="gomoku")
        except (OSError, ValueError) as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出到 {path}")

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            print("\n--- 系统设置 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("4. 切换棋盘显示风格")
            print("5. 清空所有数据")
            print("0. 返回")
            choice = self._ask_index("请选择 (0-5): ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._create_player_flow()
            elif choice == 2:
                self._delete_player_flow()
            elif choice == 3:
                self._list_players()
            elif choice == 4:
                self._switch_style_flow()
            elif choice == 5:
                self._clear_all_flow()

    def _create_player_flow(self):
        name = self._ask(f"请输入玩家名称 (1-12 个字符): ")
        player = self.players.create_player(name)
        if player is None:
            print(f"创建失败：名称为空、重复、超过 12 个字符，或已达到玩家数量上限 "
                  f"({self.config.get_max_player_profiles()})。")
        else:
            print(f"玩家创建成功: {player.name} [{player.player_id}]")

    def _delete_player_flow(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家可删除。")
            return
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} [{player.player_id}]")
        index = self._ask_index(f"请选择要删除的玩家 (1-{len(players)}): ", 1, len(players))
        player = players[index - 1]
        if self.players.delete_player(player.player_id):
            print(f"已删除玩家 {player.name}。")
        else:
            print("删除失败：该玩家存在未完成的对局。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        print(f"\n{'编号':<12}{'名称':<16}{'创建时间'}")
        for player in players:
            print(f"{player.player_id:<12}{player.name:<16}{format_time(player.created_at)}")

    def _switch_style_flow(self):
        current = STYLE_LABELS.get(self.config.get_board_display_style(), "标准")
        print(f"当前显示风格: {current}")
        for index, style in enumerate(DISPLAY_STYLES, 1):
            print(f"  {index}. {STYLE_LABELS[style]}")
        index = self._ask_index("请选择风格 (1-3): ", 1, len(DISPLAY_STYLES))
        self.config.set_board_display_style(DISPLAY_STYLES[index - 1])
        print(f"棋盘显示风格已切换为 {STYLE_LABELS[DISPLAY_STYLES[index - 1]]}。")

    def _clear_all_flow(self):
        confirm = self._ask("警告: 将清空所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
