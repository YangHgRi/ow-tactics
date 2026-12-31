# OW Tactics

[英雄克制速查](https://yanghgri.github.io/ow-tactics/) · 守望先锋 5V5，全分段。按职责选择英雄，查看克制他的对手和他克制的对手。页面仅展示克制指数大于 1 的对位，分数越高，克制越强。L、G、H、VH 表示由低到高的置信度。

非官方、非商业项目。Data: [counterwatch.gg](https://www.counterwatch.gg/stats/overwatch/heroes) · [评分方法](https://www.counterwatch.gg/llms-full.txt)

点击右上角日期可查看已归档的历史数据。页面记住上次选择的英雄和对位职责，重新打开时默认显示最新数据。`#ana` 等英雄锚点可直接指定英雄。

切换职责或子职责只筛选英雄列表。宽屏下各列独立滚动，最多同时显示六条对位。用头像旁的箭头或浏览器前进、后退可恢复本次浏览的英雄、筛选及同一日期的列表位置。桌面端按 `1`、`2`、`3` 浏览重装、输出、支援，左右方向键在列表中换人，`Esc` 关闭弹窗。最新源日期距今满 3 天时日历图标变为黄色警告，满 7 天变红。

手机端点击英雄卡片换人，按方向和职责筛选，直接滚动页面查看所有对位。点击标题旁的 ⓘ 查看数据说明，点击分数或置信度查看双方英雄和样本人数。

界面设计与交互取舍见[设计原则](docs/design-principles.md)。

## 离线使用

首次联网打开网站后，可通过浏览器菜单安装 OW Tactics 或添加到主屏幕。支持离线缓存的浏览器会保留最近加载的页面和访问过的历史日期。断网时顶部显示离线图标，日历只允许选择本地已有的数据。重新联网后打开页面会优先获取最新版本。清除网站数据或浏览器回收存储空间会移除缓存。

在仓库根目录使用 Python 3.12 运行 `python src/main.py build`，打开 `dist/index.html`。这个文件可单独复制，无需联网。要查看指定日期，运行：

```sh
python src/main.py build data/counters/2026/12/2026-12-27.json
```

单独打开 HTML 仅显示内嵌快照。要在本地切换日期，请不带日期参数构建，再运行 `python -m http.server --directory dist 8000`，访问 `http://localhost:8000`。

## 更新数据

GitHub Actions 每天 08:00 UTC 检查源日期，未更新时复用归档并跳过重复部署。推送至 main 时直接用最新归档重建，不访问 CW。采集或构建失败时，线上保留上次成功部署的页面。

未知英雄会触发维护 Issue，补齐中文资料和头像后自动关闭。采集、校验、构建或部署失败时，请查看 Actions 日志。需要邮件提醒时，在 [GitHub 通知设置](https://github.com/settings/notifications) 中启用 Actions 失败邮件；任务未触发时不会产生失败通知。

在 **Actions → Update OW Tactics → Run workflow** 手动运行时，默认只请求一个英雄页面核对源日期。日期与最新归档一致时直接复用，否则采集全部对位。要获取同日修订或重新部署，勾选 `force_refresh`。本地运行 `python src/main.py update` 默认检查日期，加 `--force` 强制全量采集。

本地采集后重新构建：

```sh
python -m pip install -r requirements.txt
python src/main.py update
python src/main.py build
```

`data/counters/YYYY/MM/YYYY-MM-DD.json` 按源站日期归档，`collected_at` 是实际采集时间。每组英雄按 slug 排序，正分表示 `a` 克制 `b`，负分相反。`a_vs_b` 和 `b_vs_a` 各自保存该方向的信号、置信度和参与人数。未配置中文资料或头像的英雄保留在归档中，不参与页面展示。
