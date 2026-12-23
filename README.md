# 小狗浏览器 puppy-browser

干净无广告的桌面浏览器：广告/跟踪拦截默认开、多标签、书签/历史/下载、
阅读模式、无痕窗口。无广告、无捆绑、无资讯弹窗。

> **诚实说明**：渲染内核是 Qt WebEngine（Chromium 系，PySide6），
> 不是自研内核；界面、标签、拦截引擎、数据存储是自有实现。
> 无扩展生态、无账号同步、DRM 视频不保证、拦截弱于完整 uBlock Origin。

## 功能（v1.3.0）
- **多标签**：新建/关闭/恢复关闭（Ctrl+Shift+T）、固定标签（右键）、
  拖动排序、Ctrl+1~9 切换、会话恢复（重启找回标签，含固定状态）
- **地址栏**：网址直达 / 搜索词走搜索引擎，默认**小狗搜索**
  （本地 puppy-search，127.0.0.1:8765），可切 Bing/百度/DuckDuckGo/
  Google；书签+历史智能建议；跟踪参数自动清理（utm/fbclid 等）
- **广告/跟踪拦截**：内置精选清单（约 100 个广告/跟踪域名）默认开，
  盾牌按钮看已拦数量、本站放行、自定义规则（ABP 子集：
  `||域名^`、`@@例外`、`##元素隐藏`、hosts 格式、通配符、正则），
  规则文件放数据目录 `custom-rules.txt` 自动加载；主框架永不拦截
- **书签/历史/下载**：星标收藏、搜索、书签 HTML 导入导出；
  历史搜索/清空；下载管理（同名不覆盖、进度与状态记录）
- **隐私**：无痕窗口（不记历史、不存会话、独立存储）、
  密码字段只提醒**不保存明文**（请用小狗工作台密码箱）
- **阅读模式**：抽正文去导航/广告，干净排版（简易启发式，
  脚本渲染的页面可能抽不到）
- **界面**：深/浅色、主页无信息流、快捷键齐全
  （Ctrl+T/W/L/R/D/H/J/F、Ctrl+Shift+N 无痕、F11 全屏、Ctrl± 缩放）
- **垂直标签+分组（v1.1）**：菜单/设置切换垂直标签栏；标签右键
  设置分组（如 工作/学习），重启恢复保留
- **命令面板（v1.1）**：Ctrl+K 一个入口搜标签/书签/历史/命令，
  支持 `tab:`/`bookmark:`/`history:`/`command:` 前缀
- **规则订阅（v1.1）**：盾牌里更新 EasyList/EasyPrivacy 或导入本地
  规则文件，缓存后启动自动装载；scriptlet/程序化隐藏不支持会统计跳过
- **站点权限（v1.1）**：摄像头/麦克风/通知/定位/剪贴板默认拒绝，
  弹窗可允许/拒绝并按站记住，菜单里可改可清
- **标签休眠（v1.1）**：手动或闲置自动休眠省内存（默认30分钟，
  设置可改/关），固定/当前/出声标签不休眠，切回自动恢复
- **截图/翻译/通知（v1.1）**：Ctrl+Shift+S 整页截图存下载目录；
  🌐 翻译打开公开翻译页（网址会发给翻译服务，非本地翻译，
  内网页不翻译）；下载完成/中断有状态栏+托盘通知
- **Shields 站点防护面板（v1.2，学 Brave/Firefox/uBO）**：盾牌按钮
  显示本站已拦数，面板看被拦域名、设全局等级（关闭/标准/严格）与
  站点例外（允许放行/标准/严格，最具体域名优先）、指纹防护开关
  （全局+本站）。严格=额外拦指纹/会话回放域名、第三方请求剥
  Cookie/Referer、跟踪参数多剥一层（可能弄坏跨站登录嵌入）。
  **指纹防护有限**：DNT/Sec-GPC 信号头 + 加载后注入脚本归一化
  hardwareConcurrency/deviceMemory、Canvas 微噪声、遮蔽 WebGL
  显卡字符串；非内核级随机化，早期脚本可能已读走真实值，
  不能保证不被指纹识别。计数按当前标签近似归属（后台标签的请求
  可能算到当前站）；累计统计在打开面板/关闭时落盘，是近似值
