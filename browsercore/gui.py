"""小狗浏览器 GUI（PySide6 + Qt WebEngine）。

诚实说明：渲染内核是 Qt WebEngine（Chromium 系），不是自研内核；
界面、标签、拦截、书签/历史/下载、阅读模式等是自有实现。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .core import (DEFAULT_ENGINE, FINGERPRINT_HONEST_NOTE, HOME_URL,
                   KNOWN_SUBSCRIPTIONS, PASSWORD_HINT, PERMISSION_KINDS,
                   PERMISSION_LABELS, SEARCH_ENGINES, SHIELD_LEVELS,
                   SHIELD_LEVEL_LABELS, SHIELD_SITE_LABELS, SPACE_COLORS,
                   SPACE_ICONS, SPLIT_LABELS, AdBlocker, SpaceManager, Store,
                   __version__, cache_subscription, extract_readable,
                   fetch_subscription, fingerprint_script,
                   format_download_notification, format_sleep_hint,
                   has_password_field, is_third_party,
                   add_custom_rule, list_custom_rules,
                   load_cached_subscriptions, load_shield_settings,
                   make_hide_rule, normalize_reader_prefs,
                   load_spaces, make_split, normalize_group, normalize_split,
                   pick_sleep_candidates, plan_screenshot, resolve_input,
                   save_shield_settings, save_spaces, screenshot_filename,
                   search_palette, set_site_exception,
                   shield_request_headers, split_close, split_set_ratio,
                   subscription_update_due,
                   split_sizes, split_swap, strip_tracking_params,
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
                                   QMenu, QMessageBox, QPushButton, QSplitter,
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
QSplitter::handle{background:#4a90d9}
QSplitter::handle:horizontal{width:4px} QSplitter::handle:vertical{height:4px}
"""

