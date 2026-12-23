import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from browsercore.core import (AdBlocker, __version__, add_custom_rule,
    build_selector, extract_readable, list_custom_rules, make_hide_rule,
    normalize_reader_prefs, parse_expires_hours, remove_custom_rule,
    subscription_stats, subscription_update_due, validate_selector)

class V13(unittest.TestCase):
    def test_version(self): self.assertEqual(__version__, "1.3.0")
    def test_cosmetic_exception(self):
        b = AdBlocker(use_builtin=False)
        b.load_rules_text("##.ad\nexample.com#@#.ad\nexample.com##.pop")
        self.assertEqual(b.cosmetic_css("https://example.com/"),
                         ".pop{display:none !important}")
        self.assertIn(".ad", b.cosmetic_css("https://other.com/"))
        # 例外写在规则前也生效
        b2 = AdBlocker(use_builtin=False)
        b2.load_rules_text("example.com#@#.ad\n##.ad")
        self.assertEqual(b2.cosmetic_css("https://example.com/"), "")
        st = subscription_stats(AdBlocker(use_builtin=False),
                                "example.com#@#.ad\n##.x\n##+js(noeval)")
        self.assertEqual((st["exception"], st["cosmetic"], st["ignored"]), (1, 1, 1))
    def test_selector_build_validate(self):
        self.assertEqual(build_selector("DIV", "", ["ad", "banner"]), "div.ad.banner")
        self.assertEqual(build_selector("", "my:id"), "#my\\:id")
        self.assertEqual(make_hide_rule("Example.COM", ".ad"), "example.com##.ad")
        self.assertEqual(make_hide_rule("", ".ad"), "##.ad")
        for bad in (".a{display:block}", ".a;evil", "", "x" * 301):
            with self.assertRaises(ValueError): validate_selector(bad)
        with self.assertRaises(ValueError): make_hide_rule("bad host", ".ad")
    def test_custom_rules_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertTrue(add_custom_rule(td, "example.com##.ad"))
            self.assertFalse(add_custom_rule(td, "example.com##.ad"))  # 去重
            self.assertEqual(list_custom_rules(td), ["example.com##.ad"])
            b = AdBlocker(use_builtin=False)
            b.load_rules_file(os.path.join(td, "custom-rules.txt"))
            self.assertIn(".ad", b.cosmetic_css("https://example.com/"))
            self.assertTrue(remove_custom_rule(td, "example.com##.ad"))
            self.assertEqual(list_custom_rules(td), [])
            with self.assertRaises(ValueError): add_custom_rule(td, "##+js(noeval)")
    def test_reader_prefs(self):
        p = normalize_reader_prefs({"theme": "sepia", "font_size": 99,
                                    "line_height": 9, "width": 10,
                                    "font_family": "serif"})
        self.assertEqual(p, {"theme": "sepia", "font_size": 28,
                             "line_height": 2.2, "width": 560,
                             "font_family": "serif"})
        self.assertEqual(normalize_reader_prefs({"theme": "x"})["theme"], "light")
        html = ("<html><head><title>题</title></head><body><h2>第一章</h2>"
                "<p>" + "正文内容。" * 120 + "</p></body></html>")
        r = extract_readable(html, {"theme": "dark"})
        self.assertIn("#1a1a1a", r["html"]); self.assertEqual(r["outline"], [(2, "第一章")])
        self.assertGreaterEqual(r["reading_minutes"], 2)
        r2 = extract_readable(html)  # 旧调用兼容
        self.assertIn("#ffffff", r2["html"])
    def test_subscription_due(self):
        self.assertEqual(parse_expires_hours("! Expires: 4 days (x)"), 96)
        self.assertEqual(parse_expires_hours("! Expires: 12 hours"), 12)
        self.assertEqual(parse_expires_hours("no header"), 24)
        self.assertTrue(subscription_update_due(0))
        self.assertFalse(subscription_update_due(1000, now=1000 + 3600))
        self.assertTrue(subscription_update_due(1000, now=1000 + 25 * 3600))
        self.assertFalse(subscription_update_due(0, interval_hours=0))  # 关闭
if __name__ == "__main__": unittest.main()
