"""小狗浏览器 CLI：gui / open / resolve / bookmarks / history / downloads /
block-test / reader / version。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import (KNOWN_SUBSCRIPTIONS, SEARCH_ENGINES, AdBlocker, Store,
                   __version__, cache_subscription, extract_readable,
                   fetch_subscription, resolve_input, search_palette,
                   strip_tracking_params, subscription_stats,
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
    p_read = sub.add_parser("reader", help="阅读模式提取本地 HTML")
    p_read.add_argument("file")
    sub.add_parser("version", help="版本")
    p_sub = sub.add_parser("subscriptions", help="规则订阅 list/update/import")
    p_sub.add_argument("action", choices=["list", "update", "import"])
    p_sub.add_argument("file", nargs="?")
    p_perm = sub.add_parser("permissions", help="站点权限 list/set/clear")
    p_perm.add_argument("action", choices=["list", "set", "clear"])
    p_perm.add_argument("host", nargs="?")
    p_perm.add_argument("kind", nargs="?")
    p_perm.add_argument("decision", nargs="?")
    p_tr = sub.add_parser("translate-url", help="整页翻译链接预览")
    p_tr.add_argument("url")
    p_pal = sub.add_parser("palette", help="命令面板搜索预览")
    p_pal.add_argument("query", nargs="*")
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
        if args.rules:
            blocker.load_rules_file(args.rules)
        url = strip_tracking_params(args.url)
        print("拦截" if blocker.should_block(url, args.page) else "放行",
              url)
        return 0
    if cmd == "reader":
        result = extract_readable(
            Path(args.file).read_text(encoding="utf-8", errors="ignore"))
        print(result["title"])
        print("\n\n".join(result["paragraphs"]))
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
            for sub_ in KNOWN_SUBSCRIPTIONS:
                try:
                    text = fetch_subscription(sub_["url"], require_header=True)
                    cache_subscription(store.dir, sub_["name"], text)
                    st = subscription_stats(blocker, text)
                    print(sub_["name"], "网络", st["network"], "隐藏",
                          st["cosmetic"], "跳过", st["ignored"])
                except Exception as exc:
                    print(sub_["name"], "失败:", exc)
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
    # gui / open
    from .gui import run_gui
    urls = []
    private = getattr(args, "private", False)
    if cmd == "open":
        urls = [resolve_input(" ".join(args.text))]
    elif getattr(args, "urls", None):
        urls = [resolve_input(u) for u in args.urls]
    return run_gui(start_urls=urls or None, private=private)


if __name__ == "__main__":
    sys.exit(main())