LIGHT_QSS = """
QLineEdit,QListWidget,QTextEdit,QComboBox{border:1px solid #bbb;
border-radius:6px;padding:4px}
QPushButton{border:1px solid #bbb;border-radius:6px;padding:4px 10px}
QLineEdit:focus{border:2px solid #2b6cb0}
QTabBar::tab:selected{border-bottom:3px solid #2b6cb0;font-weight:bold}
QStatusBar{color:#8a5a00;font-weight:bold}
QSplitter::handle{background:#2b6cb0}
QSplitter::handle:horizontal{width:4px} QSplitter::handle:vertical{height:4px}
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
                page_url = self.page_url_getter()
                is_main = info.resourceType() == \
                    QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame
                if self.blocker.should_block(
                        url, page_url, is_main_frame=is_main):
                    info.block(True)
                    return
                # Shields 请求头：DNT/Sec-GPC；严格+第三方剥 Cookie/Referer。
                # 注意 page_url 取当前标签（后台标签请求会近似归到当前站）。
                from urllib.parse import urlparse
                page_host = urlparse(page_url).hostname or ""
                level = self.blocker.effective_level(page_host)
                headers = shield_request_headers(
                    level, self.blocker.fingerprint_enabled(page_host),
                    is_third_party(url, page_url), page_url)
                for name, value in headers.items():
                    info.setHttpHeader(name.encode(), value.encode())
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
            load_shield_settings(store, self.blocker)
            self._flushed_site_counts = {}   # Shields 累计落盘增量跟踪
            for rule in store.get_setting("custom_rules", []):
                self.blocker.add_rule(rule)
            rules_file = store.dir / "custom-rules.txt"
            if rules_file.exists():
                self.blocker.load_rules_file(rules_file)
            self._sub_stats = load_cached_subscriptions(
                self.blocker, store.dir)
            self._sub_done.connect(self._on_subscriptions_done)
            if not private and self._sub_stats and subscription_update_due(
                    store.get_setting("subscription_last_update", 0),
                    interval_hours=store.get_setting(
                        "subscription_interval_hours", 24)):
                QTimer.singleShot(3000, self.update_subscriptions)
            self.closed_tabs = []      # [{url,title,pinned,group,space}]
            self.pinned = set()        # id(view)
            self.groups = {}           # id(view) -> 分组名
            self.sleeping = {}         # id(view) -> 原 URL
            self.last_active = {}      # id(view) -> 时间戳
            # v1.2 Spaces：无痕窗口只用内存默认空间，不读写持久空间
            self.spaces = SpaceManager() if private else load_spaces(store)
            self.space_views = {}      # space_id -> [view]（已物化）
            self.pending_tabs = {}     # space_id -> [tab dict]（未物化）
            self.view_space = {}       # id(view) -> space_id
            self.split_layout = normalize_split(
                None if private else store.get_setting("split_layout", None))
            self._split_pane = None    # 副窗格 QWidget
            self._split_view = None    # 副窗格 QWebEngineView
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
            # 中央区是 QSplitter：主窗格=标签页，分屏时右侧/下侧加副窗格
            self._splitter = QSplitter(Qt.Orientation.Horizontal)
            self._splitter.addWidget(self.tabs)
            self._splitter.setChildrenCollapsible(False)
            self._splitter.splitterMoved.connect(self._on_splitter_moved)
            self.setCentralWidget(self._splitter)
            self._apply_tab_position()
            self._sleep_timer = QTimer(self)
            self._sleep_timer.timeout.connect(
                lambda: self.sleep_inactive(auto=True))
            self._sleep_timer.start(60_000)
            self._build_toolbar()
            self._build_space_bar()
            self._build_shortcuts()
            self._apply_theme(store.get_setting("theme", "system"))

            # 按空间恢复：当前空间标签物化，其他空间先挂起（切过去再建，
            # 避免启动时把所有空间页面全加载）。start_urls 只替换当前
            # 空间的打开集合（旧行为），其他空间保存的标签不受影响。
            restore = (not private
                       and store.get_setting("restore_session", True))
            for space in self.spaces.list_spaces():
                if space["id"] != self.spaces.current_id:
                    self.pending_tabs[space["id"]] = space["tabs"]
            current_tabs = self.spaces.current()["tabs"] if restore else []
            if start_urls:
                current_tabs = [{"url": u, "title": "", "pinned": False,
                                 "group": ""} for u in start_urls]
            if not current_tabs:
                current_tabs = [{"url": HOME_URL, "title": "",
                                 "pinned": False, "group": ""}]
            for t in current_tabs:
                self.new_tab(t["url"], pinned=t.get("pinned", False),
                             group=t.get("group", ""), background=True)
            active = self.spaces.current().get("active", 0) \
                if restore and not start_urls else 0
            self.tabs.setCurrentIndex(
                max(0, min(active, self.tabs.count() - 1)))
            self._refresh_space_bar()
            self._refresh_shield_button()
            if self.split_layout.get("open") and \
                    self.split_layout.get("secondary_url"):
                self.open_split(self.split_layout["orientation"],
                                self.split_layout["secondary_url"],
                                ratio=self.split_layout["ratio"],
                                announce=False)
            self.statusBar().showMessage(
                "无痕模式：不记历史、不存会话/空间" if private else
                f"就绪 · 空间「{self.spaces.current()['name']}」")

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
            self.btn_shield.setToolTip("Shields 站点防护面板（本站已拦数）")
            self.btn_shield.clicked.connect(self.shield_dialog)
            bar.addWidget(self.btn_shield)
            self.btn_split = QPushButton("◫")
            self.btn_split.setToolTip(
                "分屏：左右开/关 (Ctrl+Shift+D)，右键选上下分屏")
            self.btn_split.clicked.connect(
                lambda: self.toggle_split("horizontal"))
            self.btn_split.setContextMenuPolicy(
                Qt.ContextMenuPolicy.CustomContextMenu)
            self.btn_split.customContextMenuRequested.connect(
                self._split_button_menu)
            bar.addWidget(self.btn_split)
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
                    ("Shields 站点防护", self.shield_dialog),
                    ("新建空间 Space", self.create_space_dialog),
                    ("空间管理（切换/改名/删除）", self.spaces_dialog),
                    ("分屏（左右）Ctrl+Shift+D",
                     lambda: self.toggle_split("horizontal")),
                    ("分屏（上下）", lambda: self.toggle_split("vertical")),
                    ("关闭分屏（恢复为标签）",
                     lambda: self.close_split(restore=True)),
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
            sc("Ctrl+Shift+D", lambda: self.toggle_split("horizontal"))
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

        def _create_view(self, url=HOME_URL, pinned=False, group="",
                         space_id=None):
            """建一个标签视图（不加入标签栏），登记空间/固定/分组。"""
            view = QWebEngineView()
            page = QWebEnginePage(self.profile, view)
            view.setPage(page)
            import time as _time
            self.last_active[id(view)] = _time.time()
            sid = space_id or self.spaces.current_id
            self.view_space[id(view)] = sid
            self.space_views.setdefault(sid, []).append(view)
            if normalize_group(group):
                self.groups[id(view)] = normalize_group(group)
            try:
                page.featurePermissionRequested.connect(
                    lambda u, f, v=view: self._on_permission(v, u, f))
            except Exception:
                pass
            if pinned:
                self.pinned.add(id(view))
            view.titleChanged.connect(
                lambda t, v=view: self._set_tab_title(v, t))
            view.urlChanged.connect(
                lambda u, v=view: self._on_url_changed(v, u))
            view.loadFinished.connect(
                lambda ok, v=view: self._on_load_finished(v, ok))
            page.newWindowRequested.connect(
                lambda req: self.new_tab(req.requestedUrl().toString()))
            self._load(view, url)
            return view

        def _add_view_tab(self, view, title="新标签"):
            idx = self.tabs.addTab(view, title)
            if id(view) in self.pinned:
                self.tabs.tabBar().setTabButton(
                    idx, QTabBar.ButtonPosition.RightSide, None)
            self._set_tab_title(view, view.title() or title)
            return idx

        def new_tab(self, url=HOME_URL, pinned=False, background=False,
                    group="", space_id=None):
            view = self._create_view(url, pinned=pinned, group=group,
                                     space_id=space_id)
            idx = self._add_view_tab(view)
            if not background:
                self.tabs.setCurrentIndex(idx)
            return view

        def _load(self, view, url):
            if url in (HOME_URL, "about:home", ""):
                view.setHtml(HOME_HTML, QUrl("about:puppy-home"))
            else:
                from urllib.parse import urlparse
                host = urlparse(url).hostname or ""
                strict = self.blocker.effective_level(host) == "strict"
                view.load(QUrl(strip_tracking_params(url, strict=strict)))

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
                    "group": self.groups.get(id(view), ""),
                    "space": self.view_space.get(id(view),
                                                 self.spaces.current_id)})
            sid = self.view_space.pop(id(view), None)
            if sid in self.space_views and view in self.space_views[sid]:
                self.space_views[sid].remove(view)
            self.groups.pop(id(view), None)
            self.sleeping.pop(id(view), None)
            self.last_active.pop(id(view), None)
            self.pinned.discard(id(view))
            self.tabs.removeTab(idx)
            view.deleteLater()
            if self.tabs.count() == 0:
                self.new_tab()

        def restore_closed(self):
            if not self.closed_tabs:
                self.statusBar().showMessage("没有可恢复的标签")
                return
            t = self.closed_tabs.pop()
            target = t.get("space") or self.spaces.current_id
            if target != self.spaces.current_id and \
                    self.spaces.get(target) is not None:
                self.switch_space(target)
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
            others = [s for s in self.spaces.list_spaces()
                      if s["id"] != self.spaces.current_id]
            if others:
                move_menu = menu.addMenu("移到空间")
                for s in others:
                    act = move_menu.addAction(
                        f"{s['icon']} {s['name']}")
                    act.triggered.connect(
                        lambda _=False, sid=s["id"], v=view:
                        self.move_view_to_space(v, sid))
            menu.addAction("与当前标签左右分屏").triggered.connect(
                lambda: self.open_split(
                    "horizontal",
                    self.sleeping.get(id(view), view.url().toString())))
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
                self._refresh_shield_button()

        def _on_url_changed(self, view, url):
            if view is self._view():
                s = url.toString()
                self.address.setText("" if s.startswith("about:") else s)
                self._refresh_star()

        def _on_load_finished(self, view, ok):
            url = view.url().toString()
            if ok and not self.private and not url.startswith("about:"):
                self.store.add_history(url, view.title())
            self._refresh_shield_button()
            from urllib.parse import urlparse
            host = urlparse(url).hostname or ""
            level = self.blocker.effective_level(host)
            # 元素隐藏 CSS 注入（站点等级 off 时不注入）
            css = self.blocker.cosmetic_css(url) if level != "off" else ""
            if css:
                view.page().runJavaScript(
                    "(()=>{const s=document.createElement('style');"
                    f"s.textContent={css!r};"
                    "document.head&&document.head.appendChild(s)})()")
            # 指纹归一化注入（有限，见 FINGERPRINT_HONEST_NOTE）
            if ok and url.startswith(("http://", "https://")) \
                    and level != "off" \
                    and self.blocker.fingerprint_enabled(host):
                view.page().runJavaScript(fingerprint_script())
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

        # ------------------------------------------------ v1.2 Shields
        def _current_host(self):
            from urllib.parse import urlparse
            return urlparse(self._current_url()).hostname or ""

        def _refresh_shield_button(self):
            host = self._current_host()
            stats = self.blocker.site_stats(host)
            level = self.blocker.effective_level(host)
            self.btn_shield.setText(f"🛡 {stats['total']}")
            self.btn_shield.setToolTip(
                f"Shields 站点防护：{host or '—'} 本次会话已拦 "
                f"{stats['total']}，全部站点共 {self.blocker.blocked_count}；"
                f"本站等级 {SHIELD_LEVEL_LABELS[level]}")
            self.btn_shield.setStyleSheet(
                "color:#999" if level == "off" else
                "border:2px solid #e08a2e;font-weight:bold"
                if level == "strict" else "")

        def _flush_shield_stats(self):
            """把会话拦截增量落盘为累计统计（打开面板/关闭时调用）。"""
            if self.private:
                return
            for site, total in self.blocker.blocked_by_site.items():
                delta = total - self._flushed_site_counts.get(site, 0)
                if delta > 0:
                    self.store.add_shield_stats(site, delta)
                    self._flushed_site_counts[site] = total

        # ------------------------------------------------ v1.2 Spaces
        def _build_space_bar(self):
            self.addToolBarBreak()
            self.space_bar = QToolBar()
            self.space_bar.setMovable(False)
            self.addToolBar(self.space_bar)
            if self.private:
                self.space_bar.setVisible(False)

        def _refresh_space_bar(self):
            if not hasattr(self, "space_bar"):
                return
            self.space_bar.clear()
            label = QLabel(" 空间：")
            self.space_bar.addWidget(label)
            for space in self.spaces.list_spaces():
                btn = QPushButton(f"{space['icon']} {space['name']}")
                color = SPACE_COLORS[space["color"]]
                count = len(self.space_views.get(space["id"], [])) \
                    + len(self.pending_tabs.get(space["id"], []))
                btn.setToolTip(f"{space['name']}（{space['color']}）"
                               f" · {count} 个标签，右键改名/颜色/删除")
                if space["id"] == self.spaces.current_id:
                    btn.setStyleSheet(
                        f"border:2px solid {color};font-weight:bold;"
                        f"border-radius:6px;padding:4px 10px")
                else:
                    btn.setStyleSheet(
                        f"border-bottom:3px solid {color};"
                        "border-radius:6px;padding:4px 10px")
                btn.clicked.connect(
                    lambda _=False, sid=space["id"]:
                    self.switch_space(sid))
                btn.setContextMenuPolicy(
                    Qt.ContextMenuPolicy.CustomContextMenu)
                btn.customContextMenuRequested.connect(
                    lambda pos, sid=space["id"], b=btn:
                    self._space_menu(b, pos, sid))
                self.space_bar.addWidget(btn)
            add = QPushButton("＋ 新空间")
            add.setToolTip("新建空间（独立标签集，学 Arc/Zen）")
            add.clicked.connect(self.create_space_dialog)
            self.space_bar.addWidget(add)
            note = QLabel("  切换空间只显示该空间标签"
                          "（Cookie/登录态不隔离）")
            note.setStyleSheet("color:#888")
            self.space_bar.addWidget(note)

        def _space_menu(self, btn, pos, space_id):
            menu = QMenu(self)
            menu.addAction("切换到此空间").triggered.connect(
                lambda: self.switch_space(space_id))
            menu.addAction("改名…").triggered.connect(
                lambda: self.rename_space_dialog(space_id))
            color_menu = menu.addMenu("颜色")
            for color in SPACE_COLORS:
                color_menu.addAction(color).triggered.connect(
                    lambda _=False, c=color:
                    self._set_space_style(space_id, color=c))
            icon_menu = menu.addMenu("图标")
            for icon in SPACE_ICONS:
                icon_menu.addAction(icon).triggered.connect(
                    lambda _=False, i=icon:
                    self._set_space_style(space_id, icon=i))
            menu.addAction("删除空间…").triggered.connect(
                lambda: self.delete_space_dialog(space_id))
            menu.exec(btn.mapToGlobal(pos))

        def _set_space_style(self, space_id, color=None, icon=None):
            try:
                self.spaces.set_style(space_id, color=color, icon=icon)
            except ValueError as exc:
                self.statusBar().showMessage(str(exc), 6000)
                return
            self._persist_spaces()
            self._refresh_space_bar()

        def _sync_space_tabs(self, space_id):
            """把已物化空间的视图状态写回模型（未物化的保持原样）。"""
            views = self.space_views.get(space_id)
            if views is None:
                return
            if space_id == self.spaces.current_id:
                ordered = [self.tabs.widget(i)
                           for i in range(self.tabs.count())]
                self.space_views[space_id] = ordered
                views = ordered
            tabs = []
            for v in views:
                url = self.sleeping.get(id(v), v.url().toString())
                if not url or url == "about:blank":
                    url = HOME_URL     # 主页标签也要能按空间恢复
                tabs.append({"url": url, "title": v.title(),
                             "pinned": id(v) in self.pinned,
                             "group": self.groups.get(id(v), "")})
            tabs += self.pending_tabs.get(space_id, [])
            active = self.tabs.currentIndex() \
                if space_id == self.spaces.current_id else None
            self.spaces.set_tabs(space_id, tabs, active=active)

        def _persist_spaces(self):
            if self.private:
                return
            for space in self.spaces.list_spaces():
                self._sync_space_tabs(space["id"])
            save_spaces(self.store, self.spaces)

        def switch_space(self, space_id):
            if space_id == self.spaces.current_id:
                return
            if self.spaces.get(space_id) is None:
                return
            self._sync_space_tabs(self.spaces.current_id)
            # 摘下当前空间全部标签（视图保留在 space_views，不销毁）
            while self.tabs.count():
                self.tabs.removeTab(0)
            self.spaces.switch(space_id)
            views = list(self.space_views.get(space_id, []))
            pending = self.pending_tabs.pop(space_id, [])
            for t in pending:      # 首次切入：物化保存的标签
                views.append(self._create_view(
                    t["url"], pinned=t.get("pinned", False),
                    group=t.get("group", ""), space_id=space_id))
            self.space_views[space_id] = views
            if not views:
                views = [self._create_view(HOME_URL, space_id=space_id)]
                self.space_views[space_id] = views
            for v in views:
                self._add_view_tab(v, v.title() or "新标签")
            active = self.spaces.current().get("active", 0)
            self.tabs.setCurrentIndex(
                max(0, min(active, self.tabs.count() - 1)))
            self._persist_spaces()
            self._refresh_space_bar()
            self._refresh_shield_button()
            space = self.spaces.current()
            self.statusBar().showMessage(
                f"空间「{space['icon']} {space['name']}」"
                f" · {self.tabs.count()} 个标签", 5000)

        def create_space_dialog(self):
            name, ok = QInputDialog.getText(
                self, "新建空间", "空间名（如 工作/学习/购物）：")
            if not ok or not name.strip():
                return
            colors = list(SPACE_COLORS)
            color, ok = QInputDialog.getItem(
                self, "空间颜色", "选颜色：", colors, 0, False)
            if not ok:
                return
            icon, ok = QInputDialog.getItem(
                self, "空间图标", "选图标：", SPACE_ICONS, 0, False)
            if not ok:
                return
            try:
                space = self.spaces.create(name, color=color, icon=icon)
            except ValueError as exc:
                QMessageBox.warning(self, "新建空间", str(exc))
                return
            self._persist_spaces()
            self.switch_space(space["id"])

        def rename_space_dialog(self, space_id):
            space = self.spaces.get(space_id)
            if space is None:
                return
            name, ok = QInputDialog.getText(
                self, "空间改名", "新名字：", text=space["name"])
            if not ok or not name.strip():
                return
            try:
                self.spaces.rename(space_id, name)
            except ValueError as exc:
                QMessageBox.warning(self, "空间改名", str(exc))
                return
            self._persist_spaces()
            self._refresh_space_bar()

        def delete_space_dialog(self, space_id):
            space = self.spaces.get(space_id)
            if space is None:
                return
            count = len(self.space_views.get(space_id, [])) \
                + len(self.pending_tabs.get(space_id, []))
            answer = QMessageBox.question(
                self, "删除空间",
                f"删除空间「{space['name']}」及其 {count} 个标签？\n"
                "此操作不能撤销（书签/历史不受影响）。")
            if answer != QMessageBox.StandardButton.Yes:
                return
            self._delete_space(space_id)

        def _delete_space(self, space_id):
            was_current = space_id == self.spaces.current_id
            try:
                self.spaces.delete(space_id)
            except ValueError as exc:
                QMessageBox.warning(self, "删除空间", str(exc))
                return
            for v in self.space_views.pop(space_id, []):
                self.view_space.pop(id(v), None)
                self.groups.pop(id(v), None)
                self.sleeping.pop(id(v), None)
                self.last_active.pop(id(v), None)
                self.pinned.discard(id(v))
                v.deleteLater()
            self.pending_tabs.pop(space_id, None)
            if was_current:
                while self.tabs.count():
                    self.tabs.removeTab(0)
                target = self.spaces.current_id
                # 借 switch 逻辑物化目标空间：先把 current 拨到别处不可行，
                # 直接按 switch 的后半段装载
                views = list(self.space_views.get(target, []))
                for t in self.pending_tabs.pop(target, []):
                    views.append(self._create_view(
                        t["url"], pinned=t.get("pinned", False),
                        group=t.get("group", ""), space_id=target))
                if not views:
                    views = [self._create_view(HOME_URL, space_id=target)]
                self.space_views[target] = views
                for v in views:
                    self._add_view_tab(v, v.title() or "新标签")
                self.tabs.setCurrentIndex(0)
            self._persist_spaces()
            self._refresh_space_bar()
            self.statusBar().showMessage("空间已删除", 5000)

        def spaces_dialog(self):
            dlg = QDialog(self)
            dlg.setWindowTitle("空间管理（学 Arc/Zen）")
            dlg.resize(520, 420)
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel(
                "每空间独立标签集+颜色/图标；切换只显示该空间标签。\n"
                "诚实边界：不隔离 Cookie/登录态（共用一个浏览器配置）。"))
            lst = QListWidget()
            lay.addWidget(lst)

            def refill():
                lst.clear()
                for s in self.spaces.list_spaces():
                    count = len(self.space_views.get(s["id"], [])) \
                        + len(self.pending_tabs.get(s["id"], []))
                    mark = "● " if s["id"] == self.spaces.current_id else ""
                    lst.addItem(f"{mark}{s['icon']} {s['name']}"
                                f"（{s['color']}）· {count} 个标签")
                    lst.item(lst.count() - 1).setData(
                        Qt.ItemDataRole.UserRole, s["id"])
            refill()

            def selected_id():
                item = lst.currentItem()
                return item.data(Qt.ItemDataRole.UserRole) if item else None
            for label, fn in (
                    ("切换到选中空间",
                     lambda: selected_id() and (
                         dlg.accept(), self.switch_space(selected_id()))),
                    ("新建空间", lambda: (dlg.accept(),
                                          self.create_space_dialog())),
                    ("改名选中空间",
                     lambda: selected_id() and (
                         self.rename_space_dialog(selected_id()), refill())),
                    ("删除选中空间",
                     lambda: selected_id() and (
                         self.delete_space_dialog(selected_id()), refill()))):
                btn = QPushButton(label)
                btn.clicked.connect(fn)
                lay.addWidget(btn)
            dlg.exec()
            self._refresh_space_bar()

        def move_view_to_space(self, view, target_id):
            src_id = self.view_space.get(id(view))
            if src_id == target_id or self.spaces.get(target_id) is None:
                return
            idx = self.tabs.indexOf(view)
            if idx >= 0:
                self.tabs.removeTab(idx)
            if view in self.space_views.get(src_id, []):
                self.space_views[src_id].remove(view)
            self.view_space[id(view)] = target_id
            self.space_views.setdefault(target_id, []).append(view)
            if self.tabs.count() == 0:
                self.new_tab()
            self._persist_spaces()
            self._refresh_space_bar()
            target = self.spaces.get(target_id)
            self.statusBar().showMessage(
                f"标签已移到空间「{target['icon']} {target['name']}」", 5000)

        # ------------------------------------------------ v1.2 分屏
        def _split_button_menu(self, pos):
            menu = QMenu(self)
            menu.addAction("左右分屏 开/关").triggered.connect(
                lambda: self.toggle_split("horizontal"))
            menu.addAction("上下分屏 开/关").triggered.connect(
                lambda: self.toggle_split("vertical"))
            if self._split_pane is not None:
                menu.addAction("交换两窗格").triggered.connect(
                    self.swap_split)
                menu.addAction("关闭分屏（副窗格恢复为标签）") \
                    .triggered.connect(
                        lambda: self.close_split(restore=True))
            menu.exec(self.btn_split.mapToGlobal(pos))

        def toggle_split(self, orientation):
            if self._split_pane is not None:
                if self.split_layout.get("orientation") == orientation:
                    self.close_split(restore=True)
                else:      # 已分屏时换方向
                    self.split_layout["orientation"] = orientation
                    self._splitter.setOrientation(
                        Qt.Orientation.Horizontal
                        if orientation == "horizontal"
                        else Qt.Orientation.Vertical)
                    self._apply_split_sizes()
                    self._persist_split()
                    self.statusBar().showMessage(
                        SPLIT_LABELS[orientation], 4000)
                return
            # 副窗格默认开下一个标签（没有就复制当前页），学 Arc/Edge
            views = [self.tabs.widget(i) for i in range(self.tabs.count())]
            cur = self.tabs.currentIndex()
            other = views[cur + 1] if cur + 1 < len(views) else None
            url = (self.sleeping.get(id(other), other.url().toString())
                   if other else self._current_url()) or HOME_URL
            self.open_split(orientation, url)

        def open_split(self, orientation, url, ratio=0.5, announce=True):
            if self._split_pane is not None:
                self.close_split(restore=False)
            self.split_layout = make_split(
                orientation, self._current_url(), url, ratio)
            pane = QWidget()
            lay = QVBoxLayout(pane)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(2)
            header = QHBoxLayout()
            self._split_title = QLabel("副窗格")
            self._split_title.setStyleSheet("color:#888;padding:2px 6px")
            header.addWidget(self._split_title, 1)
            view = QWebEngineView()
            page = QWebEnginePage(self.profile, view)
            view.setPage(page)
            for label, tip, fn in (
                    ("◀", "副窗格后退", view.back),
                    ("▶", "副窗格前进", view.forward),
                    ("⟳", "副窗格刷新", view.reload),
                    ("⇄", "交换两窗格", self.swap_split),
                    ("✕", "关闭分屏（恢复为标签）",
                     lambda: self.close_split(restore=True))):
                b = QPushButton(label)
                b.setToolTip(tip)
                b.clicked.connect(fn)
                header.addWidget(b)
            lay.addLayout(header)
            lay.addWidget(view, 1)
            view.titleChanged.connect(
                lambda t: self._split_title.setText(
                    f"副窗格：{(t or '')[:30]}"))
            view.urlChanged.connect(
                lambda u: self._split_url_changed(u.toString()))
            try:
                page.featurePermissionRequested.connect(
                    lambda u, f, v=view: self._on_permission(v, u, f))
            except Exception:
                pass
            page.newWindowRequested.connect(
                lambda req: self.new_tab(req.requestedUrl().toString()))
            self._split_pane, self._split_view = pane, view
            self._splitter.setOrientation(
                Qt.Orientation.Horizontal if orientation == "horizontal"
                else Qt.Orientation.Vertical)
            self._splitter.addWidget(pane)
            self._load(view, url)
            self._apply_split_sizes()
            self._persist_split()
            if announce:
                self.statusBar().showMessage(
                    f"{SPLIT_LABELS[orientation]}：拖中间分隔条调比例，"
                    "地址栏只控制主窗格；副窗格是独立视图，"
                    "不与原标签共享滚动/表单状态", 8000)

        def _split_url_changed(self, url):
            if self.split_layout.get("open"):
                self.split_layout["secondary_url"] = url
                self._persist_split()

        def _apply_split_sizes(self):
            if self._split_pane is None:
                return
            orient = self.split_layout.get("orientation", "horizontal")
            total = self._splitter.width() if orient == "horizontal" \
                else self._splitter.height()
            if total <= 0:
                total = 1200 if orient == "horizontal" else 800
            first, second = split_sizes(
                total, self.split_layout.get("ratio", 0.5))
            self._splitter.setSizes([first, second])

        def _on_splitter_moved(self, pos, index):
            if self._split_pane is None:
                return
            sizes = self._splitter.sizes()
            if len(sizes) == 2 and sum(sizes) > 0:
                self.split_layout = split_set_ratio(
                    self.split_layout, sizes[0] / sum(sizes))
                self._persist_split()

        def swap_split(self):
            if self._split_view is None:
                return
            primary = self._view()
            if primary is None:
                return
            self.split_layout = split_swap(self.split_layout)
            sec_url = self._split_view.url().toString()
            pri_url = primary.url().toString()
            self._load(primary, sec_url)
            self._load(self._split_view, pri_url)
            self._apply_split_sizes()
            self._persist_split()
            self.statusBar().showMessage("两窗格已交换（各自重新加载）",
                                         5000)

        def close_split(self, restore=True):
            if self._split_pane is None:
                if restore:
                    self.statusBar().showMessage("当前没有分屏", 4000)
                return
            result = split_close(self.split_layout)
            self.split_layout = result["layout"]
            pane, view = self._split_pane, self._split_view
            self._split_pane = self._split_view = None
            pane.setParent(None)
            pane.deleteLater()
            if view is not None:
                view.deleteLater()
            self._splitter.setOrientation(Qt.Orientation.Horizontal)
            self._persist_split()
            if restore:
                for url in result["restore_urls"]:
                    if url and not url.startswith("about:"):
                        self.new_tab(url)
                self.statusBar().showMessage(
                    "分屏已关闭，副窗格已恢复为标签", 5000)

        def _persist_split(self):
            if not self.private:
                layout = dict(self.split_layout)
                if layout.get("open"):
                    layout["primary_url"] = self._current_url() or HOME_URL
                self.store.set_setting("split_layout", layout)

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
            prefs = normalize_reader_prefs(
                self.store.get_setting("reader_prefs", {}))

            def done(html_text):
                result = extract_readable(html_text or "", prefs)
                if result["chars"] < 100:
                    QMessageBox.information(
                        self, "阅读模式",
                        "没抽到足够正文（页面可能靠脚本渲染）。")
                    return
                tab = self.new_tab()
                tab.setHtml(result["html"], v.url())
                self.statusBar().showMessage(
                    f"阅读模式：约{result['chars']}字，预计"
                    f"{result['reading_minutes']}分钟（主题"
                    f"{prefs['theme']}，设置里可改字号/主题）", 6000)
            v.page().toHtml(done)

        def hide_element_dialog(self):
            """手动元素隐藏（学 uBO 拾取器）：填选择器存为本站规则，
            立即注入并持久化到 custom-rules.txt。非点选拾取，如实说明。"""
            host = self._current_host()
            sel, ok = QInputDialog.getText(
                self, "隐藏本站元素",
                f"站点 {host or '（通用）'} 要隐藏的元素 CSS 选择器"
                "（如 .ad-banner、#popup）：")
            if not ok or not sel.strip():
                return
            try:
                rule = make_hide_rule(host, sel)
                added = add_custom_rule(self.store.dir, rule)
            except ValueError as exc:
                QMessageBox.warning(self, "隐藏元素", str(exc)); return
            self.blocker.add_rule(rule)
            v = self._view()
            if v:
                css = self.blocker.cosmetic_css(v.url().toString())
                if css:
                    v.page().runJavaScript(
                        "(()=>{const s=document.createElement('style');"
                        f"s.textContent={css!r};"
                        "document.head&&document.head.appendChild(s)})()")
            self.statusBar().showMessage(
                ("已添加隐藏规则 " if added else "规则已存在 ") + rule, 8000)

        def find_dialog(self):
            text, ok = QInputDialog.getText(self, "查找", "在页面中查找：")
            if ok and text and self._view():
                self._view().findText(text)

        def shield_dialog(self):
            """Shields 站点防护面板（学 Brave/Firefox/uBO）：本站计数与
            被拦域名、全局/本站等级、指纹开关、例外名单。"""
            self._flush_shield_stats()
            host = self._current_host()
            stats = self.blocker.site_stats(host)
            level = self.blocker.effective_level(host)
            dlg = QDialog(self)
            dlg.setWindowTitle("🛡 Shields 站点防护")
            dlg.resize(560, 640)
            lay = QVBoxLayout(dlg)
            top_hosts = "、".join(f"{h}×{n}" for h, n in stats["hosts"][:8])
            lay.addWidget(QLabel(
                f"当前站点：{host or '—'}　本站等级："
                f"{SHIELD_LEVEL_LABELS[level]}\n"
                f"本次会话本站已拦 {stats['total']} 个请求"
                f"（全部站点 {self.blocker.blocked_count}；"
                "计数按当前标签近似归属，后台标签可能算到当前站）\n"
                f"被拦域名：{top_hosts or '暂无'}"))
            lay.addWidget(QLabel("全局防护等级："))
            combo_level = QComboBox()
            for lv in SHIELD_LEVELS:
                combo_level.addItem(
                    f"{lv}（{SHIELD_LEVEL_LABELS[lv]}）", lv)
            combo_level.setCurrentIndex(
                list(SHIELD_LEVELS).index(self.blocker.level))
            lay.addWidget(combo_level)
            lay.addWidget(QLabel(
                "标准=内置清单+订阅+自定义规则；严格=再拦指纹/会话回放"
                "域名、第三方剥 Cookie/Referer、跟踪参数多剥一层"
                "（可能弄坏跨站登录嵌入）；关闭=全部放行。"))
            lay.addWidget(QLabel(f"本站例外（{host or '无站点'}）："))
            combo_site = QComboBox()
            combo_site.addItem("跟随全局", "default")
            for val in ("allow", "standard", "strict"):
                combo_site.addItem(
                    f"{val}（{SHIELD_SITE_LABELS[val]}）", val)
            cur_site = self.blocker.site_exceptions.get(host, "default")
            combo_site.setCurrentIndex(
                ["default", "allow", "standard", "strict"].index(cur_site))
            combo_site.setEnabled(bool(host))
            lay.addWidget(combo_site)
            chk_fp = QCheckBox("指纹防护（全局）")
            chk_fp.setChecked(self.blocker.fingerprint)
            lay.addWidget(chk_fp)
            lay.addWidget(QLabel("本站指纹防护："))
            combo_fp = QComboBox()
            combo_fp.addItems(["跟随全局", "开", "关"])
            cur_fp = self.blocker.site_fingerprint.get(host)
            combo_fp.setCurrentIndex(
                0 if cur_fp is None else 1 if cur_fp else 2)
            combo_fp.setEnabled(bool(host))
            lay.addWidget(combo_fp)
            note = QLabel(FINGERPRINT_HONEST_NOTE)
            note.setWordWrap(True)
            lay.addWidget(note)
            exceptions = "；".join(
                f"{h}={v}" for h, v in
                sorted(self.blocker.site_exceptions.items()))
            lay.addWidget(QLabel(f"全部站点例外：{exceptions or '无'}"))
            sub_info = "；".join(
                f"{k}: {v['network'] + v['exception']} 条"
                for k, v in getattr(self, "_sub_stats", {}).items())
            lay.addWidget(QLabel(
                "规则订阅（EasyList/EasyPrivacy，ABP 子集，"
                "scriptlet 不支持，弱于完整 uBlock Origin）：\n"
                + (sub_info or "尚未导入")))
            btn_update = QPushButton("更新已知订阅（EasyList+EasyPrivacy）")
            btn_update.clicked.connect(
                lambda: (dlg.accept(), self.update_subscriptions()))
            lay.addWidget(btn_update)
            btn_import = QPushButton("导入本地规则文件…")
            btn_import.clicked.connect(
                lambda: (dlg.accept(), self.import_rules_file()))
            lay.addWidget(btn_import)
            lay.addWidget(QLabel(
                "自定义规则（每行一条，如 ||ads.example.com^）："))
            edit = QTextEdit("\n".join(
                self.store.get_setting("custom_rules", [])))
            lay.addWidget(edit)
            btn = QPushButton("保存并刷新页面")
            lay.addWidget(btn)

            def save():
                self.blocker.set_level(combo_level.currentData())
                if host:
                    set_site_exception(
                        self.blocker, host, combo_site.currentData())
                    fp_choice = combo_fp.currentIndex()
                    if fp_choice == 0:
                        self.blocker.site_fingerprint.pop(host, None)
                    else:
                        self.blocker.site_fingerprint[host] = fp_choice == 1
                self.blocker.fingerprint = chk_fp.isChecked()
                save_shield_settings(self.store, self.blocker)
                rules = [r.strip() for r in
                         edit.toPlainText().splitlines() if r.strip()]
                self.store.set_setting("custom_rules", rules)
                for r in rules:
                    self.blocker.add_rule(r)
                self._refresh_shield_button()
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
                        "hide_element": self.hide_element_dialog,
                        "translate": self.translate_page,
                        "screenshot": self.screenshot,
                        "vertical_tabs": self.toggle_vertical,
                        "sleep_tabs": lambda: self.sleep_inactive(),
                        "shield": self.shield_dialog,
                        "new_space": self.create_space_dialog,
                        "spaces": self.spaces_dialog,
                        "split_right": lambda: self.toggle_split(
                            "horizontal"),
                        "split_bottom": lambda: self.toggle_split(
                            "vertical"),
                        "close_split": lambda: self.close_split(
                            restore=True),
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
                msgs = []; _ok = 0
                for sub in KNOWN_SUBSCRIPTIONS:
                    try:
                        text = fetch_subscription(sub["url"], require_header=True)
                        cache_subscription(self.store.dir, sub["name"], text)
                        _ok += 1
                        msgs.append(f"{sub['name']} 已下载")
                    except Exception as exc:
                        msgs.append(f"{sub['name']} 失败：{exc}")
                if _ok:
                    import time as _time
                    self.store.set_setting("subscription_last_update",
                                           _time.time())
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
            lay.addWidget(QLabel("Shields 全局防护等级："))
            shield_combo = QComboBox()
            for lv in SHIELD_LEVELS:
                shield_combo.addItem(
                    f"{lv}（{SHIELD_LEVEL_LABELS[lv]}）", lv)
            shield_combo.setCurrentIndex(
                list(SHIELD_LEVELS).index(self.blocker.level))
            lay.addWidget(shield_combo)
            chk_fp = QCheckBox("指纹防护（有限，见 Shields 面板说明）")
            chk_fp.setChecked(self.blocker.fingerprint)
            lay.addWidget(chk_fp)
            _rp = normalize_reader_prefs(
                self.store.get_setting("reader_prefs", {}))
            lay.addWidget(QLabel("阅读模式主题 / 字号："))
            reader_theme = QComboBox()
            for _k, _v in (("light", "浅色"), ("sepia", "护眼米黄"),
                           ("dark", "深色")):
                reader_theme.addItem(_v, _k)
            reader_theme.setCurrentIndex(
                ["light", "sepia", "dark"].index(_rp["theme"]))
            lay.addWidget(reader_theme)
            reader_font = QComboBox()
            reader_font.addItems(["14", "16", "18", "20", "22", "24", "28"])
            reader_font.setCurrentText(str(_rp["font_size"]))
            lay.addWidget(reader_font)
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
                self.blocker.set_level(shield_combo.currentData())
                self.blocker.fingerprint = chk_fp.isChecked()
                save_shield_settings(self.store, self.blocker)
                self._refresh_shield_button()
                _old = normalize_reader_prefs(
                    self.store.get_setting("reader_prefs", {}))
                _old.update(theme=reader_theme.currentData(),
                            font_size=int(reader_font.currentText()))
                self.store.set_setting("reader_prefs", _old)
                dlg.accept()
            btn.clicked.connect(save)
            dlg.exec()

        def about_dialog(self):
            QMessageBox.information(
                self, "关于小狗浏览器",
                f"小狗浏览器 v{__version__}\n"
                "渲染内核：Qt WebEngine（Chromium 系），非自研内核。\n"
                "自有实现：标签/固定/恢复、Shields 站点防护、空间 "
                "Spaces、分屏、拦截规则引擎、书签/历史/下载、阅读模式、"
                "会话恢复。\n"
                "短板：无扩展生态、无账号同步、拦截弱于 uBlock Origin、"
                "指纹防护有限（非内核级）、空间不隔离 Cookie/登录态、"
                "分屏仅两窗格且副窗格独立视图、无 DRM 视频保证。"
                "无广告、无捆绑、无会员。")

        def closeEvent(self, event):
            if not self.private:
                self._flush_shield_stats()
                self._persist_spaces()
                self._persist_split()
                # 兼容旧版会话：存当前空间标签
                self.store.save_session(
                    self.spaces.current()["tabs"])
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