- **空间 Spaces（v1.2，学 Arc/Zen）**：空间栏建/删/改名/切换，
  每空间独立标签集+颜色/图标，切换只显示该空间标签（垂直/横向
  标签栏都联动），标签右键可移到其他空间，重启按空间恢复
  （非当前空间切入时才加载）。**不隔离 Cookie/登录态**（共用一个
  浏览器配置，同一站点各空间登录态相同，不如 Arc profile/Zen
  container）；无痕窗口不读写空间
- **分屏（v1.2，学 Arc/Zen/Vivaldi/Edge）**：Ctrl+Shift+D 左右
  分屏、菜单/分屏按钮右键上下分屏，拖分隔条调比例（0.2–0.8），
  交换窗格，关闭时副窗格恢复为普通标签，分屏状态重启恢复。
  诚实边界：仅两窗格（无三窗格/网格）；副窗格是独立视图加载
  网址，不与原标签共享滚动/表单状态；地址栏只控制主窗格，
  副窗格用自带小工具栏后退/前进/刷新

- **阅读偏好（v1.3，学 Firefox Reader/Brave Speedreader/Vivaldi）**：
  主题浅色/护眼米黄/深色、字号/行距/栏宽/衬线无衬线（设置页改主题字号，
  CLI reader --theme/--font-size/--width/--serif），大纲+预计阅读时长
- **元素隐藏规则（v1.3，学 uBlock Origin 拾取器）**：命令面板「隐藏本站
  元素」手写 CSS 选择器（非点选拾取，如实说明），校验拒绝不安全选择器，
  存 custom-rules.txt 立即注入；CLI hide-rule list/add/remove；
  选择器生成逻辑 build_selector（id 优先、类名转义）
- **cosmetic 例外 #@#（v1.3，学 EasyList/uBO）**：`example.com#@#.ad`
  让该站不隐藏 .ad，与规则先后无关；订阅统计计入 exception
- **订阅到期更新（v1.3）**：解析 Expires 间隔、默认 24h，GUI 启动时
  有缓存且到期自动后台更新，CLI subscriptions due / update --if-due；
  设置 subscription_interval_hours=0 关闭

## 运行
```bash
pip install -r requirements.txt   # PySide6>=6.5,<6.9（含 Qt WebEngine）
python puppy_browser.py           # 启动
python puppy_browser.py open github.com
python puppy_browser.py resolve "小狗 浏览器"
python puppy_browser.py block-test https://doubleclick.net/ad.js
python puppy_browser.py reader page.html
python puppy_browser.py subscriptions list|update|import rules.txt
python puppy_browser.py permissions list|set example.com camera deny|clear
python puppy_browser.py palette 截图
python puppy_browser.py translate-url https://example.com/
python puppy_browser.py shields show example.com
python puppy_browser.py shields set-level strict
python puppy_browser.py shields set-site example.com allow
python puppy_browser.py shields fingerprint off
python puppy_browser.py shields stats
python puppy_browser.py spaces list|create 工作 --color 绿 --icon 💼
python puppy_browser.py spaces switch 工作
python puppy_browser.py spaces rename 工作 上班
python puppy_browser.py spaces delete 上班
python puppy_browser.py split show|set right example.com 0.6|clear
python puppy_browser.py reader page.html --theme sepia --serif
python puppy_browser.py hide-rule add example.com .ad-banner
python puppy_browser.py hide-rule list
python puppy_browser.py subscriptions due
python puppy_browser.py subscriptions update --if-due
```
CLI 改的是持久设置：正在运行的 GUI 不会实时刷新，重启生效
（空间切换/分屏在 GUI 里用空间栏/菜单即时生效）。
Linux 还需系统库 libEGL 等（`sudo apt install libegl1 libgl1`）。
数据目录默认 `~/.puppy-browser`（可用环境变量 `PUPPY_BROWSER_HOME` 改）。

## 打包
```bash
pip install pyinstaller
python build.py   # dist/puppy-browser（WebEngine 体积大，属正常）
```
GitHub Actions 三平台（Windows/macOS/Ubuntu）自动测试+打包。

## 路线图
- v1.4：scriptlet 安全子集评估、本地词典翻译、点选元素拾取（现为手写
  选择器）、空间 Cookie 隔离（多 profile 评估）、阅读模式图片保留
- v2.0：安卓版、工作台内嵌
