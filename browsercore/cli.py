"""小狗浏览器 CLI：gui / open / resolve / bookmarks / history / downloads /
block-test / reader / version。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import (FINGERPRINT_HONEST_NOTE, KNOWN_SUBSCRIPTIONS, READER_THEMES,
                   add_custom_rule, list_custom_rules, make_hide_rule,
                   normalize_reader_prefs, remove_custom_rule,
                   subscription_update_due,
                   SEARCH_ENGINES, SHIELD_LEVEL_LABELS, SHIELD_SITE_LABELS,
                   SPACE_COLORS, AdBlocker, Store, __version__,
                   cache_subscription, extract_readable, fetch_subscription,
                   load_shield_settings, load_spaces, make_split,
                   normalize_split, resolve_input, save_shield_settings,
                   save_spaces, search_palette, set_site_exception,
                   split_close, strip_tracking_params, subscription_stats,
                   translate_page_url)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="puppy-browser",
                                     description="小狗浏览器")
    sub = parser.add_subparsers(dest="cmd")
    p_gui = sub.add_parser("gui", help="启动浏览器")
    p_gui.add_argument("urls", nargs="*")
    p_gui.add_argument("--private", action="store_true", help="无痕窗口")
    p_open = sub.add_parser("open", help="用浏览器打开网址/搜索词")
    p_open.add_argument("text", nargs="+")
    p_open.add_argument("--private", action="store_true")
    p_res = sub.add_parser("resolve", help="地址栏解析预览")
    p_res.add_argument("text", nargs="+")
    p_res.add_argument("--engine", default="puppy",
                       choices=list(SEARCH_ENGINES))
    sub.add_parser("bookmarks", help="列书签")
    sub.add_parser("history", help="列历史")
    sub.add_parser("downloads", help="列下载")
    p_block = sub.add_parser("block-test", help="测拦截规则")
    p_block.add_argument("url")
    p_block.add_argument("--page", default="")
    p_block.add_argument("--rules", help="额外规则文件")
    p_block.add_argument("--level", choices=["off", "standard", "strict"],
                         help="临时指定 Shields 等级（默认读已保存设置）")
    p_read = sub.add_parser("reader", help="阅读模式提取本地 HTML")
    p_read.add_argument("file")
    p_read.add_argument("--theme", default="light", choices=list(READER_THEMES))
    p_read.add_argument("--font-size", type=int, default=18)
    p_read.add_argument("--width", type=int, default=720)
    p_read.add_argument("--serif", action="store_true", help="衬线字体")
    p_hide = sub.add_parser("hide-rule", help="元素隐藏规则 list/add/remove（学 uBO 拾取器）")
    p_hide.add_argument("action", choices=["list", "add", "remove"])
    p_hide.add_argument("args", nargs="*", help="add: <host> <selector>；remove: <完整规则>")
    sub.add_parser("version", help="版本")
    p_sub = sub.add_parser("subscriptions", help="规则订阅 list/update/import")
    p_sub.add_argument("action", choices=["list", "update", "import", "due"])
    p_sub.add_argument("file", nargs="?")
    p_sub.add_argument("--if-due", action="store_true",
                       help="仅到期才更新（间隔见设置 subscription_interval_hours，默认24h）")
    p_perm = sub.add_parser("permissions", help="站点权限 list/set/clear")
    p_perm.add_argument("action", choices=["list", "set", "clear"])
    p_perm.add_argument("host", nargs="?")
    p_perm.add_argument("kind", nargs="?")
    p_perm.add_argument("decision", nargs="?")
    p_tr = sub.add_parser("translate-url", help="整页翻译链接预览")
    p_tr.add_argument("url")
    p_pal = sub.add_parser("palette", help="命令面板搜索预览")
    p_pal.add_argument("query", nargs="*")
    p_sh = sub.add_parser(
        "shields", help="Shields 站点防护 show/set-level/set-site/"
        "fingerprint/site-fingerprint/stats")
    p_sh.add_argument("action", nargs="?", default="show",
                      choices=["show", "set-level", "set-site",
                               "fingerprint", "site-fingerprint", "stats",
                               "clear-stats"])
    p_sh.add_argument("args", nargs="*")
    p_sp = sub.add_parser(
        "spaces", help="空间 list/create/rename/delete/switch/show/set")
    p_sp.add_argument("action", nargs="?", default="list",
                      choices=["list", "create", "rename", "delete",
                               "switch", "show", "set"])
    p_sp.add_argument("args", nargs="*")
    p_sp.add_argument("--color", default="蓝")
    p_sp.add_argument("--icon", default="🐶")
    p_spl = sub.add_parser("split", help="分屏 show/set/clear")
    p_spl.add_argument("action", nargs="?", default="show",
                       choices=["show", "set", "clear"])
    p_spl.add_argument("args", nargs="*")
    args = parser.parse_args(argv)
    cmd = args.cmd or "gui"

    if cmd == "version":
        print(f"小狗浏览器 {__version__}")
        return 0
    if cmd == "resolve":
        print(resolve_input(" ".join(args.text), args.engine))
        return 0
    if cmd == "block-test":
        blocker = AdBlocker()
        store = Store()
        load_shield_settings(store, blocker)
        store.close()
        if args.level:
            blocker.set_level(args.level)
        if args.rules:
            blocker.load_rules_file(args.rules)
        url = strip_tracking_params(args.url)
        print("拦截" if blocker.should_block(url, args.page) else "放行",
              url)
        return 0
    if cmd == "reader":
        result = extract_readable(
            Path(args.file).read_text(encoding="utf-8", errors="ignore"),
            {"theme": args.theme, "font_size": args.font_size,
             "width": args.width,
             "font_family": "serif" if args.serif else "sans"})
        print(result["title"],
              f"（约{result['chars']}字，预计{result['reading_minutes']}分钟，"
              f"主题{result['prefs']['theme']}）")
        print("\n\n".join(result["paragraphs"]))
        return 0
    if cmd == "hide-rule":
        store = Store()
        try:
            if args.action == "list":
                rules = list_custom_rules(store.dir)
                print("\n".join(rules) if rules else "（无自定义规则）")
            elif args.action == "add":
                if len(args.args) < 2:
                    print("用法: hide-rule add <host> <selector>"); return 2
                rule = make_hide_rule(args.args[0], " ".join(args.args[1:]))
                print(("已添加 " if add_custom_rule(store.dir, rule)
                       else "已存在 ") + rule + "（重启或刷新后生效）")
            else:
                rule = " ".join(args.args)
                print("已删除 " + rule if remove_custom_rule(store.dir, rule)
                      else "没找到该规则")
        except ValueError as exc:
            print("错误:", exc); return 1
        finally:
            store.close()
        return 0
    if cmd in ("bookmarks", "history", "downloads"):
        store = Store()
        rows = {"bookmarks": store.list_bookmarks,
                "history": store.list_history,
                "downloads": store.list_downloads}[cmd]()
        for r in rows:
            print(r.get("title") or r.get("filename") or "", r.get("url", ""))
        if not rows:
            print("（空）")
        store.close()
        return 0
    if cmd == "subscriptions":
        if args.action == "list":
            for sub_ in KNOWN_SUBSCRIPTIONS:
                print(sub_["name"], sub_["url"], sub_["desc"])
            return 0
        store = Store()
        interval = store.get_setting("subscription_interval_hours", 24)
        last = store.get_setting("subscription_last_update", 0)
        if args.action == "due":
            due = subscription_update_due(last, interval_hours=interval)
            print("到期，该更新" if due else "未到期",
                  f"（间隔 {interval} 小时，上次 {last or '从未'}）")
            store.close(); return 0
        if args.action == "update" and args.if_due and not \
                subscription_update_due(last, interval_hours=interval):
            print("订阅未到期，跳过更新"); store.close(); return 0
        blocker = AdBlocker()
        if args.action == "import":
            if not args.file:
                print("用法: subscriptions import <文件>")
                return 2
            text = Path(args.file).read_text(encoding="utf-8",
                                             errors="ignore")
            cache_subscription(store.dir, Path(args.file).stem, text)
            print(subscription_stats(blocker, text))
        else:
            _ok = 0
            for sub_ in KNOWN_SUBSCRIPTIONS:
                try:
                    text = fetch_subscription(sub_["url"], require_header=True)
                    cache_subscription(store.dir, sub_["name"], text)
                    st = subscription_stats(blocker, text)
                    _ok += 1
                    print(sub_["name"], "网络", st["network"], "隐藏",
                          st["cosmetic"], "跳过", st["ignored"])
                except Exception as exc:
                    print(sub_["name"], "失败:", exc)
            if _ok:  # 全部失败不记时间，下次仍到期重试
                import time as _time
                store.set_setting("subscription_last_update", _time.time())
        store.close()
        return 0
    if cmd == "permissions":
        store = Store()
        if args.action == "list":
            rows = store.list_permissions(args.host or "")
            for r in rows:
                print(r["host"], r["kind"], r["decision"])
            if not rows:
                print("（无记录，未记录站点默认拒绝）")
        elif args.action == "set":
            if not (args.host and args.kind and args.decision):
                print("用法: permissions set <host> <kind> <allow|deny|ask>")
                return 2
            store.set_permission(args.host, args.kind, args.decision)
            print("已保存")
        else:
            store.clear_permissions(args.host or "")
            print("已清除")
        store.close()
        return 0
    if cmd == "translate-url":
        print(translate_page_url(args.url) or "（本地/内网页面不翻译）")
        return 0
    if cmd == "palette":
        store = Store()
        for r in search_palette(" ".join(args.query), [],
                                store.list_bookmarks(),
                                store.list_history(limit=200)):
            print(r["kind"], r["title"], r["url"] or r["hint"])
        store.close()
        return 0
    if cmd == "shields":
        return _cmd_shields(args)
    if cmd == "spaces":
        return _cmd_spaces(args)
    if cmd == "split":
        return _cmd_split(args)
    # gui / open
    from .gui import run_gui
    urls = []
    private = getattr(args, "private", False)
    if cmd == "open":
        urls = [resolve_input(" ".join(args.text))]
    elif getattr(args, "urls", None):
        urls = [resolve_input(u) for u in args.urls]
    return run_gui(start_urls=urls or None, private=private)


def _cmd_shields(args) -> int:
    store = Store()
    blocker = AdBlocker(use_builtin=False)
    settings = load_shield_settings(store, blocker)
    try:
        if args.action == "show":
            host = args.args[0].lower() if args.args else ""
            print(f"全局等级: {blocker.level}"
                  f"（{SHIELD_LEVEL_LABELS[blocker.level]}）")
            print(f"指纹防护: {'开' if blocker.fingerprint else '关'}")
            print(FINGERPRINT_HONEST_NOTE)
            if host:
                print(f"站点 {host}: 生效等级 "
                      f"{blocker.effective_level(host)}，指纹防护 "
                      f"{'开' if blocker.fingerprint_enabled(host) else '关'}")
            print("站点例外:")
            for h, v in sorted(blocker.site_exceptions.items()):
                print(f"  {h}  {v}（{SHIELD_SITE_LABELS[v]}）")
            if not blocker.site_exceptions:
                print("  （无）")
            print("说明: CLI 改的是持久设置，正在运行的 GUI 不会实时刷新，"
                  "重启或在面板里改才生效。")
        elif args.action == "set-level":
            if not args.args:
                print("用法: shields set-level <off|standard|strict>")
                return 2
            blocker.set_level(args.args[0])
            save_shield_settings(store, blocker)
            print(f"全局等级已设为 {blocker.level}")
        elif args.action == "set-site":
            if len(args.args) < 2:
                print("用法: shields set-site <host> "
                      "<allow|standard|strict|default>")
                return 2
            set_site_exception(blocker, args.args[0], args.args[1])
            save_shield_settings(store, blocker)
            print(f"{args.args[0]} 例外已设为 {args.args[1]}")
        elif args.action == "fingerprint":
            if not args.args or args.args[0] not in ("on", "off"):
                print("用法: shields fingerprint <on|off>")
                return 2
            blocker.fingerprint = args.args[0] == "on"
            save_shield_settings(store, blocker)
            print(f"指纹防护已{'开' if blocker.fingerprint else '关'}"
                  "（范围有限，见 shields show）")
        elif args.action == "site-fingerprint":
            if len(args.args) < 2 or args.args[1] not in (
                    "on", "off", "default"):
                print("用法: shields site-fingerprint <host> "
                      "<on|off|default>")
                return 2
            host = args.args[0].lower()
            if args.args[1] == "default":
                blocker.site_fingerprint.pop(host, None)
            else:
                blocker.site_fingerprint[host] = args.args[1] == "on"
            save_shield_settings(store, blocker)
            print(f"{host} 指纹防护已设为 {args.args[1]}")
        elif args.action == "stats":
            rows = store.list_shield_stats()
            print("累计拦截（GUI 打开面板/关闭时落盘的近似累计，"
                  "面板里是本次会话实时数）:")
            for r in rows:
                print(f"  {r['host']}  {r['total']}")
            if not rows:
                print("  （暂无记录）")
        elif args.action == "clear-stats":
            store.clear_shield_stats()
            print("累计统计已清除")
    except ValueError as exc:
        print(f"错误: {exc}")
        return 2
    finally:
        store.close()
    return 0


def _cmd_spaces(args) -> int:
    store = Store()
    mgr = load_spaces(store)
    try:
        if args.action == "list":
            for s in mgr.list_spaces():
                mark = "*" if s["id"] == mgr.current_id else " "
                print(f"{mark} {s['icon']} {s['name']}（{s['color']}）"
                      f"  {len(s['tabs'])} 个标签  id={s['id']}")
        elif args.action == "create":
            if not args.args:
                print("用法: spaces create <名字> [--color 蓝] [--icon 🐶]")
                return 2
            space = mgr.create(args.args[0], color=args.color,
                               icon=args.icon)
            save_spaces(store, mgr)
            print(f"已建空间 {space['icon']} {space['name']}"
                  f"（{space['color']}）")
        elif args.action == "rename":
            if len(args.args) < 2:
                print("用法: spaces rename <旧名> <新名>")
                return 2
            space = mgr.find_by_name(args.args[0])
            if space is None:
                print(f"空间不存在: {args.args[0]}")
                return 2
            mgr.rename(space["id"], args.args[1])
            save_spaces(store, mgr)
            print(f"已改名为 {args.args[1]}")
        elif args.action == "delete":
            if not args.args:
                print("用法: spaces delete <名字>")
                return 2
            space = mgr.find_by_name(args.args[0])
            if space is None:
                print(f"空间不存在: {args.args[0]}")
                return 2
            removed = mgr.delete(space["id"])
            save_spaces(store, mgr)
            print(f"已删空间 {removed['name']}"
                  f"（含 {len(removed['tabs'])} 个保存的标签）")
        elif args.action == "switch":
            if not args.args:
                print("用法: spaces switch <名字>")
                return 2
            space = mgr.find_by_name(args.args[0])
            if space is None:
                print(f"空间不存在: {args.args[0]}")
                return 2
            mgr.switch(space["id"])
            save_spaces(store, mgr)
            print(f"当前空间已切到 {space['icon']} {space['name']}"
                  "（下次启动 GUI 打开它；运行中的 GUI 请在空间栏切换）")
        elif args.action == "show":
            space = (mgr.find_by_name(args.args[0]) if args.args
                     else mgr.current())
            if space is None:
                print(f"空间不存在: {args.args[0]}")
                return 2
            print(f"{space['icon']} {space['name']}（{space['color']}）"
                  f"  {len(space['tabs'])} 个标签")
            for t in space["tabs"]:
                print(f"  {'📌 ' if t['pinned'] else ''}"
                      f"{t['title'] or t['url']}  {t['url']}")
        elif args.action == "set":
            if len(args.args) < 3 or args.args[1] not in ("color", "icon"):
                print("用法: spaces set <名字> <color|icon> <值>"
                      f"（颜色可选 {'/'.join(SPACE_COLORS)}）")
                return 2
            space = mgr.find_by_name(args.args[0])
            if space is None:
                print(f"空间不存在: {args.args[0]}")
                return 2
            mgr.set_style(space["id"],
                          **{args.args[1]: args.args[2]})
            save_spaces(store, mgr)
            print(f"{space['name']} 的{args.args[1]}已设为 {args.args[2]}")
    except ValueError as exc:
        print(f"错误: {exc}")
        return 2
    finally:
        store.close()
    return 0


def _cmd_split(args) -> int:
    store = Store()
    try:
        layout = normalize_split(store.get_setting("split_layout", None))
        if args.action == "show":
            if layout["open"]:
                print(f"分屏开: {layout['orientation']} 比例 "
                      f"{layout['ratio']:.2f}\n  主: {layout['primary_url']}"
                      f"\n  副: {layout['secondary_url']}")
            else:
                print("分屏关（GUI 里 Ctrl+Shift+D 左右分屏，"
                      "或菜单选上下分屏）")
        elif args.action == "set":
            if len(args.args) < 2 or args.args[0] not in (
                    "right", "bottom", "horizontal", "vertical"):
                print("用法: split set <right|bottom> <副窗格网址> [比例0.2-0.8]")
                return 2
            orient = ("horizontal" if args.args[0] in ("right", "horizontal")
                      else "vertical")
            ratio = float(args.args[2]) if len(args.args) > 2 else 0.5
            layout = make_split(orient, "", resolve_input(args.args[1]),
                                ratio)
            store.set_setting("split_layout", layout)
            print("分屏已保存，下次启动 GUI 恢复"
                  "（运行中的 GUI 请用菜单/Ctrl+Shift+D）")
        elif args.action == "clear":
            result = split_close(layout)
            store.set_setting("split_layout", result["layout"])
            print("分屏已关" + (f"，副窗格 {result['restore_urls']} "
                                 "下次启动不再恢复" if result["restore_urls"]
                                 else ""))
    except ValueError as exc:
        print(f"错误: {exc}")
        return 2
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
