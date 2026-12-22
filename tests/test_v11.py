import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from browsercore.core import (AdBlocker, Store, cache_subscription,
                              effective_permission,
                              format_download_notification, group_tabs,
                              human_size, load_cached_subscriptions,
                              normalize_group, parse_subscription_meta,
                              pick_sleep_candidates, plan_screenshot,
                              screenshot_filename, search_palette,
                              should_sleep, subscription_slug,
                              subscription_stats, tab_display_title,
                              translate_page_url, translate_text_url,
                              fetch_subscription)

EASYLIST_SAMPLE = """! Title: EasyList
! Expires: 4 days
! Homepage: https://easylist.to/
[Adblock Plus 2.0]
||ads.example.com^
||tracker.example.net^$third-party
@@||ads.example.com/allowed
example.com##.promo-banner
a.com,b.com##.shared-ad
##.global-ad
example.com##+js(set-constant, x, true)
example.com#?#.procedural
0.0.0.0 pop.example.org
/banner\\d+\\.js/
"""


class TestSubscription(unittest.TestCase):
    def test_meta_and_stats(self):
        self.assertEqual(parse_subscription_meta(EASYLIST_SAMPLE)["title"],
                         "EasyList")
        b = AdBlocker(use_builtin=False)
        st = subscription_stats(b, EASYLIST_SAMPLE)
        self.assertEqual(st["network"], 4)       # 2域名+hosts+正则
        self.assertEqual(st["exception"], 1)
        self.assertEqual(st["cosmetic"], 4)      # promo+shared x2+global
        self.assertEqual(st["ignored"], 2)       # scriptlet+procedural
        self.assertTrue(b.should_block("https://sub.ads.example.com/x.js"))
        self.assertFalse(b.should_block("https://ads.example.com/allowed.js"))
        self.assertIn(".shared-ad", b.cosmetic_css("https://b.com/"))
        self.assertNotIn(".shared-ad", b.cosmetic_css("https://c.com/"))

    def test_domain_index_many_rules(self):
        b = AdBlocker(use_builtin=False)
        text = "\n".join(f"||ad{i}.example.com^" for i in range(5000))
        subscription_stats(b, text)
        self.assertTrue(b.should_block("https://x.ad4999.example.com/a.js"))
        self.assertFalse(b.should_block("https://example.com/a.js"))
        self.assertFalse(b.should_block("https://notad1.example.com/a.js"))

    def test_fetch_injected_and_guards(self):
        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        text = fetch_subscription(
            "https://easylist.to/easylist/easylist.txt",
            opener=lambda req, timeout: Resp(b"||ads.example.com^"))
        self.assertIn("ads.example.com", text)
        with self.assertRaises(ValueError):
            fetch_subscription("file:///etc/passwd")
        with self.assertRaises(ValueError):
            fetch_subscription("https://x.com/big.txt", max_bytes=4,
                               opener=lambda req, timeout: Resp(b"123456"))

    def test_cache_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            cache_subscription(d, "EasyList", EASYLIST_SAMPLE)
            self.assertEqual(subscription_slug("Easy List!"), "easy-list")
            b = AdBlocker(use_builtin=False)
            out = load_cached_subscriptions(b, d)
            self.assertIn("easylist.txt", out)
            self.assertTrue(b.should_block("https://ads.example.com/x"))


