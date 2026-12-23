# 小狗浏览器调研记录（2026-12-22）

## 搜索来源
- 网页横评：SoftFolioz《7 Next-Gen Browsers Worth Switching To》、
  HearSmart《10 Best Web Browsers of 2026》、Proton Blog 私密浏览器实测、
  The Computer Manual / iTechGuides 2026 替代浏览器对比；
  国内：电脑常用十大浏览器对比（夸克/360极速）、360极速 vs QQ 浏览器实测。
- GitHub 生态：gargoyle-coder/fjord_browser（PyQt6+QtWebEngine 自有
  过滤引擎）、SubhrajitSain/Minium（PySide6+QtWebEngine 隐私浏览器）、
  WebWalker3D/Shroudbyte（网络层拦截+跟踪参数清理+cosmetic 注入）、
  n4n0GH/Kite（Brave 引擎+EasyList/uBO 清单）、qutebrowser +
  python-adblock（Brave adblock-rust）、LuckyD Browser 发布说明
  （主框架请求永不拦截的教训）。

## 学到的优点 → 落地
- **Brave**：拦截默认开、开箱即用 → 内置精选清单默认启用，盾牌按钮
  显示已拦数量、可本站放行。不学 Rewards/加密钱包/赞助内容。
- **Arc/Zen**：标签组织、固定标签、平静界面 → 固定标签、标签右键菜单、
  Ctrl+1~9 切换。不学账号体系（Arc 已停服的教训：本地优先）。
- **Vivaldi**：高度可定制、快捷键齐全、内置工具 → 快捷键全套、
  深/浅色、设置集中。不学邮件/日历全家桶。
- **Firefox**：阅读模式、跟踪保护、独立引擎 → 阅读模式正文提取、
  跟踪参数清理。引擎我们用 Qt WebEngine（Chromium 系），非 Gecko。
- **uBlock Origin**：规则清单、元素隐藏、例外规则 → ABP 子集引擎
  （||域名^、@@例外、##隐藏、hosts、通配符、正则）+ 自定义规则 +
  可导入清单文件。诚实：无 scriptlet/程序化隐藏，弱于完整 uBO。
- **夸克**：干净无资讯弹窗、拦截强 → 主页无信息流、无弹窗。
  不学网盘/AI 捆绑。**360极速**：轻量启动快 → 界面做减法；
  不学广告与全家桶（用户明确不要 360 式）。
- **Shroudbyte/Fjord**：QWebEngineUrlRequestInterceptor 网络层拦截、
  跟踪参数剥离、cosmetic CSS 注入 → 同路线实现。
- **LuckyD 教训**：拦截主框架导航会整页崩 → 主框架永不拦截。

## 诚实边界
- 渲染内核是 Qt WebEngine（Chromium 系），**不是自研内核**；
  界面与浏览器功能层是自有实现。
- 无扩展生态（不能装 Chrome/Firefox 插件）、无账号同步、
  DRM（Widevine）视频不保证能播、拦截效果弱于 uBlock Origin。
- 密码不保存（更不存明文），引导用小狗工作台密码箱。

## v1.1.0 追加调研（2026-12-22）
### 搜索来源
- 多标签横评：taboverview.com《Best browser for lots of tabs in 2026》
  （https://taboverview.com/compare/best-browser-for-tabs）、
  thetabextension.com《Best Browser for Multiple Tabs》
  （https://thetabextension.com/blog/best-browsers-tab-management-2026）、
  superchargebrowser.com《Arc-Like Chromium Browsers Compared》
  （https://www.superchargebrowser.com/library/open-source-chromium-arc-like-browsers-2026/）
- uBlock/EasyList：github.com/easylist/easylist（EasyList/EasyPrivacy/
  Fanboy 清单）、codegenes.net uBlock Origin 指南（清单订阅、cosmetic、
  scriptlet、元素拾取）
- qutebrowser：github.com/qutebrowser/qutebrowser 命令文档
  （:adblock-update、命令补全、hint 模式）
- Firefox 权限：support.mozilla.org 摄像头/麦克风权限与 Permissions
  Manager（按站点 allow/block/ask、记住决定）
- 夸克：k73 夸克介绍（网页翻译、截图、阅读模式、后台标签冻结；
  只作功能参考，不学网盘/AI/账号捆绑）
- GitHub 同类：SubhrajitSain/Minium（PySide6+QtWebEngine、tab
  unloading 省内存、固定标签）、ek15072809/Tema_Q-Browser
  （PySide6 权限弹窗、右键标签菜单；不学其 AI 侧边栏）

### 逐家抽优点 → v1.1.0 落地（只学优点，不学广告/账号/会员）
- **Brave**：垂直标签+拦截默认开 → 垂直标签栏开关；不学 Rewards/钱包。
- **Arc**：侧边栏标签、Spaces、命令栏、闲置标签自动归档 →
  垂直标签+标签分组+Ctrl+K 命令面板+标签休眠；不学账号（停服教训）。
