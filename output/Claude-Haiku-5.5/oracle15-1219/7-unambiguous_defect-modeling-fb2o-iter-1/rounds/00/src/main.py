"""Entry point: command line board game battle and data statistics system."""

import os
import sys
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.player import Player, PlayerManager  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import (  # noqa: E402
    DEFAULT_DB_PATH,
    DISPLAY_STYLES,
    STORAGE_DIR,
    ConfigManager,
)
from utils.console import print_table, read_choice, read_int, read_yes_no  # noqa: E402

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
RESULT_NAMES = {"win": "胜利", "draw": "和棋"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


class Application:
    """Main menu controller tying together storage, games and analytics."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db, self.config.max_player_profiles)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ----- top level -----
    def run(self):
        self._startup_check()
        try:
            while self.running:
                self._print_main_menu()
                choice = read_choice("请选择功能: ", ["1", "2", "3", "4", "5", "c", "C"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.running = False
                    print("感谢使用，再见！")
                else:
                    self.system_config()
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在保存数据...")
        finally:
            self._shutdown()

    def _print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("C. 系统配置（玩家管理 / 显示样式 / 清空数据）")

    def _startup_check(self):
        unfinished = self.db.list_unfinished_games()
        if self.config.last_exit_time:
            print(f"上次退出时间: {self.config.last_exit_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if unfinished:
            print(f"[恢复] 检测到 {len(unfinished)} 场未完成的对局（已按最近缓存保存），可在【继续对局】中恢复。")

    def _shutdown(self):
        try:
            self.config.set_last_exit_time(datetime.now())
        except OSError:
            pass
        self.db.close()

    def _player_or_placeholder(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"{player_id}(已删除)")

    def _select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            if not players:
                print("暂无玩家档案，请先在【系统配置 -> 玩家档案管理】中创建玩家。")
                return None
            print(f"\n{title}:")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} (ID: {player.player_id})")
            print("  0. 取消")
            raw = input("输入编号或玩家ID: ").strip()
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                selected = players[int(raw) - 1]
            else:
                selected = self.players.get_player(raw.upper())
            if selected is None:
                print("无效的选择，请重新输入。")
                continue
            if exclude is not None and selected.player_id == exclude:
                print("两名玩家不能是同一人，请重新选择。")
                continue
            return selected

    # ----- battles -----
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("0. 返回")
        choice = read_choice("请选择游戏类型: ", ["0", "1", "2"])
        if choice == "0":
            return
        player1 = self._select_player("选择 1 号玩家（五子棋黑方 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._select_player("选择 2 号玩家（五子棋白方 / 象棋黑方）", exclude=player1.player_id)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.run()

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        names = self.db.get_player_names()
        rows = []
        for index, record in enumerate(unfinished, start=1):
            rows.append([
                index,
                record["game_id"],
                GAME_NAMES.get(record["game_type"], record["game_type"]),
                names.get(record["player1_id"], record["player1_id"]),
                names.get(record["player2_id"], record["player2_id"]),
                _fmt_time(record["start_time"]),
                record["total_moves"],
            ])
        print_table(["编号", "对局ID", "类型", "玩家1", "玩家2", "开始时间", "已走步数"], rows)
        choice = read_int("请选择要继续的对局编号(0 取消): ", 0, len(unfinished))
        if choice == 0:
            return
        record = unfinished[choice - 1]
        player1 = self._player_or_placeholder(record["player1_id"])
        player2 = self._player_or_placeholder(record["player2_id"])
        tokens = (record["move_sequence"] or "").split()
        try:
            if record["game_type"] == "gomoku":
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            game.resume(record["game_id"], tokens)
        except ValueError as error:
            print(f"恢复失败: {error}")
            return
        print("对局已恢复，继续进行。")
        game.run()

    def view_history(self):
        games = self.db.list_games()
        names = self.db.get_player_names()
        rows = []
        for game in games:
            winner = names.get(game["winner_id"], game["winner_id"]) if game["winner_id"] else "-"
            key_sequence = game["key_move_sequence"] or "-"
            if len(key_sequence) > 30:
                key_sequence = key_sequence[:27] + "..."
            result = game["victory_result"] or "-"
            rows.append([
                game["game_id"],
                GAME_NAMES.get(game["game_type"], game["game_type"]),
                names.get(game["player1_id"], game["player1_id"]),
                names.get(game["player2_id"], game["player2_id"]),
                _fmt_time(game["start_time"]),
                _fmt_time(game["end_time"]),
                game["total_moves"],
                RESULT_NAMES.get(result, result) if result in RESULT_NAMES else result,
                key_sequence,
                STATUS_NAMES.get(game["status"], game["status"]),
                "是" if game["forfeited"] else "否",
                winner,
            ])
        print("\n--- 历史对局记录 ---")
        print_table(
            ["对局ID", "游戏", "玩家1", "玩家2", "开始时间", "结束时间", "总步数",
             "胜负结果", "关键走法", "状态", "认输", "获胜者"],
            rows,
        )

    # ----- analytics -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 7日对局活跃度排行")
            print("2. 胜率统计")
            print("3. 开局序列模式与热力图")
            print("4. 导出分析结果(CSV)")
            print("0. 返回")
            choice = read_choice("请选择: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening_analysis()
            else:
                self._export_csv()

    def _show_activity_ranking(self):
        rankings = self.analytics.get_frequency_rankings(7)
        rows = [[item.rank, item.player_name, item.battle_count] for item in rankings]
        print("\n--- 近7日对局频率排行（滑动窗口） ---")
        print_table(["排名", "玩家", "7日对局数"], rows)

    def _show_win_rate(self):
        player = self._select_player("选择要统计的玩家")
        if player is None:
            return
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = read_choice("请选择: ", ["1", "2", "3"])
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[type_choice]
        print("统计周期: 1. 按周  2. 按月")
        period_choice = read_choice("请选择: ", ["1", "2"])
        period_type = "week" if period_choice == "1" else "month"

        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总胜率: {overall * 100:.2f}%")
        stats = self.analytics.get_win_rate_statistics(player.player_id, game_type, period_type)
        level_names = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        rows = []
        for stat in stats:
            rows.append([
                stat.period_start.isoformat(),
                GAME_NAMES.get(stat.game_type, stat.game_type),
                level_names.get(stat.opponent_level, stat.opponent_level),
                stat.total_games,
                f"{stat.win_rate * 100:.2f}%",
            ])
        print_table(["周期起始", "游戏", "对手水平", "场次", "胜率"], rows)

    def _show_opening_analysis(self):
        print("游戏类型: 1. 五子棋  2. 中国象棋")
        choice = read_choice("请选择: ", ["1", "2"])
        game_type = "gomoku" if choice == "1" else "xiangqi"
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print("\n" + heatmap.ascii_output)
        patterns = self.analytics.mine_sequence_patterns(game_type)
        rows = [[p.sequence, p.support] for p in patterns[:10]]
        print("\n--- 高频开局序列模式（Top 10） ---")
        print_table(["序列", "支持度(对局数)"], rows)

    def _export_csv(self):
        default_path = os.path.join(STORAGE_DIR, "analysis_export.csv")
        raw = input(f"导出路径（回车使用默认 {default_path}）: ").strip()
        path = raw or default_path
        try:
            result = self.analytics.export_analysis_csv(path)
        except OSError as error:
            print(f"导出失败: {error}")
            return
        print(f"分析结果已导出至: {result.file_path}（含字段说明表头）")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家档案管理")
            print("2. 棋盘显示样式切换")
            print("3. 清空全部系统数据")
            print("0. 返回")
            choice = read_choice("请选择: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self.manage_players()
            elif choice == "2":
                self.change_display_style()
            else:
                self.clear_all_data()

    def manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n--- 玩家档案（{len(players)}/{self.config.max_player_profiles}） ---")
            if players:
                for player in players:
                    created = player.created_at.strftime("%Y-%m-%d") if player.created_at else "-"
                    print(f"  {player.player_id}  {player.name}  (创建于 {created})")
            else:
                print("  （暂无玩家）")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = read_choice("请选择: ", ["0", "1", "2"])
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称（1-16 个字符）: ").strip()
                player = self.players.create_player(name)
                if player:
                    print(f"玩家创建成功，ID: {player.player_id}")
                else:
                    print("创建失败：名称为空/过长、名称已存在，或玩家档案已达上限。")
            else:
                player_id = input("请输入要删除的玩家ID: ").strip().upper()
                if not player_id:
                    continue
                if read_yes_no(f"确认删除玩家 {player_id}？(y/n): "):
                    if self.players.delete_player(player_id):
                        print("玩家已删除。")
                    else:
                        print("未找到该玩家ID。")

    def change_display_style(self):
        current = STYLE_NAMES.get(self.config.display_style, self.config.display_style)
        print(f"\n当前棋盘显示样式: {current}")
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = read_choice("请选择: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = DISPLAY_STYLES[int(choice) - 1]
        if self.config.set_display_style(style):
            print(f"棋盘显示样式已切换为: {STYLE_NAMES[style]}")

    def clear_all_data(self):
        print("警告：此操作将删除所有对局记录、玩家档案与系统配置，并恢复默认状态。")
        confirm = input("请输入 YES 确认清空: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.players.max_profiles = self.config.max_player_profiles
        print("系统数据已清空，已恢复默认状态。")


def main():
    app = Application()
    app.run()


if __name__ == "__main__":
    main()
