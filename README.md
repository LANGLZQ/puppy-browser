# 小狗浏览器 puppy-browser

干净无广告的桌面浏览器：广告/跟踪拦截默认开、多标签、书签/历史/下载、
阅读模式、无痕窗口。无广告、无捆绑、无资讯弹窗。

> **诚实说明**：渲染内核是 Qt WebEngine（Chromium 系，PySide6），
> 不是自研内核；界面、标签、拦截引擎、数据存储是自有实现。
> 无扩展生态、无账号同步、DRM 视频不保证、拦截弱于完整 uBlock Origin。

## 功能（v1.1.0）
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
```
Linux 还需系统库 libEGL 等（`sudo apt install libegl1 libgl1`）。
数据目录默认 `~/.puppy-browser`（可用环境变量 `PUPPY_BROWSER_HOME` 改）。

## 打包
```bash
pip install pyinstaller
python build.py   # dist/puppy-browser（WebEngine 体积大，属正常）
```
GitHub Actions 三平台（Windows/macOS/Ubuntu）自动测试+打包。

## 路线图
- v1.2：分屏、工作区、更强 cosmetic/scriptlet 子集、订阅定时更新
- v1.3：阅读模式增强、本地词典翻译、元素拾取隐藏
- v2.0：安卓版、工作台内嵌
