"""小狗浏览器 GUI（PySide6 + Qt WebEngine）。

诚实说明：渲染内核是 Qt WebEngine（Chromium 系），不是自研内核；
界面、标签、拦截、书签/历史/下载、阅读模式等是自有实现。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .core import (DEFAULT_ENGINE, HOME_URL, KNOWN_SUBSCRIPTIONS,
                   PASSWORD_HINT, PERMISSION_KINDS, PERMISSION_LABELS,
                   SEARCH_ENGINES, AdBlocker, Store, __version__,
                   cache_subscription, extract_readable,
                   fetch_subscription, format_download_notification,
                   format_sleep_hint, has_password_field,
                   load_cached_subscriptions, normalize_group,
                   pick_sleep_candidates, plan_screenshot, resolve_input,
                   screenshot_filename, search_palette, strip_tracking_params,
                   subscription_stats, tab_display_title,
                   translate_page_url, unique_download_path)

try:
    from PySide6.QtCore import Qt, QTimer, QUrl, Signal
    from PySide6.QtGui import QAction, QKeySequence, QShortcut
    from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile,
                                         QWebEngineUrlRequestInfo,
                                         QWebEngineUrlRequestInterceptor)
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox,
                                   QCompleter, QDialog, QFileDialog,
                                   QHBoxLayout, QInputDialog, QLabel,
                                   QLineEdit, QListWidget, QMainWindow, QTabBar,
                                   QMenu, QMessageBox, QPushButton,
                                   QTabWidget, QTextEdit, QToolBar,
                                   QSystemTrayIcon, QVBoxLayout, QWidget)
    HAS_QT = True
except Exception as exc:  # 无 PySide6 / 缺 libEGL 等
    HAS_QT = False
    QT_ERROR = exc

HOME_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8">
<title>小狗浏览器</title><style>
body{font-family:system-ui,sans-serif;text-align:center;margin-top:12vh;
background:#fff;color:#222} @media(prefers-color-scheme:dark){
body{background:#1a1a1a;color:#eee}}
h1{font-size:42px} p{color:#888} .links a{margin:0 10px;color:#4a90d9;
text-decoration:none;font-size:17px}</style></head><body>
<h1>🐶 小狗浏览器</h1><p>干净无广告 · 广告跟踪拦截默认开 · 密码不存明文</p>
<p class="links">
<a href="http://127.0.0.1:8765/">小狗搜索</a>
<a href="https://www.bing.com/">Bing</a>
<a href="https://github.com/">GitHub</a>
<a href="https://www.bilibili.com/">哔哩哔哩</a>
<a href="https://www.zhihu.com/">知乎</a></p>
<p>Ctrl+T 新标签 · Ctrl+K 命令面板 · Ctrl+Shift+N 无痕 · Ctrl+D 书签</p>
</body></html>"""

DARK_QSS = """
QMainWindow,QWidget{background:#232323;color:#e8e8e8}
QLineEdit,QListWidget,QTextEdit,QComboBox{background:#333;color:#eee;
border:1px solid #555;border-radius:6px;padding:4px}
QPushButton{background:#3a3a3a;color:#eee;border:1px solid #555;
border-radius:6px;padding:4px 10px} QPushButton:hover{background:#4a4a4a}
QTabBar::tab{background:#2c2c2c;color:#ccc;padding:6px 14px}
QTabBar::tab:selected{background:#3d3d3d;color:#fff}
QToolBar{background:#2a2a2a;border:none}
QLineEdit:focus{border:2px solid #4a90d9}
QTabBar::tab:selected{border-bottom:3px solid #4a90d9}
QStatusBar{background:#2a2a2a;color:#ffd479;font-weight:bold}
"""

LIGHT_QSS = """
QLineEdit,QListWidget,QTextEdit,QComboBox{border:1px solid #bbb;
border-radius:6px;padding:4px}
QPushButton{border:1px solid #bbb;border-radius:6px;padding:4px 10px}
QLineEdit:focus{border:2px solid #2b6cb0}
QTabBar::tab:selected{border-bottom:3px solid #2b6cb0;font-weight:bold}
QStatusBar{color:#8a5a00;font-weight:bold}
"""



