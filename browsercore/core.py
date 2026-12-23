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

__version__ = "1.3.0"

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


STRICT_TRACKING_PARAMS = {
    "ref", "referrer", "source", "campaign", "_hsenc", "_hsmi", "hsa_acc",
    "hsa_cam", "hsa_grp", "hsa_ad", "hsa_src", "oly_anon_id", "oly_enc_id",
    "__s", "rb_clickid", "s_cid", "ml_subscriber", "ml_subscriber_hash",
}


def strip_tracking_params(url: str, strict: bool = False) -> str:
    """去掉常见跟踪参数（学 Brave/Shroudbyte），其余参数原样保留。
    strict（Shields 严格等级）额外去掉 ref/source 等可能有功能用途的
    参数——可能影响来源统计/个别跳转，属严格模式的明确取舍。"""
    try:
        parts = urlparse(url)
    except ValueError:
        return url
    if not parts.query:
        return url
    drop = TRACKING_PARAMS | STRICT_TRACKING_PARAMS if strict \
        else TRACKING_PARAMS
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in drop]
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
    if any(tok in line for tok in ("##+js", "#$#", "#?#", "#%#")):
        return None
    # 元素隐藏例外 domain#@#selector（v1.3，学 EasyList/uBO）：该站不隐藏
    if "#@#" in line:
        dom, _, sel = line.partition("#@#")
        sel = sel.strip()
        if not sel:
            return None
        doms = [d.strip().lower() for d in dom.split(",")
                if d.strip() and not d.strip().startswith("~")]
        return [("cosmetic_exception", d, sel) for d in doms] or \
            [("cosmetic_exception", "", sel)]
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
        self.cosmetic_exceptions: list[tuple[str, str]] = []  # #@# 例外
        self.whitelist: set[str] = set()
        self.enabled = True
        self.blocked_count = 0
        self.blocked_by_host: dict[str, int] = {}
        # v1.2 Shields：全局等级 + 站点例外 + 指纹防护开关 + 按站点统计
        self.level = "standard"          # off / standard / strict
        self.site_exceptions: dict[str, str] = {}   # host -> allow/standard/strict
        self.fingerprint = True
        self.site_fingerprint: dict[str, bool] = {}
        self.blocked_by_site: dict[str, int] = {}
        self.blocked_hosts_by_site: dict[str, dict[str, int]] = {}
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
    def _add_cosmetic_exception(self, domain, selector):
        key = (domain, selector)
        if key not in self.cosmetic_exceptions:
            self.cosmetic_exceptions.append(key)

    def add_rule(self, line: str) -> bool:
        parsed = _parse_rule(line)
        if parsed is None:
            return False
        if isinstance(parsed, list):
            for kind, dom, sel in parsed:
                if kind == "cosmetic_exception":
                    self._add_cosmetic_exception(dom, sel)
                else:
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

    # ------------------------------------------------ v1.2 Shields 等级
    def set_level(self, level: str):
        if level not in SHIELD_LEVELS:
            raise ValueError(f"未知防护等级: {level}")
        self.level = level
        self.enabled = level != "off"

    def set_site_exceptions(self, exceptions: dict):
        self.site_exceptions = {
            str(h).lower().lstrip("."): v for h, v in (exceptions or {}).items()
            if v in SHIELD_SITE_VALUES and str(h).strip()}

    def effective_level(self, page_host: str) -> str:
        """站点例外（最具体域名优先）> 旧白名单（=allow）> 全局等级。"""
        host = (page_host or "").lower()
        if host:
            best, best_len = None, -1
            for dom, val in self.site_exceptions.items():
                if _domain_match(host, dom) and len(dom) > best_len:
                    best, best_len = val, len(dom)
            if best is not None:
                return "off" if best == "allow" else best
            if self.is_whitelisted(host):
                return "off"
        return self.level

    def fingerprint_enabled(self, page_host: str) -> bool:
        host = (page_host or "").lower()
        best, best_len = None, -1
        for dom, val in self.site_fingerprint.items():
            if host and _domain_match(host, dom) and len(dom) > best_len:
                best, best_len = bool(val), len(dom)
        return self.fingerprint if best is None else best

    def site_stats(self, page_host: str) -> dict:
        """某站点本次会话拦截统计（学 Brave 面板/uBO 弹窗的按域计数）。"""
        host = (page_host or "").lower()
        hosts = self.blocked_hosts_by_site.get(host, {})
        return {"site": host,
                "total": self.blocked_by_site.get(host, 0),
                "hosts": sorted(hosts.items(), key=lambda kv: -kv[1])}

    def should_block(self, url: str, page_url: str = "",
                     is_main_frame: bool = False) -> bool:
        """主框架导航永不拦截（避免整页打不开）；站点等级 off 不拦；
        strict 额外拦指纹/会话回放等域名（STRICT_EXTRA_DOMAINS）。"""
        if is_main_frame:
            return False
        host = _host_of(url)
        if not host or host in ("localhost", "127.0.0.1"):
            return False
        page_host = _host_of(page_url) if page_url else ""
        level = self.effective_level(page_host) if page_host else self.level
        if level == "off":
            return False
        # enabled 是旧版总开关（set_level 会同步）；站点例外等级优先于它，
        # 所以全局关 + 本站 strict 仍然拦。手动 enabled=False 且无例外时不拦。
        if not self.enabled and level == self.level:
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
        if not blocked and level == "strict" and any(
                _domain_match(host, d) for d in STRICT_EXTRA_DOMAINS):
            blocked = True
        if blocked:
            self.blocked_count += 1
            self.blocked_by_host[host] = self.blocked_by_host.get(host, 0) + 1
            site = page_host or host
            self.blocked_by_site[site] = self.blocked_by_site.get(site, 0) + 1
            per = self.blocked_hosts_by_site.setdefault(site, {})
            per[host] = per.get(host, 0) + 1
        return blocked

    def cosmetic_css(self, page_url: str = "", generic_cap=2000) -> str:
        # 通用隐藏规则封顶（学 uBO 性能模式）：EasyList 通用选择器数千条，
        # 全注入每页太重；站点专属规则优先保留。
        host = _host_of(page_url)
        site = [s for d, s in self.cosmetic
                if d and host and _domain_match(host, d)]
        generic = [s for d, s in self.cosmetic if not d][:generic_cap]
        # #@# 例外优先（与规则先后无关）：本站命中的例外选择器不隐藏
        excepted = {sel for d, sel in self.cosmetic_exceptions
                    if not d or (host and _domain_match(host, d))}
        sels = [s for s in site + generic if s not in excepted]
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
        CREATE TABLE IF NOT EXISTS shield_stats(
            host TEXT PRIMARY KEY, total INTEGER DEFAULT 0, updated REAL);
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

    # Shields 累计统计（GUI 打开面板/关闭时把会话增量落盘，近似累计）
    def add_shield_stats(self, site_host, delta):
        host = (site_host or "").strip().lower()
        if not host or not delta or int(delta) <= 0:
            return
        self.db.execute(
            "INSERT INTO shield_stats(host,total,updated) VALUES(?,?,?) "
            "ON CONFLICT(host) DO UPDATE SET total=total+excluded.total,"
            "updated=excluded.updated", (host, int(delta), time.time()))
        self.db.commit()

    def list_shield_stats(self, limit=50):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM shield_stats ORDER BY total DESC LIMIT ?",
            (limit,))]

    def clear_shield_stats(self):
        self.db.execute("DELETE FROM shield_stats")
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
            if len(text) >= (1 if tag.startswith("h") else 20):
                self.blocks.append((tag, text))
            self._cur = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._cur is not None and not self._skip_depth:
            self._cur[1].append(data)


