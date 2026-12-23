# 更新日志

## v1.3.0（2026-12-23 早轮）
广搜 Brave/Arc(2026-12-22 停服)/Zen/Firefox/Vivaldi/Edge/Chrome/夸克/
uBlock Origin 1.78/EasyList 与 GitHub 同类（Minium/qutebrowser）逐家抽
优点落地（见 RESEARCH.md 本轮追加）：
- 阅读模式偏好：主题（浅/护眼/深）/字号/行距/栏宽/字体族，设置页可改，
  大纲+预计阅读时长；CLI reader 新增 --theme/--font-size/--width/--serif。
- 元素隐藏规则：命令面板手写选择器隐藏本站元素（校验+持久化+立即注入），
  CLI hide-rule list/add/remove，build_selector 生成逻辑。
- cosmetic 例外 #@# 解析与生效（先后无关），订阅统计计 exception。
- 订阅到期：Expires 解析、默认 24h 到期 GUI 启动自动后台更新、
  CLI subscriptions due/update --if-due，可设置关闭。
- 修复：单字标题被阅读模式丢弃；订阅更新全部失败时不记更新时间。
- 测试 45 → 51 个全过；CLI 真跑 reader/hide-rule/subscriptions due；
  本机无 PySide6，GUI 仅 py_compile 检查，未做真机 GUI 验证（如实说明）。

## v1.2.0（2026-12-22）
广搜 Brave Shields/Arc Spaces+分屏/Zen/Firefox ETP/uBlock Origin/
Vivaldi 平铺/Edge 分屏与 GitHub 同类（Minium/Tema_Q 等）逐家抽优点
落地（见 RESEARCH.md v1.2 追加节）：
- Shields 站点防护面板：盾牌按钮显示本站已拦数，面板看被拦域名；
  全局等级关闭/标准/严格 + 站点例外（允许/标准/严格，最具体域名
  优先，旧白名单自动迁移为 allow）；严格额外拦指纹/会话回放域名、
  第三方剥 Cookie/Referer、跟踪参数多剥一层；指纹防护开关
  （全局+本站）：DNT/Sec-GPC 头 + 加载后注入归一化脚本，诚实标注
  非内核级、不能保证不被指纹识别；累计拦截统计落盘（近似）
- 空间 Spaces：空间栏建/删/改名/切换/颜色/图标，每空间独立标签集，
  切换只显示该空间标签（垂直标签联动），标签右键移空间，重启按
  空间恢复（非当前空间切入才加载）；不隔离 Cookie/登录态（明说）
- 分屏：Ctrl+Shift+D 左右、菜单上下，拖分隔条调比例、交换窗格、
  关闭恢复为标签、状态重启恢复；仅两窗格，副窗格独立视图不共享
  滚动/表单，地址栏只控制主窗格（明说）
- CLI 新增 shields/spaces/split 子命令，block-test 支持 --level
  并装载已保存 Shields 设置；命令面板新增空间/分屏命令
- UI：空间栏颜色标记当前空间、盾牌按钮按等级变色/描边、分屏
  分隔条高亮、副窗格小工具栏

## v1.1.0（2026-12-22）
广搜 Brave/Arc/Zen/Firefox/Vivaldi/夸克/uBlock Origin/qutebrowser 与
GitHub 同类（Minium 等）逐家抽优点落地（见 RESEARCH.md 追加节）：
- 垂直标签栏（可切换并记住）+ 标签分组（右键设置、会话恢复保留分组）
- Ctrl+K 命令面板：搜标签/书签/历史/命令，支持 tab:/bookmark:/command: 前缀
- EasyList/EasyPrivacy 规则订阅：后台更新+本地文件导入+缓存装载+
  统计（网络/隐藏/不支持跳过）；域名后缀索引、通用隐藏规则封顶注入；
  下载残缺校验（长度/清单头），残缺绝不装载
- 站点权限管理：摄像头/麦克风/通知/定位/剪贴板默认拒绝，弹窗改判
  并按站记住，菜单/CLI 可查改清
- 标签休眠省内存：手动/自动（默认闲置30分钟），固定/当前/出声不休眠，
  切回自动恢复（表单未提交内容可能丢失）
- 整页截图保存（Ctrl+Shift+S，超长截断会明说）、网页翻译入口
  （公开翻译页，网址发给翻译服务，非本地翻译；内网页不翻译）
- 下载完成/中断通知（状态栏+系统托盘）、UI：地址栏焦点框、选中标签
  强调、状态提示醒目、深浅色一致
- CLI 新增 subscriptions/permissions/translate-url/palette 子命令

## v1.0.0（2026-12-22）
首版。先宽搜 Brave/Arc/Zen/Firefox/Vivaldi/夸克/360极速/uBlock Origin
与 GitHub 同类（Fjord/Minium/Shroudbyte/Kite/qutebrowser），学优点落地：
- 多标签：新建/关闭/恢复/固定/排序/会话恢复
- 地址栏搜索（默认小狗搜索，可选 Bing/百度/DDG/Google）+ 智能建议
  + 跟踪参数清理
- 广告/跟踪拦截：内置精选清单 + 自定义 ABP 子集规则 + 本站放行
  + 元素隐藏注入；主框架永不拦截
- 书签（HTML 导入导出）/历史/下载管理（同名不覆盖）
- 无痕窗口、阅读模式、深/浅色、快捷键全套
- 密码不存明文，检测到密码框提醒用密码箱
- 诚实边界：Qt WebEngine 内核非自研；无扩展/同步/DRM 保证