if HAS_QT:
    class Interceptor(QWebEngineUrlRequestInterceptor):
        """网络层拦截：子资源走规则引擎，主框架永不拦。"""

        def __init__(self, blocker: AdBlocker, page_url_getter):
            super().__init__()
            self.blocker = blocker
            self.page_url_getter = page_url_getter

        def interceptRequest(self, info):
            try:
                url = info.requestUrl().toString()
                is_main = info.resourceType() == \
                    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame
                if self.blocker.should_block(
                        url, self.page_url_getter(), is_main_frame=is_main):
                    info.block(True)
            except Exception:
                pass

    class BrowserWindow(QMainWindow):
        _sub_done = Signal(str)
        def __init__(self, store: Store, private: bool = False,
                     start_urls=None):
            super().__init__()
            self.store = store
            self.private = private
            self.setWindowTitle("小狗浏览器" + ("（无痕）" if private else ""))
            self.resize(1280, 820)
            self.engine = store.get_setting("engine", DEFAULT_ENGINE)
            self.blocker = AdBlocker()
            self.blocker.enabled = bool(
                store.get_setting("adblock", True))
            self.blocker.set_whitelist(
                store.get_setting("whitelist", []))
            for rule in store.get_setting("custom_rules", []):
                self.blocker.add_rule(rule)
            rules_file = store.dir / "custom-rules.txt"
            if rules_file.exists():
                self.blocker.load_rules_file(rules_file)
            self._sub_stats = load_cached_subscriptions(
                self.blocker, store.dir)
            self._sub_done.connect(self._on_subscriptions_done)
            self.closed_tabs = []      # [{url,title,pinned,group}]
            self.pinned = set()        # id(view)
            self.groups = {}           # id(view) -> 分组名
            self.sleeping = {}         # id(view) -> 原 URL
            self.last_active = {}      # id(view) -> 时间戳
            self._tray = None
            try:
                if QSystemTrayIcon.isSystemTrayAvailable():
                    self._tray = QSystemTrayIcon(self)
                    self._tray.setToolTip("小狗浏览器")
                    self._tray.show()
            except Exception:
                self._tray = None
            self._dl_ids = {}          # id(download) -> store id

            if private:
                self.profile = QWebEngineProfile(self)  # off-the-record
            else:
                self.profile = QWebEngineProfile(
                    "puppy-browser", self)
                self.profile.setPersistentStoragePath(
                    str(store.dir / "webengine"))
                self.profile.setCachePath(str(store.dir / "cache"))
            self.profile.setUrlRequestInterceptor(Interceptor(
                self.blocker, self._current_url))
            self.profile.downloadRequested.connect(self._on_download)

            self.tabs = QTabWidget()
            self.tabs.setTabsClosable(True)
            self.tabs.setMovable(True)
            self.tabs.setDocumentMode(True)
            self.tabs.tabCloseRequested.connect(self.close_tab)
            self.tabs.currentChanged.connect(self._on_tab_changed)
            self.tabs.tabBar().setContextMenuPolicy(
                Qt.ContextMenuPolicy.CustomContextMenu)
            self.tabs.tabBar().customContextMenuRequested.connect(
                self._tab_menu)
            self.setCentralWidget(self.tabs)
            self._apply_tab_position()
            self._sleep_timer = QTimer(self)
            self._sleep_timer.timeout.connect(
                lambda: self.sleep_inactive(auto=True))
            self._sleep_timer.start(60_000)
            self._build_toolbar()
            self._build_shortcuts()
            self._apply_theme(store.get_setting("theme", "system"))

            urls = start_urls or []
            if not urls and not private and \
                    store.get_setting("restore_session", True):
                session = [t for t in store.load_session() if t.get("url")]
                urls = [t["url"] for t in session]
                self._restore_pinned = {
                    t["url"] for t in session if t.get("pinned")}
                self._restore_groups = {
                    t["url"]: t.get("group", "") for t in session}
            else:
                self._restore_pinned = set()
                self._restore_groups = {}
            if not urls:
                urls = [HOME_URL]
            for u in urls:
                self.new_tab(u, pinned=u in self._restore_pinned,
                             group=self._restore_groups.get(u, ""))
            self.statusBar().showMessage(
                "无痕模式：不记历史、不存会话" if private else "就绪")

        # ------------------------------------------------ 工具栏
        def _build_toolbar(self):
            bar = QToolBar()
            bar.setMovable(False)
            self.addToolBar(bar)
            self.btn_back = QPushButton("◀")
            self.btn_fwd = QPushButton("▶")
            self.btn_reload = QPushButton("⟳")
            self.btn_home = QPushButton("⌂")
            for b, tip, fn in (
                    (self.btn_back, "后退", lambda: self._view() and
                     self._view().back()),
                    (self.btn_fwd, "前进", lambda: self._view() and
                     self._view().forward()),
                    (self.btn_reload, "刷新", lambda: self._view() and
                     self._view().reload()),
                    (self.btn_home, "主页",
                     lambda: self.navigate(HOME_URL))):
                b.setToolTip(tip)
                b.clicked.connect(fn)
                bar.addWidget(b)
            self.address = QLineEdit()
            self.address.setPlaceholderText(
                "输入网址或搜索（默认小狗搜索）")
            self.address.setMinimumHeight(32)
            self.address.returnPressed.connect(
                lambda: self.navigate(self.address.text()))
            self.address.textEdited.connect(self._update_suggestions)
            bar.addWidget(self.address)
            self.btn_star = QPushButton("☆")
            self.btn_star.setToolTip("收藏/取消收藏 (Ctrl+D)")
            self.btn_star.clicked.connect(self.toggle_bookmark)
            bar.addWidget(self.btn_star)
            self.btn_shield = QPushButton("🛡 0")
            self.btn_shield.setToolTip("广告/跟踪拦截")
            self.btn_shield.clicked.connect(self.shield_dialog)
            bar.addWidget(self.btn_shield)
            self.btn_reader = QPushButton("📖")
            self.btn_reader.setToolTip("阅读模式")
            self.btn_reader.clicked.connect(self.reader_mode)
            bar.addWidget(self.btn_reader)
            for label, tip, fn in (
                    ("⌘", "命令面板：搜标签/书签/命令 (Ctrl+K)",
                     self.command_palette),
                    ("🌐", "翻译此页（打开公开翻译页，网址会发给翻译服务）",
                     self.translate_page),
                    ("📷", "整页截图保存 (Ctrl+Shift+S)", self.screenshot)):
                b = QPushButton(label)
                b.setToolTip(tip)
                b.clicked.connect(fn)
                bar.addWidget(b)
            menu_btn = QPushButton("☰")
            menu = QMenu(self)
            for label, fn in (
                    ("新建标签 Ctrl+T", lambda: self.new_tab()),
                    ("无痕窗口 Ctrl+Shift+N", self.open_private),
                    ("恢复关闭的标签 Ctrl+Shift+T", self.restore_closed),
                    ("书签 Ctrl+Shift+O", self.bookmarks_dialog),
                    ("历史 Ctrl+H", self.history_dialog),
                    ("下载 Ctrl+J", self.downloads_dialog),
                    ("命令面板 Ctrl+K", self.command_palette),
                    ("翻译此页", self.translate_page),
                    ("整页截图 Ctrl+Shift+S", self.screenshot),
                    ("垂直/横向标签栏", self.toggle_vertical),
                    ("休眠不活跃标签", lambda: self.sleep_inactive()),
                    ("站点权限管理", self.permissions_dialog),
                    ("查找 Ctrl+F", self.find_dialog),
                    ("深/浅色切换", self.toggle_theme),
                    ("设置", self.settings_dialog),
                    ("关于/短板说明", self.about_dialog)):
                act = QAction(label, self)
                act.triggered.connect(fn)
                menu.addAction(act)
            menu_btn.setMenu(menu)
            bar.addWidget(menu_btn)
            self._completer = QCompleter([], self)
            self._completer.setCaseSensitivity(
                Qt.CaseSensitivity.CaseInsensitive)
            self.address.setCompleter(self._completer)

        def _build_shortcuts(self):
            def sc(keys, fn):
                QShortcut(QKeySequence(keys), self, activated=fn)
            sc("Ctrl+T", lambda: self.new_tab())
            sc("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex()))
            sc("Ctrl+Shift+T", self.restore_closed)
            sc("Ctrl+Shift+N", self.open_private)
            sc("Ctrl+L", lambda: (self.address.setFocus(),
                                  self.address.selectAll()))
            sc("Ctrl+R", lambda: self._view() and self._view().reload())
            sc("Ctrl+D", self.toggle_bookmark)
            sc("Ctrl+H", self.history_dialog)
            sc("Ctrl+J", self.downloads_dialog)
            sc("Ctrl+Shift+O", self.bookmarks_dialog)
            sc("Ctrl+F", self.find_dialog)
            sc("Ctrl+K", self.command_palette)
            sc("Ctrl+Shift+S", self.screenshot)
            sc("Ctrl+=", lambda: self._zoom(0.1))
            sc("Ctrl+-", lambda: self._zoom(-0.1))
            sc("Ctrl+0", lambda: self._view() and
               self._view().setZoomFactor(1.0))
            sc("F11", lambda: self.setWindowState(
                self.windowState() ^ Qt.WindowState.WindowFullScreen))
            for i in range(1, 10):
                sc(f"Ctrl+{i}", lambda i=i: self.tabs.setCurrentIndex(
                    min(i - 1, self.tabs.count() - 1)))

        # ------------------------------------------------ 标签
        def _view(self):
            w = self.tabs.currentWidget()
            return w if isinstance(w, QWebEngineView) else None

        def _current_url(self):
            v = self._view()
            return v.url().toString() if v else ""

        def new_tab(self, url=HOME_URL, pinned=False, background=False,
                    group=""):
            view = QWebEngineView()
            page = QWebEnginePage(self.profile, view)
            view.setPage(page)
            idx = self.tabs.addTab(view, "新标签")
            import time as _time
            self.last_active[id(view)] = _time.time()
            if normalize_group(group):
                self.groups[id(view)] = normalize_group(group)
            try:
                page.featurePermissionRequested.connect(
                    lambda u, f, v=view: self._on_permission(v, u, f))
            except Exception:
                pass
            if pinned:
                self.pinned.add(id(view))
                self.tabs.tabBar().setTabButton(
                    idx, QTabBar.ButtonPosition.RightSide, None)
            view.titleChanged.connect(
                lambda t, v=view: self._set_tab_title(v, t))
            view.urlChanged.connect(
                lambda u, v=view: self._on_url_changed(v, u))
            view.loadFinished.connect(
                lambda ok, v=view: self._on_load_finished(v, ok))
            page.newWindowRequested.connect(
                lambda req: self.new_tab(req.requestedUrl().toString()))
            self._load(view, url)
            if not background:
                self.tabs.setCurrentIndex(idx)
            return view

        def _load(self, view, url):
            if url in (HOME_URL, "about:home", ""):
                view.setHtml(HOME_HTML, QUrl("about:puppy-home"))
            else:
                view.load(QUrl(strip_tracking_params(url)))

        def navigate(self, text):
            url = resolve_input(text, self.engine)
            v = self._view() or self.new_tab()
            self._load(v, url)

        def close_tab(self, idx):
            if idx < 0 or self.tabs.count() == 0:
                return
            view = self.tabs.widget(idx)
            if id(view) in self.pinned:
                self.statusBar().showMessage("固定标签不能直接关，先取消固定")
                return
            if not self.private:
                self.closed_tabs.append({
                    "url": self.sleeping.get(id(view),
                                             view.url().toString()),
                    "title": view.title(), "pinned": False,
                    "group": self.groups.get(id(view), "")})
            self.groups.pop(id(view), None)
            self.sleeping.pop(id(view), None)
            self.last_active.pop(id(view), None)
            self.tabs.removeTab(idx)
            view.deleteLater()
            if self.tabs.count() == 0:
                self.new_tab()

        def restore_closed(self):
            if not self.closed_tabs:
                self.statusBar().showMessage("没有可恢复的标签")
                return
            t = self.closed_tabs.pop()
            self.new_tab(t["url"], pinned=t.get("pinned", False),
                         group=t.get("group", ""))

        def _tab_menu(self, pos):
            idx = self.tabs.tabBar().tabAt(pos)
            if idx < 0:
                return
            view = self.tabs.widget(idx)
            menu = QMenu(self)
            is_pinned = id(view) in self.pinned
            act = menu.addAction("取消固定" if is_pinned else "固定标签")
            act.triggered.connect(lambda: self._toggle_pin(idx))
            menu.addAction("设置分组…").triggered.connect(
                lambda: self._set_group(idx))
            if id(view) in self.sleeping:
                menu.addAction("唤醒标签").triggered.connect(
                    lambda: self._wake(view))
            else:
                menu.addAction("休眠此标签（省内存）").triggered.connect(
                    lambda: self.sleep_tab(idx))
            menu.addAction("复制网址").triggered.connect(
                lambda: QApplication.clipboard().setText(
                    view.url().toString()))
            menu.addAction("关闭标签").triggered.connect(
                lambda: self.close_tab(idx))
            menu.exec(self.tabs.tabBar().mapToGlobal(pos))

        def _toggle_pin(self, idx):
            view = self.tabs.widget(idx)
            if id(view) in self.pinned:
                self.pinned.discard(id(view))
            else:
                self.pinned.add(id(view))
            self._set_tab_title(view, view.title())

        def _set_tab_title(self, view, title):
            idx = self.tabs.indexOf(view)
            if idx >= 0:
                self.tabs.setTabText(idx, tab_display_title(
                    title, id(view) in self.pinned,
                    self.groups.get(id(view), ""),
                    id(view) in self.sleeping))
                self.tabs.setTabToolTip(
                    idx, (title or "") + "\n" + view.url().toString())

        def _set_group(self, idx):
            view = self.tabs.widget(idx)
            name, ok = QInputDialog.getText(
                self, "标签分组", "分组名（留空=取消分组，如 工作/学习）：",
                text=self.groups.get(id(view), ""))
            if not ok:
                return
            name = normalize_group(name)
            if name:
                self.groups[id(view)] = name
            else:
                self.groups.pop(id(view), None)
            self._set_tab_title(view, view.title())
            self.statusBar().showMessage(
                f"已归入分组「{name}」" if name else "已取消分组")

        def _apply_tab_position(self):
            vertical = bool(self.store.get_setting("vertical_tabs", False))
            self.tabs.setTabPosition(
                QTabWidget.TabPosition.West if vertical
                else QTabWidget.TabPosition.North)
            self.tabs.tabBar().setMinimumWidth(190 if vertical else 0)

        def toggle_vertical(self):
            cur = bool(self.store.get_setting("vertical_tabs", False))
            self.store.set_setting("vertical_tabs", not cur)
            self._apply_tab_position()
            self.statusBar().showMessage(
                "垂直标签栏（学 Arc/Zen）" if not cur else "横向标签栏")

        def _on_tab_changed(self, idx):
            v = self._view()
            if v:
                import time as _time
                self.last_active[id(v)] = _time.time()
                if id(v) in self.sleeping:
                    self._wake(v)
                self.address.setText(
                    "" if v.url().toString().startswith("about:")
                    else v.url().toString())
                self._refresh_star()

        def _on_url_changed(self, view, url):
            if view is self._view():
                s = url.toString()
                self.address.setText("" if s.startswith("about:") else s)
                self._refresh_star()

        def _on_load_finished(self, view, ok):
            url = view.url().toString()
            if ok and not self.private and not url.startswith("about:"):
                self.store.add_history(url, view.title())
            self.btn_shield.setText(f"🛡 {self.blocker.blocked_count}")
            # 元素隐藏 CSS 注入
            css = self.blocker.cosmetic_css(url) \
                if self.blocker.enabled else ""
            if css:
                view.page().runJavaScript(
                    "(()=>{const s=document.createElement('style');"
                    f"s.textContent={css!r};"
                    "document.head&&document.head.appendChild(s)})()")
            # 密码字段只提醒，不保存
            if ok and url.startswith(("http://", "https://")):
                view.page().runJavaScript(
                    "!!document.querySelector('input[type=password]')",
                    lambda found: found and self.statusBar().showMessage(
                        PASSWORD_HINT, 8000))

        def _refresh_star(self):
            url = self._current_url()
            self.btn_star.setText(
                "★" if url and self.store.is_bookmarked(url) else "☆")

        def _update_suggestions(self, text):
            if self.private or len(text) < 1:
                return
            from PySide6.QtCore import QStringListModel
            items = [s["url"] for s in self.store.suggestions(text)]
            self._completer.setModel(QStringListModel(items, self))

        def _zoom(self, delta):
            v = self._view()
            if v:
                v.setZoomFactor(max(0.25, min(5.0,
                                              v.zoomFactor() + delta)))

        # ------------------------------------------------ 功能
        def toggle_bookmark(self):
            v = self._view()
            if not v:
                return
            url = v.url().toString()
            if not url or url.startswith("about:"):
                return
            if self.store.is_bookmarked(url):
                self.store.remove_bookmark(url)
                self.statusBar().showMessage("已取消收藏")
            else:
                self.store.add_bookmark(url, v.title())
                self.statusBar().showMessage("已收藏")
            self._refresh_star()

        def open_private(self):
            win = BrowserWindow(self.store, private=True)
            win.show()
            # 保持引用防回收
            if not hasattr(self, "_children"):
                self._children = []
            self._children.append(win)

        def reader_mode(self):
            v = self._view()
            if not v:
                return

            def done(html_text):
                result = extract_readable(html_text or "")
                if result["chars"] < 100:
                    QMessageBox.information(
                        self, "阅读模式",
                        "没抽到足够正文（页面可能靠脚本渲染）。")
                    return
                tab = self.new_tab()
                tab.setHtml(result["html"], v.url())
            v.page().toHtml(done)

        def find_dialog(self):
            text, ok = QInputDialog.getText(self, "查找", "在页面中查找：")
            if ok and text and self._view():
                self._view().findText(text)

        def shield_dialog(self):
            host = ""
            try:
                from urllib.parse import urlparse
                host = urlparse(self._current_url()).hostname or ""
            except Exception:
                pass
            dlg = QDialog(self)
            dlg.setWindowTitle("广告/跟踪拦截")
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel(
                f"已拦截 {self.blocker.blocked_count} 个请求\n"
                f"当前站点：{host or '—'}\n"
                "规则：内置精选清单 + 自定义（ABP 子集，"
                "弱于完整 uBlock Origin）"))
            chk = QCheckBox("启用拦截")
            chk.setChecked(self.blocker.enabled)
            lay.addWidget(chk)
            chk_site = QCheckBox(f"本站放行（{host}）")
            chk_site.setChecked(
                bool(host) and self.blocker.is_whitelisted(host))
            chk_site.setEnabled(bool(host))
            lay.addWidget(chk_site)
            sub_info = "；".join(
                f"{k}: {v['network'] + v['exception']} 条"
                for k, v in getattr(self, "_sub_stats", {}).items())
            lay.addWidget(QLabel(
                "规则订阅（EasyList/EasyPrivacy，ABP 子集，"
                "scriptlet 不支持）：\n" + (sub_info or "尚未导入")))
            btn_update = QPushButton("更新已知订阅（EasyList+EasyPrivacy）")
            btn_update.clicked.connect(
                lambda: (dlg.accept(), self.update_subscriptions()))
            lay.addWidget(btn_update)
            btn_import = QPushButton("导入本地规则文件…")
            btn_import.clicked.connect(
                lambda: (dlg.accept(), self.import_rules_file()))
            lay.addWidget(btn_import)
            lay.addWidget(QLabel("自定义规则（每行一条，如 ||ads.example.com^）："))
            edit = QTextEdit("\n".join(
                self.store.get_setting("custom_rules", [])))
            lay.addWidget(edit)
            btn = QPushButton("保存")
            lay.addWidget(btn)

            def save():
                self.blocker.enabled = chk.isChecked()
                self.store.set_setting("adblock", chk.isChecked())
                wl = set(self.store.get_setting("whitelist", []))
                if host:
                    (wl.add if chk_site.isChecked() else wl.discard)(host)
                self.store.set_setting("whitelist", sorted(wl))
                self.blocker.set_whitelist(sorted(wl))
                rules = [r.strip() for r in
                         edit.toPlainText().splitlines() if r.strip()]
                self.store.set_setting("custom_rules", rules)
                for r in rules:
                    self.blocker.add_rule(r)
                dlg.accept()
                if self._view():
                    self._view().reload()
            btn.clicked.connect(save)
            dlg.exec()

        def _list_dialog(self, title, items, on_open, extra=None):
            dlg = QDialog(self)
            dlg.setWindowTitle(title)
            dlg.resize(640, 480)
            lay = QVBoxLayout(dlg)
            search = QLineEdit()
            search.setPlaceholderText("搜索…")
            lay.addWidget(search)
            lst = QListWidget()
            lay.addWidget(lst)

            def refill(query=""):
                lst.clear()
                for it in items(query):
                    lst.addItem(f"{it.get('title') or it['url']}\n{it['url']}")
                    lst.item(lst.count() - 1).setData(
                        Qt.ItemDataRole.UserRole, it["url"])
            refill()
            search.textChanged.connect(refill)
            lst.itemDoubleClicked.connect(
                lambda item: (on_open(item.data(
                    Qt.ItemDataRole.UserRole)), dlg.accept()))
            if extra:
                for label, fn in extra:
                    b = QPushButton(label)
                    b.clicked.connect(lambda _=False, f=fn: f(dlg, refill))
                    lay.addWidget(b)
            dlg.exec()

        def bookmarks_dialog(self):
            def export_html(dlg, refill):
                path, _ = QFileDialog.getSaveFileName(
                    dlg, "导出书签", "bookmarks.html", "HTML (*.html)")
                if path:
                    Path(path).write_text(
                        self.store.export_bookmarks_html(),
                        encoding="utf-8")

            def import_html(dlg, refill):
                path, _ = QFileDialog.getOpenFileName(
                    dlg, "导入书签", "", "HTML (*.html *.htm)")
                if path:
                    n = self.store.import_bookmarks_html(
                        Path(path).read_text(encoding="utf-8",
                                             errors="ignore"))
                    QMessageBox.information(dlg, "导入", f"导入 {n} 条书签")
                    refill()
            self._list_dialog(
                "书签", lambda q: self.store.list_bookmarks(q),
                lambda url: self.new_tab(url),
                extra=[("导出 HTML", export_html),
                       ("导入 HTML", import_html)])

        def history_dialog(self):
            def clear(dlg, refill):
                self.store.clear_history()
                refill()
            self._list_dialog(
                "历史" + ("（无痕不记录）" if self.private else ""),
                lambda q: [] if self.private
                else self.store.list_history(q),
                lambda url: self.new_tab(url),
                extra=[("清空历史", clear)])

        def downloads_dialog(self):
            dlg = QDialog(self)
            dlg.setWindowTitle("下载")
            dlg.resize(640, 420)
            lay = QVBoxLayout(dlg)
            lst = QListWidget()
            for d in self.store.list_downloads():
                size = f"{d['received']}/{d['total']}" if d["total"] \
                    else str(d["received"])
                lst.addItem(f"{d['filename']}  [{d['state']}]  {size} 字节\n"
                            f"{d['path']}")
            lay.addWidget(lst)
            btn = QPushButton("清空记录")
            btn.clicked.connect(lambda: (self.store.clear_downloads(),
                                         lst.clear()))
            lay.addWidget(btn)
            dlg.exec()

        def _on_download(self, download):
            directory = self.store.get_setting(
                "download_dir", str(Path.home() / "Downloads"))
            target = unique_download_path(
                directory, download.downloadFileName())
            download.setDownloadDirectory(str(target.parent))
            download.setDownloadFileName(target.name)
            dl_id = self.store.add_download(
                download.url().toString(), target.name, str(target))
            self._dl_ids[id(download)] = dl_id
            download.accept()
            self.statusBar().showMessage(f"开始下载：{target.name}")

            def progress():
                self.store.update_download(
                    dl_id, received=download.receivedBytes(),
                    total=download.totalBytes())
            download.receivedBytesChanged.connect(progress)

            def state_changed(state):
                names = {0: "进行中", 1: "已完成", 2: "已取消",
                         3: "已中断"}
                label = names.get(int(state.value)
                                  if hasattr(state, "value") else int(state),
                                  str(state))
                self.store.update_download(dl_id, state=label)
                msg = format_download_notification(
                    target.name, label, download.totalBytes())
                self.statusBar().showMessage(msg, 10000)
                if label in ("已完成", "已中断") and self._tray:
                    try:
                        self._tray.showMessage("小狗浏览器", msg)
                    except Exception:
                        pass
            download.stateChanged.connect(state_changed)

        # ------------------------------------------------ v1.1 功能
        def command_palette(self):
            """Ctrl+K：搜标签/书签/历史/命令（学 Vivaldi/Arc）。"""
            dlg = QDialog(self)
            dlg.setWindowTitle("命令面板（可加前缀 tab:/bookmark:/command:）")
            dlg.resize(620, 440)
            lay = QVBoxLayout(dlg)
            search = QLineEdit()
            search.setPlaceholderText("搜标签、书签、历史或命令…")
            lay.addWidget(search)
            lst = QListWidget()
            lay.addWidget(lst)
            tabs = [{"title": self.tabs.widget(i).title(),
                     "url": self.tabs.widget(i).url().toString(),
                     "group": self.groups.get(
                         id(self.tabs.widget(i)), "")}
                    for i in range(self.tabs.count())]
            bookmarks = self.store.list_bookmarks()
            history = [] if self.private else self.store.list_history(
                limit=200)
            results = []

            def refill(query=""):
                nonlocal results
                results = search_palette(query, tabs, bookmarks, history)
                lst.clear()
                icons = {"tab": "🗂", "bookmark": "★", "history": "🕘",
                         "command": "⌘"}
                for r in results:
                    lst.addItem(f"{icons[r['kind']]} {r['title']}"
                                f"  {r['hint']}\n{r['url']}")
                if lst.count():
                    lst.setCurrentRow(0)
            refill()
            search.textChanged.connect(refill)

            def run(item=None):
                row = lst.currentRow()
                if row < 0 or row >= len(results):
                    return
                r = results[row]
                dlg.accept()
                if r["kind"] == "tab":
                    self.tabs.setCurrentIndex(int(r["id"]))
                elif r["kind"] in ("bookmark", "history"):
                    self.new_tab(r["url"])
                else:
                    actions = {
                        "new_tab": lambda: self.new_tab(),
                        "private": self.open_private,
                        "restore_closed": self.restore_closed,
                        "bookmarks": self.bookmarks_dialog,
                        "history": self.history_dialog,
                        "downloads": self.downloads_dialog,
                        "reader": self.reader_mode,
                        "translate": self.translate_page,
                        "screenshot": self.screenshot,
                        "vertical_tabs": self.toggle_vertical,
                        "sleep_tabs": lambda: self.sleep_inactive(),
                        "shield": self.shield_dialog,
                        "permissions": self.permissions_dialog,
                        "theme": self.toggle_theme,
                        "settings": self.settings_dialog,
                        "find": self.find_dialog,
                    }
                    fn = actions.get(r["id"])
                    if fn:
                        fn()
            lst.itemDoubleClicked.connect(run)
            search.returnPressed.connect(run)
            search.setFocus()
            dlg.exec()

        def translate_page(self):
            url = self._current_url()
            target = translate_page_url(url)
            if not target:
                self.statusBar().showMessage(
                    "本地/内网页面不翻译（不把内网地址发给翻译服务）", 6000)
                return
            self.statusBar().showMessage(
                "打开公开翻译页：网址会发给 Google 翻译，非本地翻译", 6000)
            self.new_tab(target)

        def screenshot(self):
            v = self._view()
            if not v:
                return
            self.statusBar().showMessage("正在整页截图…")

            def got_height(page_h):
                plan = plan_screenshot(v.width(), v.height(),
                                       int(page_h or v.height()))
                old_size = v.size()
                if plan["height"] != v.height():
                    v.resize(plan["width"], plan["height"])
                QTimer.singleShot(
                    350, lambda: self._save_screenshot(v, old_size, plan))
            v.page().runJavaScript(
                "Math.max(document.body.scrollHeight,"
                "document.documentElement.scrollHeight)", got_height)

        def _save_screenshot(self, view, old_size, plan):
            try:
                pix = view.grab()
                directory = self.store.get_setting(
                    "download_dir", str(Path.home() / "Downloads"))
                target = unique_download_path(
                    directory, screenshot_filename(view.title(),
                                                  view.url().toString()))
                ok = pix.save(str(target), "PNG")
                note = "（页面超长，已截断）" if plan["truncated"] else ""
                self.statusBar().showMessage(
                    f"截图已保存：{target}{note}" if ok else "截图保存失败",
                    10000)
            finally:
                view.resize(old_size)

        # 标签休眠：占位页释放渲染，点开自动重载（表单内容可能丢失，已提示）
        def sleep_tab(self, idx):
            view = self.tabs.widget(idx)
            if view is None or id(view) in self.sleeping:
                return False
            if id(view) in self.pinned or view is self._view():
                return False
            url = view.url().toString()
            if not url or url.startswith("about:"):
                return False
            self.sleeping[id(view)] = url
            import html as _html
            view.setHtml(
                "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                "<title>已休眠</title><style>body{font-family:system-ui;"
                "text-align:center;margin-top:18vh;color:#888}</style>"
                "</head><body><h1>💤 标签已休眠（省内存）</h1><p>"
                + _html.escape(url) + "</p><p>切回此标签自动恢复</p>"
                "</body></html>", QUrl("about:puppy-sleep"))
            self._set_tab_title(view, view.title())
            return True

        def _wake(self, view):
            url = self.sleeping.pop(id(view), "")
            if url:
                self._load(view, url)
                self.statusBar().showMessage("标签已唤醒并重新加载", 4000)

        def sleep_inactive(self, auto=False):
            import time as _time
            minutes = self.store.get_setting("sleep_minutes", 30)
            if auto and (not minutes or minutes <= 0):
                return
            now = _time.time()
            tabs = []
            for i in range(self.tabs.count()):
                v = self.tabs.widget(i)
                tabs.append({
                    "pinned": id(v) in self.pinned,
                    "current": v is self._view(),
                    "sleeping": id(v) in self.sleeping,
                    "audible": bool(getattr(v.page(), "recentlyAudible",
                                            lambda: False)())
                    if hasattr(v.page(), "recentlyAudible") else False,
                    "last_active": self.last_active.get(id(v), now)})
            # 手动触发：不活跃阈值降为 0（除当前/固定/出声外都休眠）
            cands = pick_sleep_candidates(
                tabs, now, minutes if auto else 10 ** 9) if auto else \
                [i for i, t in enumerate(tabs)
                 if not (t["pinned"] or t["current"] or t["sleeping"]
                         or t["audible"])]
            done = sum(1 for i in cands if self.sleep_tab(i))
            if done or not auto:
                self.statusBar().showMessage(format_sleep_hint(done), 8000)

        # 站点权限：默认拒绝，弹窗可改判并记住（学 Firefox）
        def _on_permission(self, view, url, feature):
            host = url.host() if hasattr(url, "host") else ""
            name = str(getattr(feature, "name", feature)).lower()
            kind = ("camera" if "video" in name and "audio" not in name
                    else "microphone" if "audio" in name
                    and "video" not in name
                    else "media" if "audio" in name or "video" in name
                    else "notifications" if "notification" in name
                    else "geolocation" if "geolocation" in name
                    else "clipboard" if "clipboard" in name else "media")
            stored = self.store.get_permission(host, kind) if host else None
            policy_cls = QWebEnginePage.PermissionPolicy
            if stored == "allow":
                view.page().setFeaturePermission(
                    url, feature, policy_cls.PermissionGrantedByUser)
                return
            if stored == "deny":
                view.page().setFeaturePermission(
                    url, feature, policy_cls.PermissionDeniedByUser)
                self.statusBar().showMessage(
                    f"已按记录拒绝 {host} 的{PERMISSION_LABELS[kind]}权限",
                    6000)
                return
            answer = QMessageBox.question(
                self, "站点权限",
                f"{host} 请求{PERMISSION_LABELS[kind]}权限。\n"
                "默认拒绝；选「Yes」允许并记住，选「No」拒绝并记住。\n"
                "之后可在菜单「站点权限管理」里改。")
            allow = answer == QMessageBox.StandardButton.Yes
            if host:
                self.store.set_permission(
                    host, kind, "allow" if allow else "deny")
            view.page().setFeaturePermission(
                url, feature,
                policy_cls.PermissionGrantedByUser if allow
                else policy_cls.PermissionDeniedByUser)

        def permissions_dialog(self):
            from urllib.parse import urlparse
            host = urlparse(self._current_url()).hostname or ""
            dlg = QDialog(self)
            dlg.setWindowTitle("站点权限管理（默认拒绝）")
            dlg.resize(560, 460)
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel(
                f"当前站点：{host or '—'}\n摄像头/麦克风/通知/定位/剪贴板"
                "未记录的站点一律先拒绝，弹窗改判后记住。"))
            combos = {}
            for kind in PERMISSION_KINDS:
                row = QHBoxLayout()
                row.addWidget(QLabel(PERMISSION_LABELS[kind]))
                combo = QComboBox()
                combo.addItems(["ask（默认拒绝）", "allow", "deny"])
                cur = self.store.get_permission(host, kind) if host else None
                combo.setCurrentIndex(
                    {"allow": 1, "deny": 2}.get(cur, 0))
                combo.setEnabled(bool(host))
                row.addWidget(combo)
                lay.addLayout(row)
                combos[kind] = combo
            all_rows = self.store.list_permissions()
            lay.addWidget(QLabel(
                "已记录：" + ("；".join(
                    f"{r['host']} {PERMISSION_LABELS.get(r['kind'], r['kind'])}"
                    f"={r['decision']}" for r in all_rows) or "无")))
            btn = QPushButton("保存当前站点")
            lay.addWidget(btn)

            def save():
                if host:
                    for kind, combo in combos.items():
                        decision = ("ask", "allow", "deny")[
                            combo.currentIndex()]
                        self.store.set_permission(host, kind, decision)
                dlg.accept()
                self.statusBar().showMessage("站点权限已保存")
            btn.clicked.connect(save)
            clear = QPushButton("清除全部权限记录（回到默认拒绝）")
            clear.clicked.connect(
                lambda: (self.store.clear_permissions(), dlg.accept()))
            lay.addWidget(clear)
            dlg.exec()

        # 规则订阅：本地导入 + URL 更新（后台线程拉取，主线程装载）
        def import_rules_file(self):
            path, _ = QFileDialog.getOpenFileName(
                self, "导入规则订阅文件（EasyList 等）", "",
                "规则文本 (*.txt);;全部 (*)")
            if not path:
                return
            text = Path(path).read_text(encoding="utf-8", errors="ignore")
            cache_subscription(self.store.dir, Path(path).stem, text)
            stats = subscription_stats(self.blocker, text)
            self.statusBar().showMessage(
                f"订阅已导入：网络规则 {stats['network']}，元素隐藏 "
                f"{stats['cosmetic']}，不支持跳过 {stats['ignored']}", 10000)
            if self._view():
                self._view().reload()

        def update_subscriptions(self):
            self.statusBar().showMessage("正在后台更新规则订阅…")
            import threading

            def work():
                msgs = []
                for sub in KNOWN_SUBSCRIPTIONS:
                    try:
                        text = fetch_subscription(sub["url"], require_header=True)
                        cache_subscription(self.store.dir, sub["name"], text)
                        msgs.append(f"{sub['name']} 已下载")
                    except Exception as exc:
                        msgs.append(f"{sub['name']} 失败：{exc}")
                self._sub_done.emit("；".join(msgs))
            threading.Thread(target=work, daemon=True).start()

        def _on_subscriptions_done(self, msg):
            self._sub_stats = load_cached_subscriptions(
                self.blocker, self.store.dir)
            total = sum(v["network"] + v["exception"]
                        for v in self._sub_stats.values())
            self.statusBar().showMessage(
                f"规则订阅：{msg}；已装载订阅规则 {total} 条", 10000)
            if self._view():
                self._view().reload()

        def toggle_theme(self):
            cur = self.store.get_setting("theme", "system")
            nxt = "light" if cur == "dark" else "dark"
            self.store.set_setting("theme", nxt)
            self._apply_theme(nxt)

        def _apply_theme(self, theme):
            app = QApplication.instance()
            if theme == "dark":
                app.setStyleSheet(DARK_QSS)
            elif theme == "light":
                app.setStyleSheet(LIGHT_QSS)
            else:
                app.setStyleSheet("")

        def settings_dialog(self):
            dlg = QDialog(self)
            dlg.setWindowTitle("设置")
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel("默认搜索引擎："))
            combo = QComboBox()
            for key, info in SEARCH_ENGINES.items():
                combo.addItem(info["name"], key)
            combo.setCurrentIndex(
                list(SEARCH_ENGINES).index(self.engine)
                if self.engine in SEARCH_ENGINES else 0)
            lay.addWidget(combo)
            lay.addWidget(QLabel("主题："))
            theme = QComboBox()
            theme.addItems(["system", "dark", "light"])
            theme.setCurrentText(self.store.get_setting("theme", "system"))
            lay.addWidget(theme)
            chk_restore = QCheckBox("启动时恢复上次标签")
            chk_restore.setChecked(
                bool(self.store.get_setting("restore_session", True)))
            lay.addWidget(chk_restore)
            lay.addWidget(QLabel("下载目录："))
            dl_edit = QLineEdit(self.store.get_setting(
                "download_dir", str(Path.home() / "Downloads")))
            lay.addWidget(dl_edit)
            chk_vertical = QCheckBox("垂直标签栏（学 Arc/Zen）")
            chk_vertical.setChecked(
                bool(self.store.get_setting("vertical_tabs", False)))
            lay.addWidget(chk_vertical)
            lay.addWidget(QLabel("标签自动休眠（分钟，0=关闭）："))
            sleep_combo = QComboBox()
            sleep_combo.addItems(["0", "5", "15", "30", "60"])
            sleep_combo.setCurrentText(
                str(self.store.get_setting("sleep_minutes", 30)))
            lay.addWidget(sleep_combo)
            lay.addWidget(QLabel(
                "密码：不保存明文，请用小狗工作台密码箱。"))
            btn = QPushButton("保存")
            lay.addWidget(btn)

            def save():
                self.engine = combo.currentData()
                self.store.set_setting("engine", self.engine)
                self.store.set_setting("theme", theme.currentText())
                self._apply_theme(theme.currentText())
                self.store.set_setting(
                    "restore_session", chk_restore.isChecked())
                self.store.set_setting("download_dir", dl_edit.text())
                self.store.set_setting(
                    "vertical_tabs", chk_vertical.isChecked())
                self._apply_tab_position()
                self.store.set_setting(
                    "sleep_minutes", int(sleep_combo.currentText()))
                dlg.accept()
            btn.clicked.connect(save)
            dlg.exec()

        def about_dialog(self):
            QMessageBox.information(
                self, "关于小狗浏览器",
                f"小狗浏览器 v{__version__}\n"
                "渲染内核：Qt WebEngine（Chromium 系），非自研内核。\n"
                "自有实现：标签/固定/恢复、拦截规则引擎、书签/历史/"
                "下载、阅读模式、会话恢复。\n"
                "短板：无扩展生态、无账号同步、拦截弱于 uBlock Origin、"
                "无 DRM 视频保证。无广告、无捆绑。")

        def closeEvent(self, event):
            if not self.private:
                tabs = []
                for i in range(self.tabs.count()):
                    v = self.tabs.widget(i)
                    url = self.sleeping.get(id(v), v.url().toString())
                    if url and not url.startswith("data:"):
                        tabs.append({"url": url, "title": v.title(),
                                     "pinned": id(v) in self.pinned,
                                     "group": self.groups.get(id(v), "")})
                self.store.save_session(tabs)
            super().closeEvent(event)


def run_gui(start_urls=None, private=False) -> int:
    if not HAS_QT:
        print(f"无法启动 GUI：{QT_ERROR}\n"
              "请安装 PySide6（pip install PySide6），"
              "Linux 还需 libEGL 等系统库。", file=sys.stderr)
        return 2
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                          "--disable-features=TranslateUI")
    app = QApplication(sys.argv)
    app.setApplicationName("小狗浏览器")
    store = Store()
    win = BrowserWindow(store, private=private, start_urls=start_urls)
    win.show()
    return app.exec()
