import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from browsercore.cli import main as cli_main
from browsercore.core import (AdBlocker, SpaceManager, Store,
                              fingerprint_script, is_third_party,
                              load_shield_settings, load_spaces, make_split,
                              normalize_split, save_shield_settings,
                              save_spaces, set_site_exception,
                              shield_request_headers, split_close,
                              split_set_ratio, split_sizes, split_swap,
                              strip_tracking_params)


class TestShields(unittest.TestCase):
    def test_levels_and_site_exceptions(self):
        b = AdBlocker()
        page = "https://news.example.com/"
        ad = "https://doubleclick.net/ad.js"
        self.assertTrue(b.should_block(ad, page))          # 标准默认拦
        set_site_exception(b, "example.com", "allow")      # 本站放行
        self.assertEqual(b.effective_level("news.example.com"), "off")
        self.assertFalse(b.should_block(ad, page))
        self.assertTrue(b.should_block(ad, "https://other.com/"))
        set_site_exception(b, "example.com", "default")    # 清除例外
        self.assertEqual(b.effective_level("news.example.com"), "standard")
        b.set_level("off")
        self.assertFalse(b.should_block(ad, "https://other.com/"))
        set_site_exception(b, "other.com", "strict")       # 例外压过全局关
        self.assertTrue(b.should_block(ad, "https://other.com/"))
        with self.assertRaises(ValueError):
            b.set_level("aggressive-ish")
        with self.assertRaises(ValueError):
            set_site_exception(b, "x.com", "maybe")

    def test_most_specific_exception_wins(self):
        b = AdBlocker()
        set_site_exception(b, "example.com", "allow")
        set_site_exception(b, "pay.example.com", "strict")
        self.assertEqual(b.effective_level("pay.example.com"), "strict")
        self.assertEqual(b.effective_level("www.example.com"), "off")

    def test_strict_extra_domains_only_in_strict(self):
        b = AdBlocker()
        fp = "https://fingerprintjs.com/agent.js"
        self.assertFalse(b.should_block(fp, "https://example.com/"))
        b.set_level("strict")
        self.assertTrue(b.should_block(fp, "https://example.com/"))
        # 主框架永不拦，严格也一样
        self.assertFalse(b.should_block(
            "https://fingerprintjs.com/", "", is_main_frame=True))

    def test_site_stats(self):
        b = AdBlocker()
        b.should_block("https://doubleclick.net/a.js",
                       "https://news.example.com/")
        b.should_block("https://doubleclick.net/b.js",
                       "https://news.example.com/")
        b.should_block("https://hm.baidu.com/h.js",
                       "https://news.example.com/")
        b.should_block("https://doubleclick.net/c.js",
                       "https://blog.example.org/")
        stats = b.site_stats("news.example.com")
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["hosts"][0], ("doubleclick.net", 2))
        self.assertEqual(b.site_stats("blog.example.org")["total"], 1)
        self.assertEqual(b.blocked_count, 4)

    def test_headers(self):
        self.assertEqual(shield_request_headers("off", True, True), {})
        h = shield_request_headers("standard", True, True,
                                   "https://example.com/page")
        self.assertEqual(h, {"DNT": "1", "Sec-GPC": "1"})
        h = shield_request_headers("strict", True, True,
                                   "https://example.com/page?x=1")
        self.assertEqual(h["Cookie"], "")
        self.assertEqual(h["Referer"], "https://example.com/")
        h = shield_request_headers("strict", False, False,
                                   "https://example.com/")
        self.assertEqual(h, {})   # 第一方不剥、指纹关不发信号
        self.assertTrue(is_third_party("https://cdn.other.com/a.js",
                                       "https://example.com/"))
        self.assertFalse(is_third_party("https://static.example.com/a.js",
                                        "https://www.example.com/"))

    def test_fingerprint_script_and_toggle(self):
        script = fingerprint_script()
        for token in ("hardwareConcurrency", "deviceMemory",
                      "toDataURL", "37446"):
            self.assertIn(token, script)
        b = AdBlocker()
        self.assertTrue(b.fingerprint_enabled("example.com"))
        b.site_fingerprint["example.com"] = False
        self.assertFalse(b.fingerprint_enabled("www.example.com"))
        self.assertTrue(b.fingerprint_enabled("other.com"))

    def test_settings_roundtrip_and_legacy_migration(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(d)
            # v1.1 旧设置：adblock 关 + whitelist -> level off + allow 例外
            s.set_setting("adblock", False)
            s.set_setting("whitelist", ["old.example.com"])
            b = AdBlocker(use_builtin=False)
            load_shield_settings(s, b)
            self.assertEqual(b.level, "off")
            self.assertEqual(b.site_exceptions,
                             {"old.example.com": "allow"})
            b.set_level("strict")
            set_site_exception(b, "bank.example.com", "allow")
            b.fingerprint = False
            save_shield_settings(s, b)
            b2 = AdBlocker(use_builtin=False)
            load_shield_settings(s, b2)
            self.assertEqual(b2.level, "strict")
            self.assertEqual(b2.effective_level("bank.example.com"), "off")
            self.assertFalse(b2.fingerprint)
            # 旧键同步
            self.assertTrue(s.get_setting("adblock"))
            self.assertIn("bank.example.com", s.get_setting("whitelist"))
            s.close()

    def test_shield_stats_store(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(d)
            s.add_shield_stats("example.com", 5)
            s.add_shield_stats("example.com", 3)
            s.add_shield_stats("other.com", 1)
            s.add_shield_stats("", 10)      # 空 host 忽略
            rows = s.list_shield_stats()
            self.assertEqual(rows[0]["host"], "example.com")
            self.assertEqual(rows[0]["total"], 8)
            s.clear_shield_stats()
            self.assertEqual(s.list_shield_stats(), [])
            s.close()

    def test_strict_tracking_params(self):
        url = "https://example.com/a?utm_source=x&ref=home&id=3"
        self.assertIn("ref=home", strip_tracking_params(url))
        strict = strip_tracking_params(url, strict=True)
        self.assertNotIn("ref=", strict)
        self.assertIn("id=3", strict)


class TestSpaces(unittest.TestCase):
    def test_crud_switch(self):
        mgr = SpaceManager()
        self.assertEqual(mgr.current()["name"], "默认")
        work = mgr.create("工作", color="绿", icon="💼")
        self.assertEqual(work["color"], "绿")
        with self.assertRaises(ValueError):
            mgr.create("工作")                # 重名
        with self.assertRaises(ValueError):
            mgr.create("   ")                 # 空名
        mgr.switch(work["id"])
        self.assertEqual(mgr.current()["name"], "工作")
        mgr.rename(work["id"], "上班")
        self.assertEqual(mgr.find_by_name("上班")["id"], work["id"])
        mgr.set_style(work["id"], color="紫", icon="💻")
        self.assertEqual(mgr.get(work["id"])["color"], "紫")
        with self.assertRaises(ValueError):
            mgr.set_style(work["id"], color="彩虹")
        removed = mgr.delete(work["id"])      # 删当前 -> 回到第一个
        self.assertEqual(removed["name"], "上班")
        self.assertEqual(mgr.current()["name"], "默认")
        with self.assertRaises(ValueError):
            mgr.delete(mgr.current_id)        # 不能删最后一个

    def test_tabs_isolation_and_move(self):
        mgr = SpaceManager()
        work = mgr.create("工作")
        mgr.set_tabs(mgr.current_id,
                     [{"url": "https://a.com", "title": "A"}])
        mgr.set_tabs(work["id"], [{"url": "https://b.com", "title": "B",
                                   "pinned": True, "group": "项目"}])
        self.assertEqual(len(mgr.current()["tabs"]), 1)
        mgr.switch(work["id"])
        self.assertEqual(mgr.current()["tabs"][0]["url"], "https://b.com")
        moved = mgr.move_tab(work["id"], "default", 0)
        self.assertEqual(moved["url"], "https://b.com")
        self.assertEqual(len(mgr.get("default")["tabs"]), 2)
        with self.assertRaises(ValueError):
            mgr.move_tab(work["id"], "default", 9)

    def test_persistence_and_session_migration(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(d)
            s.save_session([{"url": "https://old.com", "title": "旧",
                             "pinned": True}])
            mgr = load_spaces(s)              # 旧会话 -> 默认空间
            self.assertEqual(mgr.current()["tabs"][0]["url"],
                             "https://old.com")
            work = mgr.create("学习", color="橙", icon="📚")
            mgr.set_tabs(work["id"], [{"url": "https://learn.com"}])
            mgr.switch(work["id"])
            save_spaces(s, mgr)
            mgr2 = load_spaces(s)
            self.assertEqual(mgr2.current()["name"], "学习")
            self.assertEqual(mgr2.current()["color"], "橙")
            self.assertEqual(len(mgr2.list_spaces()), 2)
            s.close()


class TestSplit(unittest.TestCase):
    def test_make_clamp_swap_close(self):
        layout = make_split("horizontal", "https://a.com",
                            "https://b.com", ratio=0.95)
        self.assertEqual(layout["ratio"], 0.8)       # 比例钳制
        layout = split_set_ratio(layout, 0.1)
        self.assertEqual(layout["ratio"], 0.2)
        swapped = split_swap(layout)
        self.assertEqual(swapped["primary_url"], "https://b.com")
        self.assertEqual(swapped["secondary_url"], "https://a.com")
        self.assertAlmostEqual(swapped["ratio"], 0.8)
        result = split_close(swapped)
        self.assertFalse(result["layout"]["open"])
        self.assertEqual(result["restore_urls"], ["https://a.com"])
        with self.assertRaises(ValueError):
            make_split("diagonal")

    def test_sizes_and_normalize(self):
        self.assertEqual(split_sizes(1000, 0.5), (500, 500))
        first, second = split_sizes(1000, 0.8)
        self.assertEqual((first, second), (800, 200))
        first, second = split_sizes(300, 0.8)
        self.assertGreaterEqual(second, 120)
        self.assertEqual(split_sizes(100, 0.5), (50, 50))
        self.assertFalse(normalize_split(None)["open"])
        self.assertFalse(normalize_split({"open": False})["open"])
        layout = normalize_split({"open": True, "orientation": "vertical",
                                  "secondary_url": "https://b.com",
                                  "ratio": 9})
        self.assertTrue(layout["open"])
        self.assertEqual(layout["ratio"], 0.8)


class TestCliV12(unittest.TestCase):
    def test_cli_shields_spaces_split(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ, {"PUPPY_BROWSER_HOME": d}):
                self.assertEqual(cli_main(["version"]), 0)
                self.assertEqual(cli_main(["shields", "show"]), 0)
                self.assertEqual(cli_main(
                    ["shields", "set-level", "strict"]), 0)
                self.assertEqual(cli_main(
                    ["shields", "set-site", "example.com", "allow"]), 0)
                self.assertEqual(cli_main(
                    ["shields", "fingerprint", "off"]), 0)
                self.assertEqual(cli_main(["shields", "stats"]), 0)
                self.assertEqual(cli_main(
                    ["spaces", "create", "工作", "--color", "绿",
                     "--icon", "💼"]), 0)
                self.assertEqual(cli_main(["spaces", "list"]), 0)
                self.assertEqual(cli_main(
                    ["spaces", "switch", "工作"]), 0)
                self.assertEqual(cli_main(
                    ["spaces", "rename", "工作", "上班"]), 0)
                self.assertEqual(cli_main(
                    ["spaces", "set", "上班", "color", "紫"]), 0)
                self.assertEqual(cli_main(["spaces", "show", "上班"]), 0)
                self.assertEqual(cli_main(
                    ["split", "set", "right", "example.com", "0.6"]), 0)
                self.assertEqual(cli_main(["split", "show"]), 0)
                self.assertEqual(cli_main(["split", "clear"]), 0)
                self.assertEqual(cli_main(
                    ["spaces", "delete", "上班"]), 0)
                # 错误路径返回 2 不抛异常
                self.assertEqual(cli_main(
                    ["spaces", "switch", "不存在"]), 2)
                self.assertEqual(cli_main(
                    ["shields", "set-site", "x.com", "maybe"]), 2)
                # block-test 带等级：严格拦指纹域名，标准放行
                self.assertEqual(cli_main(
                    ["block-test", "https://fingerprintjs.com/a.js",
                     "--page", "https://news.example.org/",
                     "--level", "strict"]), 0)


if __name__ == "__main__":
    unittest.main()
