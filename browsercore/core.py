"""小狗浏览器核心逻辑（纯标准库，不依赖 Qt，可单测）。

包括：地址栏解析/搜索引擎、广告与跟踪拦截规则引擎（ABP 子集）、
书签/历史/下载/设置/会话的 SQLite 存储、阅读模式正文提取、
跟踪参数清理、密码字段检测（只提醒，永不保存明文密码）。
"""
from __future__ import annotations

import html as html_mod
import json
import os
import re
import sqlite3
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse, urlunparse

__version__ = "1.1.0"

# ---------------------------------------------------------------- 搜索引擎
# 默认小狗搜索（用户自己的 puppy-search 本地服务，默认 127.0.0.1:8765）。
SEARCH_ENGINES = {
    "puppy": {"name": "小狗搜索（本地）", "url": "http://127.0.0.1:8765/?q={q}"},
    "bing": {"name": "Bing", "url": "https://www.bing.com/search?q={q}"},
    "baidu": {"name": "百度", "url": "https://www.baidu.com/s?wd={q}"},
    "duckduckgo": {"name": "DuckDuckGo", "url": "https://duckduckgo.com/?q={q}"},
    "google": {"name": "Google", "url": "https://www.google.com/search?q={q}"},
}
DEFAULT_ENGINE = "puppy"
HOME_URL = "about:puppy-home"

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(:\d+)?([/?#].*)?$")
_IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}(:\d+)?([/?#].*)?$")
_LOCAL_RE = re.compile(r"^(localhost|\[::1\])(:\d+)?([/?#].*)?$", re.I)


def resolve_input(text: str, engine: str = DEFAULT_ENGINE) -> str:
    """地址栏输入 -> 最终 URL。像网址就直达，否则走搜索引擎。"""
    text = (text or "").strip()
    if not text:
        return HOME_URL
    if text in (HOME_URL, "about:blank", "about:home"):
        return HOME_URL
    low = text.lower()
    if low.startswith(("http://", "https://", "file://", "ftp://")):
        return text
    if " " not in text:
        if _LOCAL_RE.match(text) or _IP_RE.match(text):
            return "http://" + text
        if _DOMAIN_RE.match(text):
            return "https://" + text
        # 本地文件路径
        p = Path(os.path.expanduser(text))
        if p.exists():
            return p.resolve().as_uri()
    tpl = SEARCH_ENGINES.get(engine, SEARCH_ENGINES[DEFAULT_ENGINE])["url"]
    return tpl.format(q=quote_plus(text))


# ---------------------------------------------------------------- 跟踪参数
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utm_id", "fbclid", "gclid", "dclid", "gclsrc", "msclkid", "mc_cid",
    "mc_eid", "_ga", "_gl", "igshid", "spm", "scm", "from_source",
    "share_source", "share_medium", "share_plat", "share_session_id",
    "share_tag", "share_from", "vd_source", "buvid", "is_story_h5",
    "mid", "plat_id", "share_id", "timestamp", "unique_k", "up_id",
    "yclid", "twclid", "ttclid", "rb_clickid", "s_cid", "vero_id",
}


def strip_tracking_params(url: str) -> str:
    """去掉常见跟踪参数（学 Brave/Shroudbyte），其余参数原样保留。"""
    try:
        parts = urlparse(url)
    except ValueError:
        return url
    if not parts.query:
        return url
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in TRACKING_PARAMS]
    if len(kept) == len(parse_qsl(parts.query, keep_blank_values=True)):
        return url
    return urlunparse(parts._replace(query=urlencode(kept)))


# ---------------------------------------------------------------- 拦截规则
# 内置清单：常见广告/跟踪域名（学 Brave 默认开、uBlock 清单思路）。
# 这是精选子集，不是完整 EasyList；用户可加自定义规则或导入清单文件。
BUILTIN_BLOCK_DOMAINS = [
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "google-analytics.com", "googletagmanager.com", "googletagservices.com",
    "adservice.google.com", "pagead2.googlesyndication.com",
    "connect.facebook.net", "graph.facebook.com", "pixel.facebook.com",
    "analytics.twitter.com", "static.ads-twitter.com", "ads.linkedin.com",
    "snap.licdn.com", "bat.bing.com", "clarity.ms", "hotjar.com",
    "static.hotjar.com", "fullstory.com", "mixpanel.com", "api.mixpanel.com",
    "segment.io", "api.segment.io", "amplitude.com", "api.amplitude.com",
    "scorecardresearch.com", "quantserve.com", "quantcount.com",
    "chartbeat.com", "parsely.com", "outbrain.com", "taboola.com",
    "criteo.com", "criteo.net", "amazon-adsystem.com", "adsystem.amazon.com",
    "moatads.com", "adsrvr.org", "adnxs.com", "rubiconproject.com",
    "pubmatic.com", "openx.net", "casalemedia.com", "indexww.com",
    "smartadserver.com", "yieldmo.com", "33across.com", "sharethrough.com",
    "teads.tv", "spotxchange.com", "springserve.com", "innovid.com",
    "serving-sys.com", "flashtalking.com", "sizmek.com", "mediamath.com",
    "turn.com", "demdex.net", "everesttech.net", "bluekai.com",
    "krxd.net", "exelator.com", "agkn.com", "rlcdn.com", "casalemedia.com",
    "mathtag.com", "bidswitch.net", "contextweb.com", "lijit.com",
    "sovrn.com", "media.net", "propellerads.com", "popads.net",
    "popcash.net", "adcash.com", "exoclick.com", "juicyads.com",
    "trafficjunky.net", "hilltopads.net", "clickadu.com", "adsterra.com",
    "monetag.com", "onclickads.net", "galaksion.com", "pushwhy.com",
    "hm.baidu.com", "pos.baidu.com", "cpro.baidu.com", "eclick.baidu.com",
    "dup.baidustatic.com", "als.baidu.com", "tanx.com", "alimama.com",
    "mmstat.com", "gdt.qq.com", "pgdt.gtimg.cn", "v.qq.com/ping",
    "beacon.qq.com", "stat.toutiao.com", "log.snssdk.com",
    "mcs.zijieapi.com", "mon.zijieapi.com", "sentry.io",
    "browser.sentry-cdn.com", "bugsnag.com", "newrelic.com",
    "nr-data.net", "datadoghq.com", "loggly.com", "mouseflow.com",
    "luckyorange.com", "inspectlet.com", "crazyegg.com", "yandex.ru/metrika",
    "mc.yandex.ru", "top.mail.ru", "counter.yadro.ru",
]
# 内置元素隐藏（cosmetic）通用选择器，注入 CSS display:none。
BUILTIN_COSMETIC = [
    ".adsbygoogle", "ins.adsbygoogle", "[id^='google_ads']",
    "[class*='ad-banner']", "[class*='advertisement']", ".ad-container",
    "#cookie-banner", ".cookie-consent", "[class*='cookie-notice']",
]


def _host_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def _domain_match(host: str, domain: str) -> bool:
    domain = domain.lower().lstrip(".")
    return host == domain or host.endswith("." + domain)


class _Rule:
    __slots__ = ("raw", "exception", "domain", "pattern", "regex")

    def __init__(self, raw, exception, domain, pattern, regex):
        self.raw, self.exception = raw, exception
        self.domain, self.pattern, self.regex = domain, pattern, regex

    def matches(self, url: str, host: str) -> bool:
        if self.domain:
            if not _domain_match(host, self.domain):
                return False
            if self.pattern:  # 域名后的路径片段
                return self.pattern in urlparse(url).path
            return True
        if self.regex is not None:
            return bool(self.regex.search(url))
        return self.pattern in url if self.pattern else False


def _parse_rule(line: str):
    """解析 ABP/uBlock 子集。返回 _Rule / ('cosmetic', domain, selector) / None。"""
    line = line.strip()
    if not line or line.startswith(("!", "#", "[")) and "##" not in line:
        if "##" not in line:
            return None
    # hosts 格式: 0.0.0.0 ads.example.com
    m = re.match(r"^(?:0\.0\.0\.0|127\.0\.0\.1)\s+([a-zA-Z0-9.-]+)$", line)
    if m:
        return _Rule(line, False, m.group(1).lower(), "", None)
    # scriptlet/程序化隐藏不支持，诚实跳过（统计为 ignored）
    if any(tok in line for tok in ("##+js", "#@#", "#$#", "#?#", "#%#")):
        return None
    # 元素隐藏: domain##selector 或 ##selector（支持逗号多域名，~排除域名跳过）
    if "##" in line and not line.startswith("||"):
        dom, _, sel = line.partition("##")
        sel = sel.strip()
        if not sel:
            return None
        doms = [d.strip().lower() for d in dom.split(",")
                if d.strip() and not d.strip().startswith("~")]
        if dom.strip() and not doms:
            return None
        return [("cosmetic", d, sel) for d in doms] or \
            [("cosmetic", "", sel)]
    exception = line.startswith("@@")
    body = line[2:] if exception else line
    # 去掉 $选项（third-party/script 等，本引擎不区分资源类型，诚实说明）
    if "$" in body and not body.startswith("/"):
        body = body.split("$", 1)[0]
    body = body.strip()
    if not body:
        return None
    # 正则规则 /.../
    if len(body) > 2 and body.startswith("/") and body.endswith("/"):
        try:
            return _Rule(line, exception, "", "", re.compile(body[1:-1]))
        except re.error:
            return None
    # ||domain^ 或 ||domain/path
    if body.startswith("||"):
        rest = body[2:]
        rest = rest.split("^", 1)[0]
        if "/" in rest:
            dom, _, path = rest.partition("/")
            return _Rule(line, exception, dom.lower(), "/" + path, None)
        dom = rest.strip("|")
        if dom:
            return _Rule(line, exception, dom.lower(), "", None)
        return None
    # |http://... 起始锚定
    if body.startswith("|"):
        pat = body[1:].rstrip("|")
        rx = re.compile("^" + re.escape(pat).replace(r"\*", ".*"))
        return _Rule(line, exception, "", "", rx)
    # 纯域名
    if re.fullmatch(r"[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+", body):
        return _Rule(line, exception, body.lower(), "", None)
    # 通配符子串
    if "*" in body:
        rx = re.compile(re.escape(body).replace(r"\*", ".*"))
        return _Rule(line, exception, "", "", rx)
    return _Rule(line, exception, "", body, None)


class AdBlocker:
    """广告/跟踪拦截引擎（ABP 子集）。

    支持：||域名^、||域名/路径、@@例外、##元素隐藏、hosts 格式、
    通配符、正则、纯域名、子串。站点白名单优先于一切。
    不支持（诚实）：scriptlet、程序化隐藏、$选项的资源类型区分——
    效果弱于完整 uBlock Origin，但常见广告/跟踪域名可拦。
    """

    def __init__(self, use_builtin: bool = True):
        self.rules: list[_Rule] = []
        self._domain_rules: dict[str, list[_Rule]] = {}
        self._pattern_rules: list[_Rule] = []
        self._cosmetic_seen: set = set()
        self.cosmetic: list[tuple[str, str]] = []  # (domain or "", selector)
        self.whitelist: set[str] = set()
        self.enabled = True
        self.blocked_count = 0
        self.blocked_by_host: dict[str, int] = {}
        if use_builtin:
            for d in BUILTIN_BLOCK_DOMAINS:
                if "/" in d:  # 带路径的内置项走规则解析
                    self.add_rule("||" + d)
                else:
                    self._index(_Rule(d, False, d, "", None))
            for sel in BUILTIN_COSMETIC:
                self._add_cosmetic("", sel)

    def _index(self, rule):
        self.rules.append(rule)
        if rule.domain:
            self._domain_rules.setdefault(rule.domain, []).append(rule)
        else:
            self._pattern_rules.append(rule)

    def _add_cosmetic(self, domain, selector):
        key = (domain, selector)
        if key not in self._cosmetic_seen:
            self._cosmetic_seen.add(key)
            self.cosmetic.append(key)

    def add_rule(self, line: str) -> bool:
        parsed = _parse_rule(line)
        if parsed is None:
            return False
        if isinstance(parsed, list):
            for _, dom, sel in parsed:
                self._add_cosmetic(dom, sel)
        elif isinstance(parsed, tuple):
            self._add_cosmetic(parsed[1], parsed[2])
        else:
            self._index(parsed)
        return True

    def load_rules_text(self, text: str) -> int:
        n = 0
        for line in text.splitlines():
            if self.add_rule(line):
                n += 1
        return n

    def load_rules_file(self, path) -> int:
        return self.load_rules_text(Path(path).read_text(
            encoding="utf-8", errors="ignore"))

    def set_whitelist(self, domains):
        self.whitelist = {d.lower().lstrip(".") for d in domains if d.strip()}

    def is_whitelisted(self, host: str) -> bool:
        return any(_domain_match(host, d) for d in self.whitelist)

    def should_block(self, url: str, page_url: str = "",
                     is_main_frame: bool = False) -> bool:
        """主框架导航永不拦截（避免整页打不开）；白名单站点不拦。"""
        if not self.enabled or is_main_frame:
            return False
        host = _host_of(url)
        if not host or host in ("localhost", "127.0.0.1"):
            return False
        page_host = _host_of(page_url) if page_url else ""
        if page_host and self.is_whitelisted(page_host):
            return False
        # 域名规则走后缀索引（EasyList 数万条也不逐条扫），其余走 pattern 列表
        blocked = False
        labels = host.split(".")
        candidates = []
        for i in range(len(labels) - 1):
            candidates += self._domain_rules.get(".".join(labels[i:]), [])
        candidates += self._pattern_rules
        for rule in candidates:
            if rule.matches(url, host):
                if rule.exception:
                    return False
                blocked = True
        if blocked:
            self.blocked_count += 1
            self.blocked_by_host[host] = self.blocked_by_host.get(host, 0) + 1
        return blocked

    def cosmetic_css(self, page_url: str = "", generic_cap=2000) -> str:
        # 通用隐藏规则封顶（学 uBO 性能模式）：EasyList 通用选择器数千条，
        # 全注入每页太重；站点专属规则优先保留。
        host = _host_of(page_url)
        site = [s for d, s in self.cosmetic
                if d and host and _domain_match(host, d)]
        generic = [s for d, s in self.cosmetic if not d][:generic_cap]
        sels = site + generic
        if not sels:
            return ""
        return ",".join(sels) + "{display:none !important}"


# ---------------------------------------------------------------- 存储
def default_data_dir() -> Path:
    env = os.environ.get("PUPPY_BROWSER_HOME")
    if env:
        return Path(env)
    return Path.home() / ".puppy-browser"


class Store:
    """书签/历史/下载/设置/会话，SQLite。密码永不入库。"""

    def __init__(self, data_dir=None):
        self.dir = Path(data_dir) if data_dir else default_data_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.dir / "browser.db"))
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS bookmarks(
            id INTEGER PRIMARY KEY, url TEXT UNIQUE, title TEXT,
            folder TEXT DEFAULT '', created REAL);
        CREATE TABLE IF NOT EXISTS history(
            url TEXT PRIMARY KEY, title TEXT, visits INTEGER DEFAULT 1,
            last_visit REAL);
        CREATE TABLE IF NOT EXISTS downloads(
            id INTEGER PRIMARY KEY, url TEXT, filename TEXT, path TEXT,
            state TEXT, received INTEGER DEFAULT 0, total INTEGER DEFAULT 0,
            created REAL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS session(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS permissions(
            host TEXT, kind TEXT, decision TEXT, updated REAL,
            PRIMARY KEY(host, kind));
        """)
        self.db.commit()

    def close(self):
        self.db.close()

    # 设置
    def get_setting(self, key, default=None):
        row = self.db.execute(
            "SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (ValueError, TypeError):
            return row["value"]

    def set_setting(self, key, value):
        self.db.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)))
        self.db.commit()

    # 书签
    def add_bookmark(self, url, title="", folder=""):
        self.db.execute(
            "INSERT INTO bookmarks(url,title,folder,created) VALUES(?,?,?,?) "
            "ON CONFLICT(url) DO UPDATE SET title=excluded.title,"
            "folder=excluded.folder",
            (url, title or url, folder, time.time()))
        self.db.commit()

    def remove_bookmark(self, url):
        self.db.execute("DELETE FROM bookmarks WHERE url=?", (url,))
        self.db.commit()

    def is_bookmarked(self, url) -> bool:
        return self.db.execute(
            "SELECT 1 FROM bookmarks WHERE url=?", (url,)).fetchone() is not None

    def list_bookmarks(self, query=""):
        if query:
            rows = self.db.execute(
                "SELECT * FROM bookmarks WHERE url LIKE ? OR title LIKE ? "
                "ORDER BY created DESC", (f"%{query}%", f"%{query}%"))
        else:
            rows = self.db.execute(
                "SELECT * FROM bookmarks ORDER BY created DESC")
        return [dict(r) for r in rows]

    def export_bookmarks_html(self) -> str:
        items = "\n".join(
            f'<DT><A HREF="{html_mod.escape(b["url"], quote=True)}">'
            f'{html_mod.escape(b["title"] or b["url"])}</A>'
            for b in self.list_bookmarks())
        return ("<!DOCTYPE NETSCAPE-Bookmark-file-1>\n"
                '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">\n'
                "<TITLE>小狗浏览器书签</TITLE>\n<H1>书签</H1>\n<DL><p>\n"
                + items + "\n</DL><p>\n")

    def import_bookmarks_html(self, text: str) -> int:
        n = 0
        for url, title in re.findall(
                r'<A[^>]+HREF="([^"]+)"[^>]*>(.*?)</A>', text, re.I | re.S):
            self.add_bookmark(html_mod.unescape(url),
                              html_mod.unescape(re.sub(r"<[^>]+>", "", title)))
            n += 1
        return n

    # 历史
    def add_history(self, url, title=""):
        if not url or url.startswith(("about:", "data:")):
            return
        self.db.execute(
            "INSERT INTO history(url,title,visits,last_visit) VALUES(?,?,1,?) "
            "ON CONFLICT(url) DO UPDATE SET title=excluded.title,"
            "visits=visits+1,last_visit=excluded.last_visit",
            (url, title or url, time.time()))
        self.db.commit()

    def list_history(self, query="", limit=500):
        if query:
            rows = self.db.execute(
                "SELECT * FROM history WHERE url LIKE ? OR title LIKE ? "
                "ORDER BY last_visit DESC LIMIT ?",
                (f"%{query}%", f"%{query}%", limit))
        else:
            rows = self.db.execute(
                "SELECT * FROM history ORDER BY last_visit DESC LIMIT ?",
                (limit,))
        return [dict(r) for r in rows]

    def clear_history(self):
        self.db.execute("DELETE FROM history")
        self.db.commit()

    def suggestions(self, prefix, limit=8):
        """地址栏建议：书签优先，其次历史（按访问次数）。"""
        if not prefix:
            return []
        like = f"%{prefix}%"
        out, seen = [], set()
        for table, order in (("bookmarks", "created DESC"),
                             ("history", "visits DESC, last_visit DESC")):
            for r in self.db.execute(
                    f"SELECT url,title FROM {table} WHERE url LIKE ? "
                    f"OR title LIKE ? ORDER BY {order} LIMIT ?",
                    (like, like, limit)):
                if r["url"] not in seen:
                    seen.add(r["url"])
                    out.append({"url": r["url"], "title": r["title"]})
        return out[:limit]

    # 下载
    def add_download(self, url, filename, path, state="进行中"):
        cur = self.db.execute(
            "INSERT INTO downloads(url,filename,path,state,created) "
            "VALUES(?,?,?,?,?)", (url, filename, path, state, time.time()))
        self.db.commit()
        return cur.lastrowid

    def update_download(self, dl_id, state=None, received=None, total=None):
        sets, args = [], []
        for col, val in (("state", state), ("received", received),
                         ("total", total)):
            if val is not None:
                sets.append(f"{col}=?")
                args.append(val)
        if sets:
            self.db.execute(
                f"UPDATE downloads SET {','.join(sets)} WHERE id=?",
                (*args, dl_id))
            self.db.commit()

    def list_downloads(self, limit=200):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM downloads ORDER BY created DESC LIMIT ?", (limit,))]

    def clear_downloads(self):
        self.db.execute("DELETE FROM downloads")
        self.db.commit()


    # 站点权限（学 Firefox：按站点记 allow/deny/ask，默认拒绝敏感项）
    def get_permission(self, host, kind):
        row = self.db.execute(
            "SELECT decision FROM permissions WHERE host=? AND kind=?",
            ((host or "").lower(), kind)).fetchone()
        return row["decision"] if row else None

    def set_permission(self, host, kind, decision):
        if decision not in PERMISSION_DECISIONS:
            raise ValueError(f"未知权限决定: {decision}")
        if kind not in PERMISSION_KINDS:
            raise ValueError(f"未知权限类型: {kind}")
        host = (host or "").strip().lower()
        if not host:
            raise ValueError("host 不能为空")
        if decision == "ask":  # ask = 清除记录，回到默认询问/拒绝
            self.db.execute(
                "DELETE FROM permissions WHERE host=? AND kind=?",
                (host, kind))
        else:
            self.db.execute(
                "INSERT INTO permissions(host,kind,decision,updated) "
                "VALUES(?,?,?,?) ON CONFLICT(host,kind) DO UPDATE SET "
                "decision=excluded.decision,updated=excluded.updated",
                (host, kind, decision, time.time()))
        self.db.commit()

    def list_permissions(self, host=""):
        if host:
            rows = self.db.execute(
                "SELECT * FROM permissions WHERE host=? ORDER BY kind",
                (host.lower(),))
        else:
            rows = self.db.execute(
                "SELECT * FROM permissions ORDER BY host,kind")
        return [dict(r) for r in rows]

    def clear_permissions(self, host=""):
        if host:
            self.db.execute("DELETE FROM permissions WHERE host=?",
                            (host.lower(),))
        else:
            self.db.execute("DELETE FROM permissions")
        self.db.commit()

    # 会话恢复
    def save_session(self, tabs):
        """tabs: [{url,title,pinned}]，只存普通窗口（无痕永不存）。"""
        self.db.execute(
            "INSERT INTO session(key,value) VALUES('tabs',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (json.dumps(tabs, ensure_ascii=False),))
        self.db.commit()

    def load_session(self):
        row = self.db.execute(
            "SELECT value FROM session WHERE key='tabs'").fetchone()
        if not row:
            return []
        try:
            return json.loads(row["value"])
        except ValueError:
            return []


# ---------------------------------------------------------------- 阅读模式
_SKIP_TAGS = {"script", "style", "nav", "header", "footer", "aside",
              "form", "button", "svg", "iframe", "noscript"}


class _ReaderParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self._skip_depth = 0
        self._cur = None          # 当前段落缓冲 (tag, [text])
        self.blocks = []          # (tag, text)

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in ("p", "h1", "h2", "h3", "li", "blockquote", "pre") \
                and not self._skip_depth:
            self._cur = (tag, [])

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag == "title":
            self._in_title = False
        elif self._cur and tag == self._cur[0]:
            text = " ".join("".join(self._cur[1]).split())
            if len(text) >= (2 if tag.startswith("h") else 20):
                self.blocks.append((tag, text))
            self._cur = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._cur is not None and not self._skip_depth:
            self._cur[1].append(data)


def extract_readable(html_text: str) -> dict:
    """阅读模式：抽标题+正文段落，生成干净页面。简易启发式，非 Readability 全量。"""
    parser = _ReaderParser()
    try:
        parser.feed(html_text or "")
    except Exception:
        pass
    title = " ".join(parser.title.split()) or "阅读模式"
    paras = parser.blocks
    body = "\n".join(
        f"<{tag}>{html_mod.escape(text)}</{tag}>" for tag, text in paras)
    page = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{html_mod.escape(title)}</title><style>"
        "body{max-width:720px;margin:40px auto;padding:0 20px;"
        "font:18px/1.8 system-ui,sans-serif;color:#222;background:#fff}"
        "@media(prefers-color-scheme:dark){body{background:#1a1a1a;color:#ddd}}"
        "h1{font-size:28px;line-height:1.4}</style></head><body>"
        f"<h1>{html_mod.escape(title)}</h1>{body}</body></html>")
    return {"title": title, "paragraphs": [t for _, t in paras],
            "html": page, "chars": sum(len(t) for _, t in paras)}


# ---------------------------------------------------------------- 密码提醒
def has_password_field(html_text: str) -> bool:
    return bool(re.search(
        r"<input[^>]+type\s*=\s*['\"]?password", html_text or "", re.I))


PASSWORD_HINT = ("检测到密码输入框：小狗浏览器不保存明文密码，"
                 "请用小狗工作台的密码箱保管密码。")


def unique_download_path(directory, filename) -> Path:
    """同名不覆盖：a.zip -> a (1).zip。"""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    name = Path(filename or "download").name or "download"
    target = directory / name
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    for i in range(1, 10000):
        cand = directory / f"{stem} ({i}){suffix}"
        if not cand.exists():
            return cand
    return target

# ================================================================ v1.1.0
# 学 Arc/Zen/Vivaldi（垂直标签/分组/命令面板）、uBlock/EasyList（订阅）、
# Firefox（站点权限/翻译）、夸克（截图/翻译入口）、Edge/Vivaldi（标签休眠）。
# 只学优点，不学账号/会员/广告。

# ---------------------------------------------------------------- 标签分组
GROUP_COLORS = ["蓝", "绿", "橙", "紫", "粉", "灰"]


def normalize_group(name) -> str:
    """分组名清洗：去空白、限长，空=未分组。"""
    return " ".join(str(name or "").split())[:16]


def group_tabs(tabs) -> dict:
    """tabs:[{url,title,group,...}] -> {分组名:[tab,...]}，未分组归 ''。"""
    out: dict[str, list] = {}
    for t in tabs or []:
        out.setdefault(normalize_group(t.get("group", "")), []).append(t)
    return out


def tab_display_title(title, pinned=False, group="", sleeping=False) -> str:
    prefix = ""
    if sleeping:
        prefix += "💤 "
    if pinned:
        prefix += "📌 "
    g = normalize_group(group)
    if g:
        prefix += f"[{g}] "
    return prefix + (title or "新标签")[:24]


# ---------------------------------------------------------------- 命令面板
# 学 Vivaldi Quick Commands / Arc Command Bar / qutebrowser 命令补全：
# 一个入口搜标签/书签/历史/命令，支持 tab:/bookmark:/history:/command: 前缀。
COMMANDS = [
    {"id": "new_tab", "title": "新建标签", "hint": "Ctrl+T"},
    {"id": "private", "title": "无痕窗口", "hint": "Ctrl+Shift+N"},
    {"id": "restore_closed", "title": "恢复关闭的标签", "hint": "Ctrl+Shift+T"},
    {"id": "bookmarks", "title": "书签", "hint": "Ctrl+Shift+O"},
    {"id": "history", "title": "历史", "hint": "Ctrl+H"},
    {"id": "downloads", "title": "下载", "hint": "Ctrl+J"},
    {"id": "reader", "title": "阅读模式", "hint": ""},
    {"id": "translate", "title": "翻译此页（公开翻译页）", "hint": ""},
    {"id": "screenshot", "title": "整页截图保存", "hint": "Ctrl+Shift+S"},
    {"id": "vertical_tabs", "title": "切换垂直/横向标签栏", "hint": ""},
    {"id": "sleep_tabs", "title": "休眠不活跃标签（省内存）", "hint": ""},
    {"id": "shield", "title": "广告/跟踪拦截与规则订阅", "hint": ""},
    {"id": "permissions", "title": "站点权限管理", "hint": ""},
    {"id": "theme", "title": "深/浅色切换", "hint": ""},
    {"id": "settings", "title": "设置", "hint": ""},
    {"id": "find", "title": "页内查找", "hint": "Ctrl+F"},
]
_PALETTE_PREFIXES = {"tab": "tab", "bookmark": "bookmark",
                     "history": "history", "command": "command",
                     "标签": "tab", "书签": "bookmark",
                     "历史": "history", "命令": "command"}


def _score(query: str, *fields) -> int:
    q = query.lower()
    best = 0
    for f in fields:
        f = (f or "").lower()
        if not f:
            continue
        if f == q:
            best = max(best, 100)
        elif f.startswith(q):
            best = max(best, 80)
        elif q in f:
            best = max(best, 50)
        elif all(ch in f for ch in q):  # 子序列弱匹配
            best = max(best, 10)
    return best


def search_palette(query, tabs=None, bookmarks=None, history=None,
                   limit=20) -> list:
    """命令面板搜索。返回 [{kind,id/title,url,hint,score}]，高分在前；
    同分按 tab>bookmark>history>command。空查询返回全部命令。"""
    query = (query or "").strip()
    kind_filter = None
    if ":" in query or "：" in query:
        head, _, rest = query.replace("：", ":").partition(":")
        if head.strip().lower() in _PALETTE_PREFIXES:
            kind_filter = _PALETTE_PREFIXES[head.strip().lower()]
            query = rest.strip()
    pools = []
    if kind_filter in (None, "tab"):
        for i, t in enumerate(tabs or []):
            pools.append(("tab", str(i), t.get("title") or t.get("url", ""),
                          t.get("url", ""), t.get("group", "")))
    if kind_filter in (None, "bookmark"):
        for b in bookmarks or []:
            pools.append(("bookmark", b.get("url", ""),
                          b.get("title") or b.get("url", ""),
                          b.get("url", ""), "书签"))
    if kind_filter in (None, "history"):
        for h in history or []:
            pools.append(("history", h.get("url", ""),
                          h.get("title") or h.get("url", ""),
                          h.get("url", ""), "历史"))
    if kind_filter in (None, "command"):
        for c in COMMANDS:
            pools.append(("command", c["id"], c["title"], "", c["hint"]))
    order = {"tab": 0, "bookmark": 1, "history": 2, "command": 3}
    out = []
    for kind, ident, title, url, hint in pools:
        score = 1 if not query else _score(query, title, url, ident)
        if score:
            out.append({"kind": kind, "id": ident, "title": title,
                        "url": url, "hint": hint, "score": score})
    out.sort(key=lambda x: (-x["score"], order[x["kind"]], x["title"]))
    # 去重：同一 URL 的书签/历史只留靠前一条
    seen, deduped = set(), []
    for item in out:
        key = item["url"] if item["kind"] in ("bookmark", "history") else None
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        deduped.append(item)
    return deduped[:limit]


# ---------------------------------------------------------------- 规则订阅
KNOWN_SUBSCRIPTIONS = [
    {"name": "EasyList", "url": "https://easylist.to/easylist/easylist.txt",
     "desc": "广告拦截（英文/国际站为主）"},
    {"name": "EasyPrivacy",
     "url": "https://easylist.to/easylist/easyprivacy.txt",
     "desc": "跟踪拦截"},
]
_SUB_META_RE = re.compile(r"^!\s*(Title|Expires|Homepage|Version|"
                          r"Last modified)\s*:\s*(.+)$", re.I)


def parse_subscription_meta(text: str) -> dict:
    meta = {}
    for line in (text or "").splitlines()[:60]:
        m = _SUB_META_RE.match(line.strip())
        if m:
            meta[m.group(1).lower().replace(" ", "_")] = m.group(2).strip()
    return meta


def subscription_stats(blocker: AdBlocker, text: str) -> dict:
    """把订阅文本喂给 blocker 并统计：network/cosmetic/exception/ignored。
    scriptlet/程序化隐藏等不支持的规则计入 ignored，诚实可见。"""
    stats = {"network": 0, "cosmetic": 0, "exception": 0, "ignored": 0,
             "comments": 0}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith(("!", "[")):
            stats["comments"] += 1
            continue
        before_cos = len(blocker.cosmetic)
        parsed = _parse_rule(line)
        if parsed is None:
            stats["ignored"] += 1
            continue
        if isinstance(parsed, list):
            for _, dom, sel in parsed:
                blocker._add_cosmetic(dom, sel)
            stats["cosmetic"] += max(1, len(blocker.cosmetic) - before_cos)
        elif isinstance(parsed, tuple):
            blocker._add_cosmetic(parsed[1], parsed[2])
            stats["cosmetic"] += 1
        else:
            blocker._index(parsed)
            stats["exception" if parsed.exception else "network"] += 1
    stats["total_rules"] = len(blocker.rules)
    stats["total_cosmetic"] = len(blocker.cosmetic)
    stats["meta"] = parse_subscription_meta(text)
    return stats


def fetch_subscription(url: str, timeout=15, max_bytes=20_000_000,
                       opener=None, require_header=False) -> str:
    """拉取规则订阅（仅 http/https，限大小/超时）。opener 可注入以便单测。"""
    if not (url or "").lower().startswith(("http://", "https://")):
        raise ValueError("订阅地址必须是 http/https")
    req = urllib.request.Request(
        url, headers={"User-Agent": f"puppy-browser/{__version__}",
                      "Accept-Encoding": "gzip"})
    open_fn = opener or urllib.request.urlopen
    data = b""
    expected = 0
    encoding = ""
    for attempt in range(3):  # 实测大订阅会被截断：重试，残缺绝不当成功
        try:
            with open_fn(req, timeout=timeout) as resp:
                headers = getattr(resp, "headers", None) or {}
                encoding = ""
                try:
                    encoding = (headers.get("Content-Encoding") or "").lower()
                except AttributeError:
                    pass
                try:
                    expected = int(headers.get("Content-Length") or 0)
                except (ValueError, AttributeError):
                    expected = 0
                chunks = []
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    if sum(len(c) for c in chunks) > max_bytes:
                        break
                data = b"".join(chunks)
            if expected and len(data) < expected * 0.98:
                raise IOError(
                    f"订阅下载不完整：{len(data)}/{expected} 字节")
            break
        except Exception as exc:
            partial = getattr(exc, "partial", None)
            if partial and (not expected
                            or len(partial) >= expected * 0.98):
                data = partial
                break
            if attempt == 2:
                raise IOError(f"订阅下载失败（已重试3次）：{exc}") from exc
    if len(data) > max_bytes:
        raise ValueError(f"订阅文件超过 {max_bytes} 字节上限，已拒绝")
    if encoding == "gzip":
        import gzip as _gzip
        data = _gzip.decompress(data)
    text = data.decode("utf-8", errors="ignore")
    if require_header:
        head = "\n".join(text.splitlines()[:10])
        if "! Title:" not in head and "[Adblock" not in head:
            raise IOError("订阅内容不完整或不是规则清单（缺清单头），已拒绝装载")
    return text


def subscription_slug(name_or_url: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", str(name_or_url or "")).strip("-")
    return (slug.lower()[:60] or "subscription")


def cache_subscription(data_dir, name, text) -> Path:
    d = Path(data_dir) / "subscriptions"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{subscription_slug(name)}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def load_cached_subscriptions(blocker: AdBlocker, data_dir) -> dict:
    """启动时加载已缓存订阅，返回 {文件名: stats}。无缓存返回 {}。"""
    d = Path(data_dir) / "subscriptions"
    out = {}
    if d.is_dir():
        for path in sorted(d.glob("*.txt")):
            out[path.name] = subscription_stats(
                blocker, path.read_text(encoding="utf-8", errors="ignore"))
    return out


# ---------------------------------------------------------------- 站点权限
PERMISSION_KINDS = ("camera", "microphone", "notifications",
                    "geolocation", "clipboard", "media")
PERMISSION_LABELS = {"camera": "摄像头", "microphone": "麦克风",
                     "notifications": "通知", "geolocation": "定位",
                     "clipboard": "剪贴板读取", "media": "摄像头+麦克风"}
PERMISSION_DECISIONS = ("allow", "deny", "ask")
# 默认：敏感权限一律先拒绝/询问，绝不默认放行（学 Firefox 默认询问，
# 我们更保守：未记录的站点按 deny 处理，GUI 可弹窗改判并记住）。
DEFAULT_PERMISSION = "deny"


def effective_permission(stored) -> str:
    return stored if stored in ("allow", "deny") else DEFAULT_PERMISSION


# ---------------------------------------------------------------- 标签休眠
def should_sleep(tab: dict, now: float, idle_minutes=30) -> bool:
    """tab: {pinned,current,sleeping,last_active,audible}。固定/当前/
    正在出声/已休眠的不休眠；idle_minutes<=0 表示关闭自动休眠。"""
    if idle_minutes is None or idle_minutes <= 0:
        return False
    if tab.get("pinned") or tab.get("current") or tab.get("sleeping") \
            or tab.get("audible"):
        return False
    last = tab.get("last_active") or 0
    return bool(last) and (now - last) >= idle_minutes * 60


def pick_sleep_candidates(tabs, now: float, idle_minutes=30) -> list:
    return [i for i, t in enumerate(tabs or [])
            if should_sleep(t, now, idle_minutes)]


def format_sleep_hint(count: int) -> str:
    if count <= 0:
        return "没有可休眠的标签（固定/当前/出声标签不休眠）"
    return (f"已休眠 {count} 个不活跃标签省内存，点开自动恢复"
            "（表单未提交内容可能丢失）")


# ---------------------------------------------------------------- 翻译入口
def translate_page_url(url: str, target="zh-CN") -> str:
    """整页翻译：打开公开翻译页。诚实：网址会发给 Google 翻译服务，
    不是本地翻译；内网/本地页不翻译，返回空串。"""
    host = _host_of(url or "")
    if not host or host in ("localhost", "127.0.0.1") \
            or not (url or "").startswith(("http://", "https://")):
        return ""
    from urllib.parse import quote
    return ("https://translate.google.com/translate?sl=auto"
            f"&tl={target}&u={quote(url, safe='')}")


def translate_text_url(text: str, target="zh-CN") -> str:
    from urllib.parse import quote
    text = (text or "").strip()[:2000]
    if not text:
        return ""
    return (f"https://translate.google.com/?sl=auto&tl={target}"
            f"&text={quote(text, safe='')}&op=translate")


# ---------------------------------------------------------------- 截图
def screenshot_filename(title="", url="", when=None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S",
                          time.localtime(when if when is not None
                                         else time.time()))
    base = re.sub(r"[\\/:*?\"<>|\s]+", "-",
                  (title or _host_of(url) or "page").strip())[:40].strip("-")
    return f"小狗截图-{base or 'page'}-{stamp}.png"


def plan_screenshot(view_w, view_h, page_h, cap=12000) -> dict:
    """整页截图计划：页面比视口高就临时拉高视图抓取，超 cap 截断并明说。"""
    view_w, view_h = max(1, int(view_w)), max(1, int(view_h))
    page_h = int(page_h or view_h)
    target = min(max(view_h, page_h), cap)
    return {"width": view_w, "height": target,
            "full_page": page_h <= cap, "truncated": page_h > cap}


# ---------------------------------------------------------------- 下载通知
def human_size(n) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def format_download_notification(filename, state, total=0) -> str:
    size = f"（{human_size(total)}）" if total else ""
    return f"下载{state}：{filename}{size}"