- **Zen**：垂直标签、工作区、卸载标签/空间 → 分组+休眠；本地优先。
- **Vivaldi**：Quick Commands（F2，tab:/bookmark: 前缀）、标签堆叠、
  Tab Hibernation → 命令面板前缀过滤、分组、手动/自动休眠。
- **Firefox**：垂直标签、阅读模式、本地翻译、站点权限按站记住 →
  站点权限管理（默认拒绝可改判）；翻译我们只能开公开翻译页，
  诚实弱于 Firefox 本地翻译。不学账号同步。
- **uBlock Origin/EasyList**：清单订阅、cosmetic、例外规则 →
  EasyList/EasyPrivacy 订阅更新+本地文件导入+统计（网络/隐藏/跳过），
  域名后缀索引保证数万规则不卡、通用隐藏规则封顶注入；
  诚实：无 scriptlet/程序化隐藏，弱于完整 uBO。
- **夸克**：网页翻译、网页截图、后台标签冻结、干净主页 →
  翻译入口、整页截图、标签休眠；不学网盘/AI/会员。
- **qutebrowser**：命令补全、键盘优先、adblock-update →
  Ctrl+K 命令面板、CLI subscriptions/palette/permissions 子命令。
- **Minium（GitHub）**：tab unloading 省内存、固定标签 →
  休眠占位页+切回自动恢复，出声/固定/当前标签不休眠。

## v1.2.0 追加调研（2026-12-22）
### 搜索来源
- Brave Shields：support.brave.app《How do I use Shields while
  browsing?》（https://support.brave.app/hc/en-us/articles/360022806212-How-do-I-use-Shields-while-browsing，
  面板结构：Shields Up/Down、域名+拦截计数、Standard/Aggressive、
  脚本/Cookie/指纹分项）、Brave 隐私设置指南（Aggressive 拦第一方
  广告、指纹随机化 canvas/audio/fonts、按站点调高）
- Arc：中文维基 Arc 浏览器条目（Spaces 主题/配置分组、Split View
  最多四标签、Air Traffic Control 路由）、hackdesign Arc 介绍
  （Space 颜色主题、Ctrl+Shift+D 分屏、可拖拽调宽/交换）、
  byearc.com Arc 功能清单（Spaces 每空间固定/打开标签、Split View
  右/下窗格+布局翻转；Arc 2026-12-22 停服——本地优先教训再确认）
- Zen/Firefox：taboverview Zen vs Firefox（Zen Spaces 带 container、
  分屏最多四标签；Firefox 垂直标签/标签组/两标签分屏）、
  zenbrowser.net 功能页（Spaces 独立标签集、侧边栏底部切换）
- Firefox ETP：support.mozilla.org 增强跟踪保护（盾牌面板、拦截
  计数、Standard/Strict/Custom、按站点关保护）与指纹防护说明
  （已知指纹脚本拦截 + 疑似指纹信号归一化，Strict/无痕更强）
- uBlock Origin：github.com/gorhill/uBlock Wiki 动态过滤指南
  （弹窗按域计数、allow/noop/block 覆盖静态规则、全局/本地两列）
- 分屏横评：tabsurface 分屏对比（Chrome/Edge/Firefox/Brave 两页、
  Vivaldi 平铺无上限/网格）、Vivaldi 7.8 发布文（拖拽平铺、链接
  在平铺标签打开）、Edge 分屏（两页一标签、关闭/分离恢复）
- GitHub 同类：SubhrajitSain/Minium（PySide6+QtWebEngine、多源
  拦截、tab unloading）、ek15072809/Tema_Q-Browser（PySide6、
  DevTools 右侧分屏可调宽、offscreen 冒烟测试套件）、
  gasanache/brave-shields-extension（按站 Standard/Aggressive、
  分桶计数、徽章总数——只学面板组织，不抄代码）

### 逐家抽优点 → v1.2.0 落地（只学优点自写，不学广告/账号/会员）
- **Brave Shields**：按站点面板（域名+计数+分项开关）、Up/Down、
  Standard/Aggressive 分级 → Shields 面板：本站已拦数+被拦域名
  列表、全局关闭/标准/严格、站点例外允许/标准/严格；严格对应
  Aggressive 思路（多拦一层）。不学 Rewards/钱包/VPN。
  没做到：Brave 的内核级指纹随机化（canvas/audio/fonts 全信号）——
  我们只有信号头+加载后注入归一化，面板明说有限。
- **Firefox ETP**：盾牌计数、Standard/Strict、坏站只关本站 →
  等级命名与站点例外同思路；指纹分已知脚本（严格域名表）+
  信号归一化（注入脚本）两层，弱于 Firefox 内核实现，明说。
