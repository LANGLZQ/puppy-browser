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