READER_THEMES = {
    "light": {"bg": "#ffffff", "fg": "#222222", "label": "浅色"},
    "sepia": {"bg": "#f4ecd8", "fg": "#433422", "label": "护眼米黄"},
    "dark": {"bg": "#1a1a1a", "fg": "#dddddd", "label": "深色"},
}

def normalize_reader_prefs(prefs=None) -> dict:
    """阅读偏好清洗（学 Firefox Reader/Brave Speedreader/Vivaldi）：
    主题/字号/行距/栏宽/字体族，全部钳制到安全范围。"""
    p = dict(prefs or {})
    def _num(key, default, lo, hi):
        try: v = float(p.get(key, default))
        except (TypeError, ValueError): v = default
        return max(lo, min(hi, v))
    return {
        "theme": p.get("theme") if p.get("theme") in READER_THEMES else "light",
        "font_size": int(_num("font_size", 18, 14, 28)),
        "line_height": round(_num("line_height", 1.8, 1.4, 2.2), 2),
        "width": int(_num("width", 720, 560, 960)),
        "font_family": "serif" if p.get("font_family") == "serif" else "sans",
    }

def extract_readable(html_text: str, prefs=None) -> dict:
    """阅读模式：抽标题+正文段落，生成干净页面。简易启发式，非 Readability 全量。
    v1.3：主题/字号/行距/栏宽/字体族偏好 + 大纲 + 预计阅读时长。"""
    parser = _ReaderParser()
    try:
        parser.feed(html_text or "")
    except Exception:
        pass
    title = " ".join(parser.title.split()) or "阅读模式"
    paras = parser.blocks
    pr = normalize_reader_prefs(prefs)
    theme = READER_THEMES[pr["theme"]]
    family = "Georgia,'Noto Serif SC',serif" if pr["font_family"] == "serif" \
        else "system-ui,'Noto Sans SC',sans-serif"
    body = "\n".join(
        f"<{tag}>{html_mod.escape(text)}</{tag}>" for tag, text in paras)
    chars = sum(len(t) for _, t in paras)
    minutes = max(1, -(-chars // 500)) if chars else 0
    page = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{html_mod.escape(title)}</title><style>"
        f"body{{max-width:{pr['width']}px;margin:40px auto;padding:0 20px;"
        f"font:{pr['font_size']}px/{pr['line_height']} {family};"
        f"color:{theme['fg']};background:{theme['bg']}}}"
        "h1{font-size:1.55em;line-height:1.4}"
        ".meta{opacity:.65;font-size:.8em}</style></head><body>"
        f"<h1>{html_mod.escape(title)}</h1>"
        f"<p class='meta'>约 {chars} 字 · 预计阅读 {minutes} 分钟</p>"
        f"{body}</body></html>")
    outline = [(int(tag[1]), text) for tag, text in paras
               if tag in ("h1", "h2", "h3")]
    return {"title": title, "paragraphs": [t for _, t in paras],
            "html": page, "chars": chars, "reading_minutes": minutes,
            "outline": outline, "prefs": pr}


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
    {"id": "hide_element", "title": "隐藏本站元素（手写选择器）", "hint": ""},
    {"id": "translate", "title": "翻译此页（公开翻译页）", "hint": ""},
    {"id": "screenshot", "title": "整页截图保存", "hint": "Ctrl+Shift+S"},
    {"id": "vertical_tabs", "title": "切换垂直/横向标签栏", "hint": ""},
    {"id": "sleep_tabs", "title": "休眠不活跃标签（省内存）", "hint": ""},
    {"id": "shield", "title": "Shields 站点防护面板", "hint": ""},
    {"id": "new_space", "title": "新建空间 Space", "hint": ""},
    {"id": "spaces", "title": "空间管理（切换/改名/删除）", "hint": ""},
    {"id": "split_right", "title": "分屏（左右）", "hint": "Ctrl+Shift+D"},
    {"id": "split_bottom", "title": "分屏（上下）", "hint": ""},
    {"id": "close_split", "title": "关闭分屏（恢复为标签）", "hint": ""},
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
            for kind, dom, sel in parsed:
                if kind == "cosmetic_exception":
                    blocker._add_cosmetic_exception(dom, sel)
                    stats["exception"] += 1
                else:
                    blocker._add_cosmetic(dom, sel)
            if any(k == "cosmetic" for k, _, _ in parsed):
                stats["cosmetic"] += max(
                    1, len(blocker.cosmetic) - before_cos)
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

# ================================================================ v1.2.0
# 学 Brave Shields（按站点面板/等级/计数）+ Firefox ETP（standard/strict、
# 站点例外）+ uBlock Origin（按域计数、allow/block 覆盖静态规则）；
# 学 Arc Spaces/Split View + Zen Spaces/分屏 + Vivaldi 平铺（左右/上下/比例/
# 关闭恢复）。只学优点自写，不学账号/Rewards/钱包/会员。

# ---------------------------------------------------------------- Shields
SHIELD_LEVELS = ("off", "standard", "strict")
SHIELD_LEVEL_LABELS = {"off": "关闭（放行）", "standard": "标准",
                       "strict": "严格"}
# 站点例外取值：allow=本站放行（Shields Down），standard/strict=本站固定等级
SHIELD_SITE_VALUES = ("allow", "standard", "strict")
SHIELD_SITE_LABELS = {"allow": "允许（本站放行）", "standard": "标准",
                      "strict": "严格"}

# 严格等级额外拦截：指纹识别/会话回放/社交嵌入跟踪等（标准等级不拦，
# 因为其中个别域名被正常站点当功能用，严格模式明确取舍、可能弄坏页面）。
STRICT_EXTRA_DOMAINS = [
    "fingerprintjs.com", "fingerprint.com", "fpjs.io", "fpcdn.io",
    "api.fpjs.io", "px-cloud.net", "perimeterx.net", "datadome.co",
    "seon.io", "ipqualityscore.com", "geoip-js.com", "ipapi.co",
    "platform.twitter.com", "platform.linkedin.com", "connect.ok.ru",
    "mc.yandex.com", "an.yandex.ru", "ads.yahoo.com", "analytics.yahoo.com",
    "sp.analytics.yahoo.com", "quantcast.com", "blueconic.net",
    "contentsquare.net", "smartlook.com", "logrocket.io", "logrocket.com",
    "sentry-cdn.com", "rs.fullstory.com", "edge.fullstory.com",
    "static.criteo.net", "sslwidget.criteo.com", "disqus.com",
    "disquscdn.com", "addthis.com", "sharethis.com", "s7.addthis.com",
]

# 诚实标注：指纹防护的真实范围（面板/README/CLI 共用，避免夸大）。
FINGERPRINT_HONEST_NOTE = (
    "指纹防护（有限）：发送 DNT/Sec-GPC 隐私信号头；页面加载完成后注入"
    "脚本，把 hardwareConcurrency/deviceMemory 归一化、给 Canvas 读出"
    "加微噪声、遮蔽 WebGL 显卡型号字符串。做不到：内核级随机化"
    "（Brave/Firefox 那种）、拦截页面早期脚本在注入前读取、字体/屏幕/"
    "时区等全部信号归一化——不能保证不被指纹识别。")


def shield_request_headers(level: str, fingerprint: bool,
                           is_third_party: bool,
                           page_url: str = "") -> dict:
    """拦截器要设置的请求头（纯函数，可单测；GUI 负责真正 setHttpHeader）。

    - 指纹防护开：DNT: 1 + Sec-GPC: 1（隐私信号，守规矩的站点会尊重，
      不守的没用——诚实说这只是信号）。
    - 严格等级 + 第三方请求：剥 Cookie 头（置空）、Referer 只留源站
      （scheme://host/）。取舍：跨站登录嵌入/评论框可能失效。
    等级 off 时什么都不改。"""
    if level == "off":
        return {}
    headers = {}
    if fingerprint:
        headers["DNT"] = "1"
        headers["Sec-GPC"] = "1"
    if level == "strict" and is_third_party:
        headers["Cookie"] = ""
        parts = urlparse(page_url or "")
        if parts.scheme and parts.netloc:
            headers["Referer"] = f"{parts.scheme}://{parts.netloc}/"
    return headers


def is_third_party(request_url: str, page_url: str) -> bool:
    """粗判第三方：注册域不同（取最后两段域名，co.uk 类会误判，诚实标注）。"""
    def reg(host):
        parts = [p for p in host.split(".") if p]
        return ".".join(parts[-2:]) if len(parts) >= 2 else host
    req, page = _host_of(request_url), _host_of(page_url)
    if not req or not page:
        return False
    return reg(req) != reg(page)


def fingerprint_script() -> str:
    """页面加载后注入的指纹归一化脚本（自写，学 Brave 随机化思路但弱得多：
    注入时机在 loadFinished，早期脚本可能已读走真实值——见诚实标注）。"""
    return (
        "(()=>{try{"
        "Object.defineProperty(navigator,'hardwareConcurrency',"
        "{get:()=>4});}catch(e){}"
        "try{Object.defineProperty(navigator,'deviceMemory',"
        "{get:()=>8});}catch(e){}"
        "try{const o=HTMLCanvasElement.prototype.toDataURL;"
        "HTMLCanvasElement.prototype.toDataURL=function(){try{"
        "const c=this.getContext('2d');if(c){const d=c.getImageData("
        "0,0,Math.min(8,this.width||1),Math.min(8,this.height||1));"
        "for(let i=0;i<d.data.length;i+=4){d.data[i]^=1;}"
        "c.putImageData(d,0,0);}}catch(e){}"
        "return o.apply(this,arguments);};}catch(e){}"
        "try{const gp=WebGLRenderingContext.prototype.getParameter;"
        "WebGLRenderingContext.prototype.getParameter=function(p){"
        "if(p===37445)return 'Generic GPU Vendor';"
        "if(p===37446)return 'Generic GPU Renderer';"
        "return gp.call(this,p);};}catch(e){}"
        "})()")


def load_shield_settings(store: Store, blocker: AdBlocker) -> dict:
    """从 Store 装载 Shields 设置到 blocker，兼容 v1.1 的 adblock/whitelist。
    返回生效设置 dict（GUI/CLI 共用）。"""
    level = store.get_setting("shield_level", None)
    if level not in SHIELD_LEVELS:
        level = "standard" if store.get_setting("adblock", True) else "off"
    exceptions = store.get_setting("shield_exceptions", None)
    if not isinstance(exceptions, dict):
        exceptions = {h: "allow"
                      for h in store.get_setting("whitelist", []) or []}
    fingerprint = bool(store.get_setting("shield_fingerprint", True))
    site_fp = store.get_setting("shield_site_fingerprint", {}) or {}
    blocker.set_level(level)
    blocker.set_site_exceptions(exceptions)
    blocker.fingerprint = fingerprint
    blocker.site_fingerprint = {
        str(h).lower(): bool(v) for h, v in site_fp.items() if str(h).strip()}
    blocker.set_whitelist(
        [h for h, v in blocker.site_exceptions.items() if v == "allow"])
    return {"level": level, "exceptions": dict(blocker.site_exceptions),
            "fingerprint": fingerprint,
            "site_fingerprint": dict(blocker.site_fingerprint)}


def save_shield_settings(store: Store, blocker: AdBlocker):
    store.set_setting("shield_level", blocker.level)
    store.set_setting("shield_exceptions", dict(blocker.site_exceptions))
    store.set_setting("shield_fingerprint", bool(blocker.fingerprint))
    store.set_setting("shield_site_fingerprint",
                      dict(blocker.site_fingerprint))
    # 同步旧键，老版本/旧逻辑读到一致状态
    store.set_setting("adblock", blocker.level != "off")
    store.set_setting("whitelist", sorted(
        h for h, v in blocker.site_exceptions.items() if v == "allow"))


def set_site_exception(blocker: AdBlocker, host: str, value):
    """value: allow/standard/strict，或 None/'default' 清除例外。"""
    host = (host or "").strip().lower().lstrip(".")
    if not host:
        raise ValueError("host 不能为空")
    if value in (None, "", "default"):
        blocker.site_exceptions.pop(host, None)
    elif value in SHIELD_SITE_VALUES:
        blocker.site_exceptions[host] = value
    else:
        raise ValueError(f"未知站点例外: {value}")
    blocker.set_whitelist(
        [h for h, v in blocker.site_exceptions.items() if v == "allow"])


# ---------------------------------------------------------------- Spaces
# 学 Arc/Zen：每空间独立标签集 + 颜色/图标标记，切换只显示该空间标签。
# 诚实边界：空间只隔离标签集，不隔离 Cookie/登录态（Arc/Zen 靠 profile/
# container，我们共用一个 Qt profile，同一站点在各空间登录态相同）。
SPACE_COLORS = {"蓝": "#4a90d9", "绿": "#3aa655", "橙": "#e08a2e",
                "紫": "#8b5cf6", "粉": "#ec6aa5", "红": "#d94a4a",
                "青": "#2aa5a0", "灰": "#8a8a8a"}
SPACE_ICONS = ["🐶", "💼", "📚", "🎮", "🛒", "🎬", "💻", "🌱", "⭐", "🏠"]
DEFAULT_SPACE_ID = "default"


def normalize_space_name(name) -> str:
    return " ".join(str(name or "").split())[:20]


class SpaceManager:
    """空间数据模型（纯逻辑，可单测）：建/删/改名/切换/颜色图标/标签集。

    spaces: [{id,name,color,icon,tabs:[{url,title,pinned,group}],active}]
    至少保留一个空间；名字唯一（便于 CLI 按名操作）。"""

    def __init__(self, spaces=None, current_id=None):
        self.spaces = [self._clean(s) for s in (spaces or []) if s]
        if not self.spaces:
            self.spaces = [self._clean(
                {"id": DEFAULT_SPACE_ID, "name": "默认", "color": "蓝",
                 "icon": "🐶", "tabs": []})]
        ids = [s["id"] for s in self.spaces]
        self.current_id = current_id if current_id in ids else ids[0]

    @staticmethod
    def _clean(s: dict) -> dict:
        color = s.get("color") if s.get("color") in SPACE_COLORS else "蓝"
        icon = str(s.get("icon") or "🐶")[:4]
        tabs = [{"url": t.get("url", ""), "title": t.get("title", ""),
                 "pinned": bool(t.get("pinned")),
                 "group": normalize_group(t.get("group", ""))}
                for t in (s.get("tabs") or []) if t.get("url")]
        return {"id": str(s.get("id") or DEFAULT_SPACE_ID),
                "name": normalize_space_name(s.get("name")) or "空间",
                "color": color, "icon": icon, "tabs": tabs,
                "active": int(s.get("active") or 0)}

    # 查询
    def list_spaces(self):
        return [dict(s, tabs=list(s["tabs"])) for s in self.spaces]

    def get(self, space_id):
        for s in self.spaces:
            if s["id"] == space_id:
                return s
        return None

    def find_by_name(self, name):
        name = normalize_space_name(name)
        for s in self.spaces:
            if s["name"] == name:
                return s
        return None

    def current(self):
        return self.get(self.current_id) or self.spaces[0]

    def _check_name(self, name, exclude_id=None):
        name = normalize_space_name(name)
        if not name:
            raise ValueError("空间名不能为空")
        for s in self.spaces:
            if s["name"] == name and s["id"] != exclude_id:
                raise ValueError(f"已有同名空间: {name}")
        return name

    # CRUD
    def create(self, name, color="蓝", icon="🐶") -> dict:
        name = self._check_name(name)
        base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "space"
        sid, n = base, 2
        while self.get(sid):
            sid = f"{base}-{n}"
            n += 1
        space = self._clean({"id": sid, "name": name, "color": color,
                             "icon": icon, "tabs": []})
        self.spaces.append(space)
        return space

    def rename(self, space_id, name) -> dict:
        space = self.get(space_id)
        if space is None:
            raise ValueError(f"空间不存在: {space_id}")
        space["name"] = self._check_name(name, exclude_id=space_id)
        return space

    def set_style(self, space_id, color=None, icon=None) -> dict:
        space = self.get(space_id)
        if space is None:
            raise ValueError(f"空间不存在: {space_id}")
        if color is not None:
            if color not in SPACE_COLORS:
                raise ValueError(f"未知颜色: {color}（可选 {'/'.join(SPACE_COLORS)}）")
            space["color"] = color
        if icon is not None:
            space["icon"] = str(icon)[:4] or "🐶"
        return space

    def delete(self, space_id) -> dict:
        if len(self.spaces) <= 1:
            raise ValueError("至少保留一个空间，不能删最后一个")
        space = self.get(space_id)
        if space is None:
            raise ValueError(f"空间不存在: {space_id}")
        self.spaces = [s for s in self.spaces if s["id"] != space_id]
        if self.current_id == space_id:
            self.current_id = self.spaces[0]["id"]
        return space

    def switch(self, space_id) -> dict:
        space = self.get(space_id)
        if space is None:
            raise ValueError(f"空间不存在: {space_id}")
        self.current_id = space_id
        return space

    # 标签集
    def set_tabs(self, space_id, tabs, active=None):
        space = self.get(space_id)
        if space is None:
            raise ValueError(f"空间不存在: {space_id}")
        space["tabs"] = self._clean({"tabs": tabs})["tabs"]
        if active is not None:
            space["active"] = max(0, min(int(active),
                                         max(0, len(space["tabs"]) - 1)))

    def move_tab(self, from_id, to_id, index) -> dict:
        src, dst = self.get(from_id), self.get(to_id)
        if src is None or dst is None:
            raise ValueError("空间不存在")
        if not (0 <= index < len(src["tabs"])):
            raise ValueError("标签下标越界")
        tab = src["tabs"].pop(index)
        dst["tabs"].append(tab)
        return tab

    # 持久化
    def to_dict(self) -> dict:
        return {"spaces": self.list_spaces(), "current_id": self.current_id}

    @classmethod
    def from_dict(cls, data) -> "SpaceManager":
        if not isinstance(data, dict):
            return cls()
        return cls(data.get("spaces"), data.get("current_id"))


def load_spaces(store: Store) -> SpaceManager:
    """装载空间；无空间记录时用旧会话标签建默认空间（v1.1 兼容）。"""
    data = store.get_setting("spaces", None)
    if isinstance(data, dict) and data.get("spaces"):
        return SpaceManager.from_dict(data)
    mgr = SpaceManager()
    session = [t for t in store.load_session() if t.get("url")]
    if session:
        mgr.set_tabs(DEFAULT_SPACE_ID, session)
    return mgr


def save_spaces(store: Store, mgr: SpaceManager):
    store.set_setting("spaces", mgr.to_dict())
    store.set_setting("current_space", mgr.current_id)


# ---------------------------------------------------------------- 分屏
# 学 Arc Split View / Zen 分屏 / Vivaldi 平铺 / Edge 两页分屏：
# 本版做两窗格（左右 horizontal / 上下 vertical）+ 比例 + 关闭恢复为标签。
# 诚实边界：副窗格是独立视图加载同一/另一网址，不与原标签共享滚动/表单
# 状态；地址栏只控制主窗格；不支持三窗格以上/网格（Vivaldi/Zen 能）。
SPLIT_ORIENTATIONS = ("horizontal", "vertical")
SPLIT_LABELS = {"horizontal": "左右分屏", "vertical": "上下分屏"}


def clamp_ratio(ratio) -> float:
    try:
        ratio = float(ratio)
    except (TypeError, ValueError):
        ratio = 0.5
    return max(0.2, min(0.8, ratio))


def make_split(orientation="horizontal", primary_url="",
               secondary_url="", ratio=0.5) -> dict:
    if orientation not in SPLIT_ORIENTATIONS:
        raise ValueError(f"未知分屏方向: {orientation}")
    return {"orientation": orientation, "primary_url": primary_url or "",
            "secondary_url": secondary_url or "",
            "ratio": clamp_ratio(ratio), "open": True}


def split_set_ratio(layout: dict, ratio) -> dict:
    layout = dict(layout or {})
    layout["ratio"] = clamp_ratio(ratio)
    return layout


def split_swap(layout: dict) -> dict:
    layout = dict(layout or {})
    layout["primary_url"], layout["secondary_url"] = (
        layout.get("secondary_url", ""), layout.get("primary_url", ""))
    layout["ratio"] = clamp_ratio(1.0 - clamp_ratio(layout.get("ratio", 0.5)))
    return layout


def split_close(layout: dict) -> dict:
    """关闭分屏：返回要恢复为普通标签的网址（副窗格页不丢，学 Edge 分离）。"""
    layout = dict(layout or {})
    restore = [u for u in [layout.get("secondary_url", "")] if u]
    return {"layout": {**layout, "open": False}, "restore_urls": restore}


def split_sizes(total: int, ratio) -> tuple:
    """总宽/高按比例分两窗格（最小各留 120px，空间不够时平分）。"""
    total = max(0, int(total or 0))
    if total < 240:
        half = total // 2
        return (half, total - half)
    first = int(total * clamp_ratio(ratio))
    first = max(120, min(total - 120, first))
    return (first, total - first)


def normalize_split(data) -> dict:
    if not isinstance(data, dict) or not data.get("open"):
        return {"orientation": "horizontal", "primary_url": "",
                "secondary_url": "", "ratio": 0.5, "open": False}
    layout = make_split(
        data.get("orientation", "horizontal"),
        data.get("primary_url", ""), data.get("secondary_url", ""),
        data.get("ratio", 0.5))
    return layout


# ================================================================ v1.3.0
# 学 Firefox Reader/Brave Speedreader/Vivaldi（阅读偏好）、uBlock Origin
# 元素拾取器（手动隐藏规则）、EasyList #@# 例外、订阅 Expires 到期更新。
# 只学优点自写，不学账号/会员/广告；scriptlet 仍不支持并诚实统计。

def validate_selector(selector: str) -> str:
    """校验用户手写/拾取的 CSS 选择器：拒绝能逃出样式注入的字符。"""
    sel = " ".join(str(selector or "").split())
    if not sel or len(sel) > 300:
        raise ValueError("选择器不能为空且不超过 300 字符")
    if any(c in sel for c in "{};<>\"'`") or "url(" in sel.lower() \
            or "expression(" in sel.lower():
        raise ValueError("选择器含不安全字符，已拒绝")
    return sel

def _css_escape_ident(value: str) -> str:
    out = []
    for i, ch in enumerate(str(value)):
        if ch.isalnum() or ch in "-_" or ord(ch) > 127:
            out.append(("\\" + ch) if i == 0 and ch.isdigit() else ch)
        else:
            out.append("\\" + ch)
    return "".join(out)

def build_selector(tag="", element_id="", classes=None) -> str:
    """由元素描述生成隐藏选择器（拾取器核心逻辑，学 uBO element picker）：
    有 id 用 #id，否则 tag.class.class（最多 3 个类）。"""
    if element_id:
        return "#" + _css_escape_ident(str(element_id).strip())
    cls = [_css_escape_ident(c) for c in (classes or []) if str(c).strip()][:3]
    tag = re.sub(r"[^a-zA-Z0-9-]", "", str(tag or "")).lower()
    if not tag and not cls:
        raise ValueError("元素没有 id/标签/类，无法生成选择器")
    return tag + "".join("." + c for c in cls)

def make_hide_rule(host: str, selector: str) -> str:
    """生成站点元素隐藏规则 host##selector（host 空=通用规则）。"""
    sel = validate_selector(selector)
    host = (host or "").strip().lower().lstrip(".")
    if host and not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
        raise ValueError(f"域名不合法: {host}")
    return f"{host}##{sel}" if host else f"##{sel}"

def _custom_rules_path(data_dir) -> Path:
    return Path(data_dir) / "custom-rules.txt"

def list_custom_rules(data_dir) -> list:
    path = _custom_rules_path(data_dir)
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(
        encoding="utf-8", errors="ignore").splitlines()
        if ln.strip() and not ln.strip().startswith(("!", "#")) or "##" in ln]

