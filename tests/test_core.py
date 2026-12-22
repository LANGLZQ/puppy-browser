import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from browsercore.core import (AdBlocker, Store, extract_readable,
                              has_password_field, resolve_input,
                              strip_tracking_params, unique_download_path)


class TestResolve(unittest.TestCase):
    def test_domain(self):
        self.assertEqual(resolve_input("github.com"), "https://github.com")
        self.assertEqual(resolve_input("www.bilibili.com/video"),
                         "https://www.bilibili.com/video")

    def test_local_and_ip(self):
        self.assertEqual(resolve_input("localhost:8765"),
                         "http://localhost:8765")
        self.assertEqual(resolve_input("127.0.0.1:8080/a"),
                         "http://127.0.0.1:8080/a")

    def test_search_default_puppy(self):
        url = resolve_input("小狗 浏览器")
        self.assertTrue(url.startswith("http://127.0.0.1:8765/?q="))
        self.assertIn("%E5%B0%8F", url)

    def test_search_engine_choice(self):
        self.assertIn("bing.com", resolve_input("hello world", "bing"))
        self.assertIn("baidu.com", resolve_input("你好 世界", "baidu"))

    def test_scheme_and_home(self):
        self.assertEqual(resolve_input("https://example.com/x"),
                         "https://example.com/x")
        self.assertEqual(resolve_input(""), "about:puppy-home")
        self.assertEqual(resolve_input("about:blank"), "about:puppy-home")


class TestTracking(unittest.TestCase):
    def test_strip(self):
        url = "https://example.com/a?utm_source=x&id=3&fbclid=abc"
        self.assertEqual(strip_tracking_params(url),
                         "https://example.com/a?id=3")

    def test_keep_clean(self):
        url = "https://example.com/a?id=3"
        self.assertEqual(strip_tracking_params(url), url)


class TestAdBlocker(unittest.TestCase):
    def test_builtin_domain(self):
        b = AdBlocker()
        self.assertTrue(b.should_block(
            "https://www.googletagmanager.com/gtm.js",
            "https://example.com/"))
        self.assertTrue(b.should_block(
            "https://hm.baidu.com/hm.js", "https://example.com/"))
        self.assertFalse(b.should_block(
            "https://example.com/app.js", "https://example.com/"))

    def test_main_frame_never_blocked(self):
        b = AdBlocker()
        self.assertFalse(b.should_block(
            "https://doubleclick.net/", "", is_main_frame=True))

    def test_whitelist(self):
        b = AdBlocker()
        b.set_whitelist(["example.com"])
        self.assertFalse(b.should_block(
            "https://doubleclick.net/ad.js", "https://www.example.com/"))

    def test_custom_rules(self):
        b = AdBlocker(use_builtin=False)
        b.load_rules_text("""
        ! comment
        ||ads.example.com^
        ||tracker.example.net/pixel
        @@||ads.example.com/allowed
        0.0.0.0 pop.example.org
        /banner\\d+\\.js/
        example.com##.promo
        ##.global-ad
        """)
        self.assertTrue(b.should_block("https://ads.example.com/x.js"))
        self.assertTrue(b.should_block("https://sub.ads.example.com/x.js"))
        self.assertFalse(b.should_block(
            "https://ads.example.com/allowed.js"))
        self.assertTrue(b.should_block(
            "https://tracker.example.net/pixel.gif"))
        self.assertFalse(b.should_block(
            "https://tracker.example.net/other.gif"))
        self.assertTrue(b.should_block("https://pop.example.org/a"))
        self.assertTrue(b.should_block("https://cdn.example.com/banner3.js"))
        css = b.cosmetic_css("https://example.com/page")
        self.assertIn(".promo", css)
        self.assertIn(".global-ad", css)
        self.assertNotIn(".promo",
                         b.cosmetic_css("https://other.com/page"))

    def test_disabled_and_localhost(self):
        b = AdBlocker()
        b.enabled = False
        self.assertFalse(b.should_block("https://doubleclick.net/a.js"))
        b.enabled = True
        self.assertFalse(b.should_block("http://127.0.0.1:8765/api"))


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_bookmarks_history_downloads(self):
        s = self.store
        s.add_bookmark("https://github.com", "GitHub")
        self.assertTrue(s.is_bookmarked("https://github.com"))
        s.add_history("https://github.com", "GitHub")
        s.add_history("https://github.com", "GitHub")
        hist = s.list_history()
        self.assertEqual(hist[0]["visits"], 2)
        dl = s.add_download("https://x.com/a.zip", "a.zip", "/tmp/a.zip")
        s.update_download(dl, state="已完成", received=10, total=10)
        self.assertEqual(s.list_downloads()[0]["state"], "已完成")
        s.remove_bookmark("https://github.com")
        self.assertFalse(s.is_bookmarked("https://github.com"))

    def test_suggestions_and_session(self):
        s = self.store
        s.add_bookmark("https://docs.python.org", "Python 文档")
        s.add_history("https://python.org", "Python")
        urls = [x["url"] for x in s.suggestions("python")]
        self.assertEqual(urls[0], "https://docs.python.org")
        s.save_session([{"url": "https://a.com", "title": "A",
                         "pinned": True}])
        self.assertTrue(s.load_session()[0]["pinned"])

    def test_settings_and_bookmark_io(self):
        s = self.store
        s.set_setting("engine", "bing")
        self.assertEqual(s.get_setting("engine"), "bing")
        s.add_bookmark("https://example.com", "示例")
        html = s.export_bookmarks_html()
        s2 = Store(Path(self.tmp.name) / "two")
        self.assertEqual(s2.import_bookmarks_html(html), 1)
        self.assertTrue(s2.is_bookmarked("https://example.com"))
        s2.close()


class TestReader(unittest.TestCase):
    def test_extract(self):
        html = """<html><head><title>测试文章</title></head><body>
        <nav><p>导航导航导航导航导航导航导航导航</p></nav>
        <article><h1>标题一</h1>
        <p>这是一段足够长的正文内容，用来验证阅读模式提取是否正常工作。</p>
        <script>var x=1;</script>
        <p>第二段正文同样足够长，继续验证段落不会被脚本和导航污染。</p>
        </article><footer><p>页脚页脚页脚页脚页脚页脚页脚页脚</p></footer>
        </body></html>"""
        r = extract_readable(html)
        self.assertEqual(r["title"], "测试文章")
        self.assertTrue(any("正文内容" in p for p in r["paragraphs"]))
        self.assertFalse(any("导航导航" in p for p in r["paragraphs"]))
        self.assertFalse(any("页脚页脚" in p for p in r["paragraphs"]))
        self.assertIn("<h1>测试文章</h1>", r["html"])

    def test_password_field(self):
        self.assertTrue(has_password_field(
            '<input type="password" name="pw">'))
        self.assertFalse(has_password_field('<input type="text">'))

    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.zip").write_bytes(b"x")
            self.assertEqual(unique_download_path(d, "a.zip").name,
                             "a (1).zip")
            self.assertEqual(unique_download_path(d, "b.zip").name, "b.zip")


if __name__ == "__main__":
    unittest.main()
