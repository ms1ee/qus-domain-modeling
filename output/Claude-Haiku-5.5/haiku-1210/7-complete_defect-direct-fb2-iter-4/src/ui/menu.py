"""Command line user interface: main menu, battle selection, history, analysis and config."""

import os
import time
import unicodedata

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.base import RESULT_TEXT
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DATA_DIR, DEFAULT_DB_PATH, ConfigManager

MAIN_OPTIONS = ["开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统"]
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def display_width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def pad(text, width):
    text = str(text)
    return text + " " * max(0, width - display_width(text))


def print_table(headers, rows):
    headers = [str(h) for h in headers]
    text_rows = [[("" if cell is None else str(cell)) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in text_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))
    header_line = "  ".join(pad(h, w) for h, w in zip(headers, widths))
    print(header_line)
    print("-" * display_width(header_line))
    for row in text_rows:
        print("  ".join(pad(cell, w) for cell, w in zip(row, widths)))


def format_timestamp(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def ask_choice(prompt, valid):
    """Repeat the prompt until the user enters one of the valid options."""
    while True:
        text = input(prompt).strip().lower()
        if text in valid:
            return text
        print("输入无效，请输入可选编号：" + " / ".join(valid))


def ask_positive_int(prompt, default):
    while True:
        text = input(prompt).strip()
        if not text:
            return default
        if text.isdigit() and int(text) > 0:
            return int(text)
        print("输入无效，请输入正整数。")


class MainMenu:
    """Top-level application controller."""

    def __init__(self, db_path=None):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.active_game = None

    # ----- lifecycle -----
    def run(self):
        try:
            self._startup_check()
            while True:
                self._print_main_menu()
                choice = input("请选择功能编号 (1-5): ").strip().lower()
                if choice == "c":
                    self._system_config()
                elif choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                else:
                    print("输入无效，请输入 1 到 5 之间的数字（或输入 c 进入系统配置）。")
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在安全退出...")
        finally:
            self._shutdown()

    def _startup_check(self):
        unfinished = self.db.get_unfinished_games()
        if self.config.get("last_exit_clean") is False and unfinished:
            ids = ", ".join(str(g["game_id"]) for g in unfinished)
            print(f"检测到上次异常退出，已保留未完成对局：{ids}。")
            print("可通过“继续对局”恢复，已缓存的着法将被还原。")
        elif unfinished:
            print(f"提示：当前有 {len(unfinished)} 场未完成的对局，可通过“继续对局”恢复。")
        self.config.set("last_exit_clean", False)

    def _shutdown(self):
        try:
            if self.active_game is not None and not self.active_game.finished:
                self.active_game.suspend()
                self.active_game = None
            self.config.set("last_exit_clean", True)
        except OSError:
            pass
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, name in enumerate(MAIN_OPTIONS, 1):
            print(f"  {index}. {name}")
        print("  c. 系统配置（玩家管理 / 显示样式 / 清空数据）")
        print("=============================================")

    # ----- 1. new battle -----
    def _start_new_battle(self):
        print("\n请选择对局类型：")
        print("  1. 五子棋    2. 中国象棋    0. 返回")
        choice = ask_choice("请输入编号: ", ("0", "1", "2"))
        if choice == "0":
            return
        game_class = GomokuGame if choice == "1" else XiangqiGame
        first_label = "黑方●" if choice == "1" else "红方"
        second_label = "白方○" if choice == "1" else "黑方"
        player1 = self._select_player(f"选择玩家1（{first_label}，先手）")
        if player1 is None:
            return
        player2 = self._select_player(
            f"选择玩家2（{second_label}）", exclude_id=player1.player_id
        )
        if player2 is None:
            return
        game = game_class(player1, player2, self.db, self.config)
        self._run_game(game)

    def _select_player(self, title, exclude_id=None):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家，请先在“系统配置”中创建玩家。")
            return None
        while True:
            print(f"\n{title}：")
            for player in players:
                print(f"  ID {player.player_id}: {player.name}")
            text = input("请输入玩家ID（0 取消）: ").strip()
            if text == "0":
                return None
            if not text.isdigit():
                print("输入无效，请输入数字形式的玩家ID。")
                continue
            pid = int(text)
            if pid == exclude_id:
                print("该玩家已是对手，请选择其他玩家。")
                continue
            player = self.players.get_player(pid)
            if player is None:
                print("未找到该玩家ID，请重新输入。")
                continue
            return player

    def _run_game(self, game):
        self.active_game = game
        game.run()
        self.active_game = None
        if game.finished:
            print(f"\n对局结束：{game.describe_result()}")
        else:
            print("对局已暂停。")

    # ----- 2. continue battle -----
    def _continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("没有可继续的未完成对局。")
            return
        rows = []
        for g in records:
            rows.append([
                g["game_id"],
                GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                self.db.get_player_name(g["player1_id"]),
                self.db.get_player_name(g["player2_id"]),
                format_timestamp(g["start_time"]),
                g["total_moves"],
            ])
        print_table(["ID", "类型", "玩家1", "玩家2", "开始时间", "已走手数"], rows)
        text = input("请输入要继续的对局ID（0 返回）: ").strip()
        if text == "0" or not text:
            return
        if not text.isdigit():
            print("输入无效，请输入对局ID。")
            return
        record = next((g for g in records if g["game_id"] == int(text)), None)
        if record is None:
            print("未找到该未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家已被删除，无法恢复该对局。")
            return
        game_class = GAME_CLASSES.get(record["game_type"])
        if game_class is None:
            print("未知的对局类型，无法恢复。")
            return
        game = game_class(player1, player2, self.db, self.config)
        if not game.restore(record):
            print("对局着法记录异常，无法恢复。")
            return
        print(f"已恢复对局 #{record['game_id']}，共 {len(game.move_tokens)} 手。")
        self._run_game(game)

    # ----- 3. history -----
    def _view_history(self):
        games = self.db.get_games()
        if not games:
            print("暂无历史对局记录。")
            return
        rows = []
        for g in games:
            winner = self.db.get_player_name(g["winner_id"]) if g["winner_id"] is not None else "-"
            status = "已结束" if g["status"] == "finished" else "进行中"
            reason = RESULT_TEXT.get(g["result_reason"], g["result_reason"] or "-")
            rows.append([
                g["game_id"],
                GAME_TYPE_NAMES.get(g["game_type"], g["game_type"]),
                self.db.get_player_name(g["player1_id"]),
                self.db.get_player_name(g["player2_id"]),
                format_timestamp(g["start_time"]),
                format_timestamp(g["end_time"]),
                g["total_moves"],
                winner,
                status,
                reason,
            ])
        print_table(
            ["ID", "类型", "玩家1", "玩家2", "开始时间", "结束时间", "手数", "胜者", "状态", "结果"],
            rows,
        )
        text = input("输入对局ID查看完整着法与操作日志（回车返回）: ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入无效，请输入对局ID。")
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("未找到该对局。")
            return
        tokens = [t for t in (game["move_sequence"] or "").split(";") if t]
        print(f"对局 #{game['game_id']} 着法（共 {len(tokens)} 手）：")
        for start in range(0, len(tokens), 10):
            chunk = [f"{n + 1}.{tokens[n]}" for n in range(start, min(start + 10, len(tokens)))]
            print("  " + "  ".join(chunk))
        logs = self.db.get_operation_logs(game["game_id"])
        print(f"操作日志（{len(logs)} 条）：")
        for log in logs:
            print(f"  [{format_timestamp(log['timestamp'])}] {log['action']} {log['detail']}")

    # ----- 4. analysis center -----
    def _analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("  1. 近7天玩家活跃度排行（滑动窗口）")
            print("  2. 玩家胜率统计（可按对局类型）")
            print("  3. 胜率时间段统计（周/月）与对手等级胜率")
            print("  4. 开局热力图（ASCII）")
            print("  5. 高频着法序列挖掘（PrefixSpan）")
            print("  6. 导出分析报告（CSV）")
            print("  0. 返回主菜单")
            choice = ask_choice("请输入编号: ", ("0", "1", "2", "3", "4", "5", "6"))
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_period_stats()
            elif choice == "4":
                self._show_heatmap()
            elif choice == "5":
                self._show_sequences()
            elif choice == "6":
                self._export_report()

    def _show_activity(self):
        days = ask_positive_int("统计天数（默认 7）: ", 7)
        ranking = self.analytics.get_activity_ranking(days)
        if not ranking:
            print(f"最近 {days} 天内没有对局记录。")
            return
        rows = [[i, name, count] for i, (name, count) in enumerate(ranking, 1)]
        print_table(["排名", "玩家", f"近{days}天对局数"], rows)

    def _ask_player_id(self, prompt):
        text = input(prompt).strip()
        if not text.isdigit():
            print("输入无效，请输入玩家ID。")
            return None
        player = self.players.get_player(int(text))
        if player is None:
            print("未找到该玩家ID。")
            return None
        return player

    @staticmethod
    def _ask_game_type_optional():
        print("对局类型：1. 五子棋  2. 中国象棋  0. 全部")
        choice = ask_choice("请输入编号: ", ("0", "1", "2"))
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _show_win_rate(self):
        player = self._ask_player_id("请输入玩家ID: ")
        if player is None:
            return
        game_type = self._ask_game_type_optional()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        type_name = GAME_TYPE_NAMES.get(game_type, "全部类型")
        print(f"{player.name} 在 {type_name} 中的胜率：{rate * 100:.1f}%")

    def _show_period_stats(self):
        player = self._ask_player_id("请输入玩家ID: ")
        if player is None:
            return
        game_type = self._ask_game_type_optional()
        period = "weekly"
        print("统计周期：1. 按周  2. 按月")
        if ask_choice("请输入编号: ", ("1", "2")) == "2":
            period = "monthly"
        result = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
        if not result:
            print("该玩家暂无已结束的对局。")
        else:
            rows = [[key, f"{rate * 100:.1f}%"] for key, rate in result.items()]
            print_table(["时间段", "胜率"], rows)
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        names = {1: "新手(0-2胜)", 2: "进阶(3-9胜)", 3: "高手(10胜以上)"}
        if levels:
            rows = [[names.get(level, level), f"{rate * 100:.1f}%"] for level, rate in levels.items()]
            print("按对手等级的胜率：")
            print_table(["对手等级", "胜率"], rows)

    def _show_heatmap(self):
        print("对局类型：1. 五子棋  2. 中国象棋")
        choice = ask_choice("请输入编号: ", ("1", "2"))
        game_type = "gomoku" if choice == "1" else "xiangqi"
        moves = ask_positive_int("统计前几手（默认 10）: ", 10)
        print(self.analytics.get_opening_heatmap(game_type, moves))

    def _show_sequences(self):
        game_type = self._ask_game_type_optional()
        support = ask_positive_int("最小支持度（默认 2）: ", 2)
        length = ask_positive_int("最大序列长度（默认 3）: ", 3)
        results = self.analytics.get_frequent_sequences(game_type, support, length)[:20]
        if not results:
            print("未发现满足条件的高频着法序列。")
            return
        rows = [[" -> ".join(pattern), count] for pattern, count in results]
        print_table(["着法序列", "支持度(局数)"], rows)

    def _export_report(self):
        default_path = os.path.join(DATA_DIR, "analysis_report.csv")
        path = input(f"导出路径（默认 {default_path}）: ").strip() or default_path
        days = ask_positive_int("活跃度统计天数（默认 7）: ", 7)
        try:
            self.analytics.export_report_csv(path, days=days)
            print(f"分析报告已导出至：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ----- 5. system config (entered with 'c') -----
    def _system_config(self):
        while True:
            style = self.config.get_board_style()
            print("\n========== 系统配置 ==========")
            print("  1. 创建玩家")
            print("  2. 删除玩家")
            print("  3. 查看玩家列表")
            print(f"  4. 切换棋盘样式（当前：{STYLE_NAMES.get(style, style)}）")
            print("  5. 清空全部系统数据（恢复默认状态）")
            print("  0. 返回主菜单")
            choice = ask_choice("请输入编号: ", ("0", "1", "2", "3", "4", "5"))
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                self._delete_player()
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                self._switch_style()
            elif choice == "5":
                self._clear_all_data()

    def _create_player(self):
        name = input("请输入玩家名称（1-12个字符）: ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、超过12个字符或已存在。")
        else:
            print(f"玩家创建成功：{player.name}（ID {player.player_id}）")

    def _delete_player(self):
        text = input("请输入要删除的玩家ID: ").strip()
        if not text.isdigit():
            print("输入无效，请输入玩家ID。")
            return
        player = self.players.get_player(int(text))
        if player is None:
            print("未找到该玩家ID。")
            return
        if not self._confirm_action(f"确认删除玩家 {player.name} 吗？(y/n): "):
            return
        if self.players.delete_player(player.player_id):
            print("玩家已删除（其历史对局记录保留）。")
        else:
            print("删除失败。")

    def _list_players(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        print_table(["ID", "名称"], [[p.player_id, p.name] for p in players])

    def _switch_style(self):
        print("棋盘样式：1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)")
        choice = ask_choice("请输入编号: ", tuple(STYLE_CHOICES.keys()))
        style = STYLE_CHOICES[choice]
        if self.config.set_board_style(style):
            print(f"棋盘样式已切换为：{STYLE_NAMES[style]}")
        else:
            print("切换失败：不支持的样式。")

    def _clear_all_data(self):
        text = input("此操作将删除全部对局、玩家与日志数据，且不可恢复。输入 YES 确认: ").strip()
        if text != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("系统数据已清空，已恢复为默认状态。")

    @staticmethod
    def _confirm_action(prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")