- **uBlock Origin**：弹窗按域计数、allow/block 覆盖静态规则 →
  面板被拦域名×次数、站点 allow 例外覆盖全部规则、strict 覆盖
  全局关闭。没做到：动态过滤矩阵（按资源类型×域名 noop/block）、
  scriptlet——仍是 ABP 子集，弱于完整 uBO。
- **Arc**：Spaces（独立标签集+颜色/图标+快捷切换）、Split View
  （左右/上下、调宽、交换）→ 空间栏+每空间标签集+颜色图标、
  两窗格分屏+比例+交换+关闭恢复。不学账号（停服教训）；没做到：
  每空间独立 profile（Cookie/登录隔离）、四窗格、Air Traffic
  Control 链接路由、Boosts/Easel。
- **Zen**：Spaces 侧边栏切换、垂直标签+空间联动、分屏 →
  切换空间只显示该空间标签（垂直/横向都联动）。没做到：container
  隔离、Essentials、Glance、四窗格网格。
- **Vivaldi/Edge**：平铺比例可调、Edge 关闭分屏分离为标签 →
  分隔条拖拽调比例（0.2–0.8 钳制）、关闭副窗格恢复为标签。
  没做到：Vivaldi 无上限平铺/网格/自定义布局。
- **Minium/Tema_Q（GitHub）**：同栈（PySide6+QtWebEngine）证明
  分屏窗格与 offscreen 冒烟可行 → QSplitter 真渲染副窗格、
  本版用 offscreen 真跑 GUI 自检。不抄其代码/AI 侧边栏。

### v1.2.0 没做/诚实短板
- 指纹防护非内核级：注入在页面加载完成后，早期脚本可能已读走
  真实值；字体/屏幕/时区等信号未归一化；DNT/Sec-GPC 只是信号，
  不守规矩的站点可忽略。不能保证不被指纹识别。
- 拦截计数按当前标签近似归属：拦截器拿不到请求所属标签，后台
  标签的请求可能算到当前站；累计统计打开面板/关闭时才落盘。
- 严格模式剥第三方 Cookie 头是置空发送（Qt 拦截器无删头 API），
  跨站登录嵌入/评论框可能失效——严格模式的明确取舍。
- 空间不隔离 Cookie/登录态/历史（共用一个 Qt profile）；
  CLI 改空间/防护/分屏后运行中的 GUI 不实时刷新，重启生效。
- 分屏仅两窗格；副窗格独立视图，不与原标签共享滚动/表单/媒体
  状态，交换窗格会各自重新加载；地址栏只控制主窗格。
- 仍无扩展生态/账号同步/DRM 保证；拦截弱于完整 uBlock Origin。

---
# v1.3.0 早轮调研（2026-12-23，browser.search 实查，只学思路不抄代码）
来源：2026 垂直标签横评（bestsmartbrowsers/taboverview：Chrome 2026-04
跟进、Arc 2026-12-22 停服、Zen/Firefox/Brave/Vivaldi 现状）、Arc 替代
横评（hopkey/upfynd/howtogeek）、uBlock Origin 1.78 发布（starstruk/
GitHub Wiki 基础过滤语法：cosmetic/元素拾取器/动态过滤）、Firefox
Reader View 官方支持页、Brave Speedreader/Vivaldi Reader 对比
（techidea/webbrowserdirectory/boldlyweb）、Chrome vs Edge 2026 横评
（app-duo：休眠标签/阅读模式）、GitHub 同类 Minium（PySide6 同栈）/
qutebrowser（键盘驱动）。
| 对象 | 抽的优点 | 落地 |
|---|---|---|
| Firefox Reader View | 字号/栏宽/行距/浅深护眼主题/朗读 | 阅读偏好四项+大纲+时长（朗读未做） |
| Brave Speedreader | 字体/缩放/背景、按站默认 | 主题/字号偏好持久化 |
| Vivaldi Reader | 字体/字号/栏宽/行高/主题 | 同上，设置页入口 |
| uBlock Origin 1.78 | 元素拾取器生成 cosmetic 规则、#@# 例外、规则安全 | 手写选择器隐藏+校验+持久化、#@# 例外、build_selector |
| EasyList | Expires 更新频率、例外规则 | Expires 解析+到期自动更新 |
| Arc/Zen/Brave/Vivaldi/Edge/Chrome | Spaces/垂直标签/分屏已在 v1.2；Arc 停服=本地优先 | 保持本地数据；本轮不重复做 |
| Minium/qutebrowser（GitHub） | 同栈可行性、键盘命令面 | 命令面板加隐藏元素命令 |
没做：scriptlet 执行（安全面大，只统计跳过）、点选拾取（现手写选择器）、
阅读朗读/图片保留、空间 Cookie 隔离、本地词典翻译。不学账号同步/
会员/AI 侧边栏/广告。代码全自写，未复制 uBO(GPL) 等任何代码。