class TestPalette(unittest.TestCase):
    def setUp(self):
        self.tabs = [{"title": "GitHub 仓库", "url": "https://github.com",
                      "group": "工作"},
                     {"title": "哔哩哔哩", "url": "https://bilibili.com"}]
        self.bms = [{"title": "GitHub 文档", "url": "https://docs.github.com"}]
        self.hist = [{"title": "GitHub", "url": "https://github.com"}]

    def test_search_rank_and_dedupe(self):
        r = search_palette("github", self.tabs, self.bms, self.hist)
        kinds = [x["kind"] for x in r]
        self.assertIn("tab", kinds)
        self.assertIn("bookmark", kinds)
        # history 与 tab 同 URL 不去重（不同类），bookmark/history 同 URL 去重
        r2 = search_palette("docs", [], self.bms,
                            [{"title": "d", "url": "https://docs.github.com"}])
        self.assertEqual(len([x for x in r2 if x["url"]]), 1)

    def test_prefix_and_empty(self):
        r = search_palette("command:截图", self.tabs, self.bms, self.hist)
        self.assertEqual(r[0]["id"], "screenshot")
        r = search_palette("标签:哔哩", self.tabs, self.bms, self.hist)
        self.assertEqual(r[0]["kind"], "tab")
        r = search_palette("", self.tabs, self.bms, self.hist)
        self.assertTrue(any(x["id"] == "new_tab" for x in r))
        self.assertEqual(search_palette("不存在的东西xyz", self.tabs), [])


class TestGroupsSleep(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(normalize_group("  工作  组 "), "工作 组")
        g = group_tabs([{"url": "a", "group": "工作"},
                        {"url": "b"}, {"url": "c", "group": "工作"}])
        self.assertEqual(len(g["工作"]), 2)
        self.assertEqual(len(g[""]), 1)
        self.assertEqual(tab_display_title("标题", True, "工作", True),
                         "💤 📌 [工作] 标题")

    def test_sleep_rules(self):
        now = 100000.0
        old = {"last_active": now - 3600}
        self.assertTrue(should_sleep(old, now, 30))
        self.assertFalse(should_sleep({**old, "pinned": True}, now, 30))
        self.assertFalse(should_sleep({**old, "current": True}, now, 30))
        self.assertFalse(should_sleep({**old, "audible": True}, now, 30))
        self.assertFalse(should_sleep(old, now, 0))          # 关闭自动休眠
        self.assertFalse(should_sleep({"last_active": now}, now, 30))
        self.assertEqual(
            pick_sleep_candidates([old, {"last_active": now}], now, 30), [0])


class TestPermissions(unittest.TestCase):
    def test_store_roundtrip_and_default_deny(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(d)
            self.assertIsNone(s.get_permission("example.com", "camera"))
            self.assertEqual(effective_permission(None), "deny")
            self.assertEqual(effective_permission("ask"), "deny")
            s.set_permission("Example.COM", "camera", "allow")
            self.assertEqual(s.get_permission("example.com", "camera"),
                             "allow")
            self.assertEqual(len(s.list_permissions("example.com")), 1)
            s.set_permission("example.com", "camera", "ask")  # 回到默认
            self.assertIsNone(s.get_permission("example.com", "camera"))
            with self.assertRaises(ValueError):
                s.set_permission("example.com", "camera", "maybe")
            with self.assertRaises(ValueError):
                s.set_permission("example.com", "gps", "allow")
            s.close()


class TestTranslateScreenshotNotify(unittest.TestCase):
    def test_translate(self):
        u = translate_page_url("https://example.com/a?x=1")
        self.assertIn("translate.google.com", u)
        self.assertIn("tl=zh-CN", u)
        self.assertEqual(translate_page_url("http://127.0.0.1:8765/"), "")
        self.assertEqual(translate_page_url("about:puppy-home"), "")
        self.assertIn("text=hello", translate_text_url("hello"))
        self.assertEqual(translate_text_url("  "), "")

    def test_screenshot(self):
        name = screenshot_filename("我的 页面/标题", when=0)
        self.assertTrue(name.startswith("小狗截图-"))
        self.assertTrue(name.endswith(".png"))
        self.assertNotIn("/", name)
        self.assertEqual(plan_screenshot(1000, 800, 3000),
                         {"width": 1000, "height": 3000,
                          "full_page": True, "truncated": False})
        p = plan_screenshot(1000, 800, 99999)
        self.assertTrue(p["truncated"])
        self.assertEqual(p["height"], 12000)

    def test_notify(self):
        self.assertEqual(human_size(1536), "1.5 KB")
        self.assertIn("已完成", format_download_notification(
            "a.zip", "已完成", 2048))


if __name__ == "__main__":
    unittest.main()