def add_custom_rule(data_dir, rule: str) -> bool:
    """把规则追加进 custom-rules.txt（去重）；返回是否新增。"""
    rule = (rule or "").strip()
    if not rule or _parse_rule(rule) is None:
        raise ValueError(f"规则不合法或不支持: {rule}")
    if rule in list_custom_rules(data_dir):
        return False
    path = _custom_rules_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(rule + "\n")
    return True

def remove_custom_rule(data_dir, rule: str) -> bool:
    path = _custom_rules_path(data_dir)
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    kept = [ln for ln in lines if ln.strip() != (rule or "").strip()]
    if len(kept) == len(lines):
        return False
    path.write_text("\n".join(kept) + ("\n" if kept else ""),
                    encoding="utf-8")
    return True

def parse_expires_hours(text: str, default=24.0) -> float:
    """解析订阅头 Expires（如 '4 days'/'12 hours'）为更新间隔小时。"""
    meta = parse_subscription_meta(text)
    raw = meta.get("expires", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(day|hour|小时|天)", raw, re.I)
    if not m:
        return float(default)
    v = float(m.group(1))
    return v * 24 if m.group(2).lower() in ("day", "天") else v

def subscription_update_due(last_ts, now=None, interval_hours=24.0) -> bool:
    """订阅是否到期该更新：从未更新=到期；interval<=0=关闭自动更新。"""
    if interval_hours is None or float(interval_hours) <= 0:
        return False
    if not last_ts:
        return True
    now = time.time() if now is None else float(now)
    return now - float(last_ts) >= float(interval_hours) * 3600
