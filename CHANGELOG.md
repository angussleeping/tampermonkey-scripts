# 更新日志

每周自动任务会在此追加记录：上游版本变化、优化项、新增/移除脚本。

## 2026-12-27 — 每周自动维护（GitHub Actions）

- **运行**：本机双周闭环（run `local`）。`git pull` 为 `Already up to date`（起点 `0ea5de7`），无本地未提交改动、无冲突。
- **方案 A 通道保障**：`python tools/raw_channel.py check --count 6` 首检即 **6/6 完整一致**（6 个地址均 HTTP 200，SHA-256 与仓库一致，`cache-control: max-age=300`），未触发 `apply`、未改动 DevSidecar 规则。
- **上游核对**：检查 13 个第三方脚本，**0 个有新版、13 个无更新、0 个失败**。
  - 工具通道（`weekly_maintenance.py`）13/13 核对成功；本机另用 `curl --ssl-no-revoke` 独立复核 13 个脚本：`AC-baidu-Redirect 27.28`、`GitHub-Zh-CN 2.19.1` 与上游完全相同，其余 11 个本地版本高于上游基线（历史「严格递增 bump」结果，如 `GitHub-Plus 0.7.4` vs `0.7.2`、`Universal-Downloader 7.10` vs `7.9`、`Bilibili-Evolved 2.12.3` vs `2.12.1`、`LinkSwift 1.1.4` vs `1.1.3`），采用上游版本号会使 `@version` 不变、篡改猴收不到更新，故均不改动、不提升版本。
  - `Bilibili-Evolved` 的 `node --check`/头部复核以完整 GET 取得（`--range` 对 raw 大文件未返回有效头部）。结论：本周无上游更新、无脚本同步、第三方主体与元数据零改动。
- **优化**：0 项。
  - 自有脚本自检通过：`Weibo-Chronological 1.0.4`、`Zhihu-AdClean-Focus 2.1.3` 均已使用 MutationObserver / CSS、仅保留 15s 低频兜底、具备整体初始化幂等标记、无外部 `@require` 依赖，未发现明确收益的改动，按「审慎、非破坏性」保持原样、不强行递增版本。
  - 第三方只读检查：15 条 `@require` 全部可达（不可达 0）；重复 `@match` 2 条（LinkSwift）、重复 `@grant` 0 条；跨脚本 GM 键名冲突 0 组、菜单冲突 0 组。LinkSwift 的 2 条重复 `@match` 判定收益过低，有意未改。
- **新增 / 移除脚本**：无新增、无移除，脚本数保持 15（13 第三方 / 2 自有）。桌面导出文件 `篡改猴脚本集合.txt` 仍缺失；扩展 LevelDB 存储最新写入仍为 `000113.log` / `000112.ldb`（12-18），与 12-21 检查时一致、本周无新写入，可辨识记录全部对应 manifest 现有脚本，无陌生项。无需用户从仓库导入。
- **文档**：README「最近同步」更新为 `2026-12-27`；`scripts-manifest.json` 的 `generated_at` 更新为 `2026-12-27`，`script_count` 仍为 15；脚本总览表、版本列、逐脚本注释与致谢名单随工具重建，本周版本号无变化故内容一致。
- **校验**：通过 —— `node --check` 15/15；15 个 `meta.js` 的 `@version` 与对应 `user.js`、manifest 三方一致；`@updateURL` / `@downloadURL` 30/30 仍指向本仓库 `raw.githubusercontent.com`；`git diff` 确认 `scripts/`、`meta/` 目录零改动，13 个第三方脚本主体与 `@namespace` / `@name` / `@author` / `@license` 全部保留。
- **需人工处理**：桌面导出文件建议重新导出一次，以便后续可靠识别新增脚本；本周无新增脚本、无版本变化，篡改猴无需更新。
- **说明**：本节原由 `tools/weekly_maintenance.py` 自动段落生成，现按本机闭环实际执行结果补全（通道自检、上游独立复核、新增脚本人工识别、校验结论），是本周实际变更的完整记录。

## 2026-12-26 — 每周自动维护（GitHub Actions）

- **运行**：local（run `local`）。
- **上游核对**：检查 13 个第三方脚本，更新 0 个，无更新 13 个，失败 0 个。
- **自有脚本优化**：自检通过，本周未发现需要改动的问题。
- **第三方只读检查**：`@require` 15 条，不可达 0 条；重复 `@match` 2 条、重复 `@grant` 0 条；键名冲突 0 组、菜单冲突 0 组。
- **新增脚本识别**：新增脚本识别需人工执行：Actions Linux 环境无法访问本机桌面导出文件（C:\Users\...\Desktop\篡改猴脚本集合.txt）与 Chrome 扩展存储目录，请在本机运行导出/比对流程确认是否有新增脚本。
- **校验**：通过（node --check 15/15；meta/user 版本一致 15/15；更新地址正确 30/30；第三方主体未意外改写 13/13）。
- **需人工处理**：无。
- **工具与任务配置调整（方案 A + 双周邮件通知）**：
  - 新增 `tools/raw_channel.py`：方案 A 本机 raw 链路保障（`check` / `apply` / `revert` / `purge`）。仅对本仓库 `meta/`、`scripts/` 路径在 DevSidecar 用户配置中加装精确转发规则至 jsDelivr 官方 CDN（真实 SNI、缓存头 `max-age=300`），保持 `@updateURL` / `@downloadURL` 不变；写前自动备份到 `~/.dev-sidecar/raw-channel-backups/`。实测 raw 通道由 1/6 提升至 6/6、10/10 完整一致。
  - 新增 `tools/notify_email.py`：生成含扫描结果、更新结果、版本变化（更新前→更新后）与全部 15 个脚本 URL 安装链接的邮件正文，并逐条校验 raw 主链接与 CDN 备用链接 HTTP 200 + SHA-256 一致（本次演练 30/30 通过）。
  - `tools/weekly_maintenance.py`：`fetch_text` 重试次数 2→3；报告新增 `version_changes` 字段，摘要输出版本变化表。
  - `.github/workflows/weekly-maintenance.yml`：改为双周节拍门控（基准 2026-12-28，支持 `force_run`），推送后刷新 CDN 边缘缓存，生成并上传邮件报告产物。
  - 双周自动化任务提示词：加入方案 A 通道自检/修复、严格成功判定、仅成功后向 `angus-sleeping@hotmail.com` 发送邮件（含全部更新 URL 链接）。
  - README 第二节同步更新为双周机制、方案 A 与 URL 兜底更新说明。

## 2026-12-21 — 每周自动维护（GitHub Actions）

- **运行**：本机每周闭环（run `local`）。
- **上游核对**：13 个第三方脚本全部完成版本核对，**0 个有新版、0 个需同步、0 个遗留失败项**。
  - 工具通道（`weekly_maintenance.py`）核对成功 12 个、失败 1 个：`LinkSwift`（`scriptcat.org` 完整下载读超时，已按「网络失败记录并跳过」处理，未改动文件）。
  - 本机独立复核用 `curl --ssl-no-revoke`（大文件配合 `--range` 只取头部）重跑 13 个 `upstream_meta` / `upstream_download`，**13/13 取到 `@version`**，`LinkSwift` 重试成功（`1.1.3`，HTTP 200）。上游版本均不高于仓库当前版本：`AC-baidu-Redirect 27.28`、`GitHub-Zh-CN 2.19.1` 与上游完全相同，其余 11 个为历史「严格递增 bump」后高于上游基线（如 `GitHub-Plus 0.7.4` vs 上游 `0.7.2`），故采用上游版本号会导致 `@version` 不变、篡改猴收不到更新，本周按规则均不改动。
  - 结论：本周无上游更新、无版本提升、无脚本同步，第三方脚本主体与元数据零改动。
- **优化**：0 项。
  - 自有脚本自检通过：`Weibo-Chronological 1.0.4`、`Zhihu-AdClean-Focus 2.1.3` 均已使用 MutationObserver / CSS、仅保留 15s 低频兜底、具备整体初始化幂等标记、无外部 `@require` 依赖，未发现明确收益的改动，按「审慎、非破坏性」保持原样、不强行递增版本。
  - 第三方只读检查：15 条 `@require` 全部可达（不可达 0）；重复 `@match` 2 条（LinkSwift）、重复 `@grant` 0 条；跨脚本 GM 键名冲突 0 组、菜单冲突 0 组。LinkSwift 的 2 条重复 `@match` 判定收益过低，有意未改，不触发版本提升。
- **新增 / 移除脚本**：无新增、无移除，脚本数保持 15（13 第三方 / 2 自有）。桌面导出文件 `篡改猴脚本集合.txt` 仍缺失；改用篡改猴扩展 LevelDB 兜底比对：最新写入快照 `000113.log` / `000112.ldb`（12-18）共 5 条 `// ==UserScript==` 记录，可辨识的 `@name` / `@version` 全部对应 manifest 现有脚本（含 `1.0.2`、`2.1.2` 等历史版本），无陌生项；其余未匹配候选仅见于 11-24 的旧 `.ldb` 快照，属历史残留 / 二进制噪声。无需用户从仓库导入。
- **文档**：README「最近同步」更新为 `2026-12-21`；`scripts-manifest.json` 的 `generated_at` 更新为 `2026-12-21`，`script_count` 仍为 15；脚本总览表、版本列、逐脚本注释与致谢名单随工具重建，本周版本号无变化故内容一致。
- **校验**：通过 —— `node --check` 15/15；15 个 `meta.js` 的 `@version` 与对应 `user.js`、manifest 三方一致；`@updateURL` / `@downloadURL` 30/30 仍指向本仓库 `raw.githubusercontent.com`；`git diff` 确认 `scripts/`、`meta/` 目录零改动，13 个第三方脚本主体与 `@namespace` / `@name` / `@author` / `@license` 全部保留。
- **需人工处理**：桌面导出文件建议重新导出一次，以便后续可靠识别新增脚本；本周无新增脚本，无需导入。
- **说明**：本节由 `tools/weekly_maintenance.py` 自动生成后，由本机闭环按实际执行结果补全（上游重试、新增脚本人工识别、校验结论），是本周实际变更的完整记录。2026-12-25 恢复：GitHub Actions 定时运行（schedule `50745574308`，提交 `264634a`）曾以自动段落覆写本节，现按本机完整记录 `1465f7a` 复原。

## 2026-12-14 — 每周自动维护（GitHub Actions）

- **运行**：local（run `local`）。
- **上游核对**：检查 13 个第三方脚本，更新 3 个，无更新 9 个，失败 1 个。
  - `GitHub-Plus`：`0.7.3` → `0.7.4`（上游 `0.7.2`）。
  - `Bilibili-Evolved`：`2.12.2` → `2.12.3`（上游 `2.12.1`）。
  - `GitHub-Zh-CN`：`2.18.9` → `2.19.1`（上游 `2.19.1`）。
  - 抓取失败、已跳过：`LinkSwift`（scriptcat.org 完整下载超时）。本机重试 `curl --ssl-no-revoke` 已取到脚本头 `@version 1.1.3`，不高于本地已 bump 的 `1.1.4`，确认**无新版需同步**；响应在 517381 字节后超时，按「网络失败记录并跳过」处理，未改动该文件。
- **优化**：
  - `GitHub-Plus`：`0.7.3` → `0.7.4`。
    - `@icon`：`http://github.com/favicon.ico` → `https://github.com/favicon.ico`。
    - 补声明 `@grant GM_info`。
  - `Bilibili-Evolved`：`2.12.2` → `2.12.3`。
    - `@require`：`https://raw.githubusercontent.com/lodash/lodash/4.17.21/dist/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9` → `https://cdn.jsdelivr.net/npm/lodash@4.17.21/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9`。
    - `@icon`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo-small.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo-small.png`。
    - `@icon64`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo.png`。
- **自有脚本优化**：自检通过（Weibo `1.0.4`、Zhihu `2.1.3` 均无高频轮询、无外部 `@require`、已用 MutationObserver），本周无明确收益的改动，按「审慎、非破坏性」保持原样、不强行递增版本。
- **第三方只读检查**：`@require` 15 条，不可达 0 条；重复 `@match` 2 条、重复 `@grant` 0 条；键名冲突 0 组、菜单冲突 0 组。LinkSwift 的 2 条重复 `@match` 判定收益过低，有意未改。
- **新增/移除脚本**：无新增、无移除。桌面导出文件 `篡改猴脚本集合.txt` 仍缺失；改用扩展 LevelDB 最新快照 `000105.log`（12-09）兜底比对，其中 7 条 `// ==UserScript==` 记录的 `@name` 与 `@version` 全部对应 manifest 现有脚本（含历史版本），未出现陌生名称或版本，无需用户从仓库导入。
- **文档**：README 脚本总览表、版本列、逐脚本注释与致谢名单已随版本重建；顺带修正「依赖与元数据健康检查」章节遗留的硬编码数字（14 → 15 个脚本 / 15 个 meta，重复 `@match` 如实标注），并同步修改 `tools/build_from_export.py` 生成器以免下次重建回退。
- **校验**：通过（node --check 15/15；meta/user 版本一致 15/15；更新地址正确 30/30；第三方主体未意外改写 13/13；`@namespace`/`@name`/`@author`/`@license` 全部保留）。
- **需人工处理**：桌面导出文件建议重新导出一次，以便后续可靠识别新增脚本；`GitHub-Zh-CN` 已同步上游 `2.19.1`，README 中「中文输入缺陷」的历史描述基于 `2.18.9`，需实际使用验证后再决定是否更新补丁表。

## 2026-12-07 — 每周自动维护（GitHub Actions）

- **运行**：local（run `local`）。
- **上游核对**：检查 13 个第三方脚本，更新 0 个，无更新 13 个，失败 0 个。
- **自有脚本优化**：自检通过，本周未发现需要改动的问题。
- **第三方只读检查**：`@require` 15 条，不可达 0 条；重复 `@match` 2 条、重复 `@grant` 0 条；键名冲突 0 组、菜单冲突 0 组。
- **新增脚本识别**：新增脚本识别需人工执行：Actions Linux 环境无法访问本机桌面导出文件（C:\Users\...\Desktop\篡改猴脚本集合.txt）与 Chrome 扩展存储目录，请在本机运行导出/比对流程确认是否有新增脚本。
- **校验**：通过（node --check 15/15；meta/user 版本一致 15/15；更新地址正确 30/30；第三方主体未意外改写 13/13）。
- **需人工处理**：无。

## 2026-12-07 — 每周闭环：上游同步、优化与校验

- **上游核对**：13 个第三方脚本全部拉取成功，无网络失败项（`update.greasyfork.org` / `scriptcat.org` / `raw.githubusercontent.com` 均 HTTP 200；Windows schannel 需 `--ssl-no-revoke` 关闭证书吊销检查）。2 个确认有新版：`AC-baidu-Redirect` `27.27 → 27.28`、`【最强无套路脚本】…（Universal-Downloader）` `7.8 → 7.9`；其余 11 个与上游基线一致。
- **同步**：两个新版按 `tools/build_from_export.py` 规则拉取上游完整 `user.js`，仅注入本仓库 `@updateURL` / `@downloadURL` 与来源注释；`@namespace` / `@name` / `@author` / `@license` 全部保持上游原值，脚本主体与上游逐字符一致（已逐文件校验）。同步覆盖对应 `meta/*.meta.js`。
  - `AC-baidu-Redirect`：采用上游版本号 `27.28`。上游 27.28 仍使用 `GM_info.script.version` 却未声明，保留补声明 `@grant GM_info`（声明式补丁表自动重放）。
  - `Universal-Downloader`：上游版本号 `7.9` 与仓库此前已 bump 的本地版本 `7.9` 相同，若直接采用将导致 `@version` 不变、篡改猴收不到更新；按「严格递增」规则取本地版本末位 `+1` 为 **`7.10`**，是本周唯一偏离「采用上游版本号」的处理。`original_version` 记为上游 `7.9`。
- **自有脚本优化**（均通过 `node --check`）：
  - `Weibo-Chronological` `1.0.3 → 1.0.4`：新增全局初始化幂等标记 `__wbChronologicalInitialized`。此前仅隐藏样式幂等，同一文档被重复注入时会叠加多个 `MutationObserver`、15s 兜底定时器与 `history.pushState` 包装层；现在只初始化一次。
  - `Zhihu-AdClean-Focus` `2.1.2 → 2.1.3`：新增全局初始化幂等标记 `__zhihuAdCleanFocusInitialized`。`menuId` 为局部变量，重复注入时第二次无法注销第一次注册的菜单，会残留两份「沉浸模式」菜单项；现在只初始化一次。
- **第三方只读检查**：去重后 57 条 `@require` / `@resource` / `@icon` 外部地址实测 **全部 HTTP 200**；无跨脚本 `GM_*Value` 键名冲突、无菜单标题冲突。`LinkSwift` 存在 2 条重复 `@match`（`*://pan.baidu.com/disk/timeline*`、`*://yun.baidu.com/disk/timeline*`），该脚本 571 KB 属大型第三方，删除收益（2 条冗余规则）低于触发用户更新的代价，按「无把握保持原样」记录不改。另有 7 条「声明但未检出使用」的 `@grant`，因存在动态调用可能，不作改动。
- **新增 / 移除脚本**：桌面导出文件 `篡改猴脚本集合.txt` 仍缺失，改用篡改猴扩展 LevelDB 兜底比对；最新写入快照 `000105.log`（2026-12-01）中脚本名与 manifest 一致，「未匹配」项均为已知脚本因二进制块中 `@name` 提取带入后续行造成的噪声，其余候选仅见于 11-24 的旧 `.ldb` 历史快照。**无新增、无移除**，脚本数保持 15（13 第三方 / 2 自有）；无需用户从仓库重新导入。
- **校验**：15/15 `node --check`；15 个 `meta.js` 的 `@version` 与对应 `user.js`、manifest 完全一致；`updateURL` / `downloadURL` 均指向本仓库 `raw.githubusercontent.com`；`git diff` 确认 2 个同步脚本主体相对上游零改动、其余 11 个第三方主体相对 `HEAD` 零改动，`@namespace` / `@name` / `@author` / `@license` 全部保留。上游检查、依赖检查、语法检查均无失败项。
- **需用户手动处理**：无（本周无新增脚本、无地址迁移）。篡改猴会通过 `@updateURL` 检测 `@version` 变化自动更新 4 个脚本。
- **说明**：下方同日期段落由 `tools/apply_optimizations.py` 按声明式补丁表自动汇总，复述的是历史补丁明细，并非本周新增改动；本周实际变更以本段为准。

## 2026-12-07 — 第三方脚本元数据审查与优化

按「> 200 KiB 视为大型脚本、只跟随上游不改代码」的阈值，对 13 个第三方脚本做了依赖与元数据的实证检查（HTTP 实测 + 代码行号比对）。

### GitHub Plus（`0.7.2` → `0.7.3`）

- `@icon`：`http://github.com/favicon.ico` → `https://github.com/favicon.ico`。图标为明文 http，在 https 页面属混合内容，可能被浏览器阻止加载。
- 补声明 `@grant GM_info`：脚本第 448 行使用 const { name, version } = GM_info.script，但 @grant 未声明 GM_info。

### AC-baidu-重定向优化百度搜狗谷歌必应搜索_favicon_双列（`27.27` → `27.28`）

- 补声明 `@grant GM_info`：上游 27.27 第 565 行使用 GM_info.script.version，但 @grant 仍未声明 GM_info（13 条声明中无此项）；在严格实现的管理器中该 API 不可用，会抛 TypeError。

### Bilibili Evolved（`2.12.0` → `2.12.2`）

- `@require`：`https://raw.githubusercontent.com/lodash/lodash/4.17.21/dist/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9` → `https://cdn.jsdelivr.net/npm/lodash@4.17.21/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9`。raw.githubusercontent.com 在本机实测 HTTP 500（被墙），lodash 加载失败会导致篡改猴放弃注入整个脚本，表现为 Edge 中哔哩哔哩页面完全没有 Bilibili Evolved 面板。jsDelivr 镜像实测 HTTP 200，SHA-256 与 @require 声明的 a9705dfc… 完全一致，功能与校验强度不变。
- `@icon`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo-small.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo-small.png`。同域名被墙，图标 404/超时；仅影响脚本管理面板图标，换成 jsDelivr 镜像无副作用。
- `@icon64`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo.png`。同上。

### Bilibili 解鎖杜比全景聲 & 8K & 開啟 HDR & 直播畫質PRO（`2.7.1.1.13` → `2.7.1.1.14`）

- `@icon`：`https://www.google.com/s2/favicons?domain=bilibili.com` → `https://www.bilibili.com/favicon.ico`。Google 的 s2 favicon 接口在国内网络常不可达，管理面板图标长期加载失败；改用 B站官方 favicon（实测 HTTP 200），去掉第三方依赖。

### 未改动（大型脚本）

- LinkSwift（571 KB）：超过 200 KiB 阈值，按约定完全不动。
- GitHub 中文化（最全翻译版）（205 KB）：超过 200 KiB 阈值，按约定完全不动。

### 仓库侧优化

- 精简 `meta/*.meta.js`：剔除 data URI 图标、`@resource`、`@note` 等与版本判断无关的字段，14 个 meta 合计降至 43.4 KB（原约 100 KB）。不影响篡改猴的版本判断。
- 新增 `tools/optimizations.json`：声明式补丁表，`build_from_export.py` 重建时自动重放，重新导出也不会丢失优化。
- README 新增「依赖与元数据健康检查」「脚本共存与冲突排查」两章。


## 2026-12-02 — 更新地址迁回 GitHub raw（15 个脚本，需重新安装一次）

- **变更**：全部 15 个脚本的 `@updateURL` / `@downloadURL` 由 `cdn.jsdelivr.net/gh/angussleeping/tampermonkey-scripts@master/...` 改回 `https://raw.githubusercontent.com/angussleeping/tampermonkey-scripts/master/...`；同步覆盖 15 个 `meta/*.meta.js`、`scripts-manifest.json` 的 `raw_base` / `meta_base`、`tools/build_from_export.py` 的 `RAW_BASE` / `META_BASE` 与 README 生成模板，确保下周自动任务不再写回 jsDelivr。
- **原因**：2026-12-02 实测 jsDelivr `@master` 响应 `cache-control: public, max-age=604800, s-maxage=43200`（浏览器缓存 7 天），而 GitHub raw 同路径响应 `max-age=300`（5 分钟）。11-30 同步后浏览器仍停留在旧版本（微博 `1.0.2`、AC-baidu `27.22`、GitHub 中文化 `2.18.6`），即每天的检查命中本地旧缓存、读不到新 `@version`，自动安装与更新提示均未触发。改回 raw 可根治该延迟，并恢复任务固定上下文规定的原始地址规则。
- **未改动**：15 个脚本的 `@version` 全部保持不变（本次为托管地址迁移，非功能或上游版本变更，第三方版本号继续与上游一致）；脚本主体代码零改动；`@require` / `@icon` 中的 jsDelivr 依赖镜像（Bilibili-Evolved 的 lodash 与图标）保持原样，与本仓库更新地址无关。历史变更记录（含 11-24 迁移到 jsDelivr 的说明）保留原样，不追改。
- **需用户手动处理**：已安装脚本内的 `@updateURL` 是安装时写死的，必须**重新安装全部 15 个脚本**才能改用新地址；可用篡改猴「实用工具 → 从 URL 安装」逐个粘贴 `@downloadURL`，或用「导入 → 选择文件」批量选择仓库 `scripts/` 下的 `.user.js`。安装后刷新目标页面生效。
- **限制**：README 曾记录 `raw.githubusercontent.com` 在部分网络被拦截（2026-11-24）；本机 2026-12-02 实测本仓库路径 15 个 meta 与 15 个 user.js 均 HTTP 200。若后续在受限网络下 raw 不可达，可临时用 jsDelivr 镜像应急，但需接受其 7 天缓存延迟。
- **校验**：15/15 `node --check`；15 个 meta 与 user.js 的 `@version` 一致；全仓库产物与工具链无 jsDelivr 更新地址残留；推送后对 30 个 raw 地址做 HTTP 200 与内容复核。


## 2026-11-30 — 每周闭环：上游同步、优化与校验

- **上游核对**：13 个第三方脚本全部拉取成功，无网络失败项。2 个确认有新版：`AC-baidu-Redirect` `27.20 → 27.27`、`GitHub 中文化（最全翻译版）` `2.18.4 → 2.18.9`；其余 11 个与上游基线一致。本周本机 `raw.githubusercontent.com`、`cdn.jsdelivr.net`、`update.greasyfork.org`、`scriptcat.org` 均可达（Windows schannel 需 `--ssl-no-revoke` 关闭证书吊销检查，否则报 `CRYPT_E_NO_REVOCATION_CHECK`）。
- **同步**：两个新版按 `tools/build_from_export.py` 规则原样采用上游代码主体，仅注入本仓库 `@updateURL` / `@downloadURL`（jsDelivr）与来源注释；`@namespace` / `@name` / `@author` / `@license` 全部保持上游原值，主体代码与上游逐字符一致（已校验）。版本号采用上游版本号，并同步覆盖对应 `meta/*.meta.js`。
  - `AC-baidu-Redirect`：上游仍未声明 `@grant GM_info`（第 565 行使用 `GM_info.script.version`），保留补声明；上游已自行把 `baiduLiteStyle` 资源迁移到 `ibaidu.tujidu.com/...?t=27.27`，本地过时的 `@resource` 替换补丁已移除，避免重建时误报与虚假优化记录。
  - `GitHub-Zh-CN`：206893 字节，超过 200 KiB 阈值且为第三方，按「第三方主体零改动」原样同步，**不重放**历史 `replace_code` 补丁。上游 2.18.9 仍存在搜索框中文输入被还原的缺陷（第 3059–3061 行），已记入 `tools/optimizations.json` 的 `known_issues_not_fixed`；本地此前 `2.18.6` 的 `e.isTrusted` 修复随本次同步回退，如需保留请待上游修复或单独决策。
- **自有脚本优化**：`Weibo-Chronological` `1.0.2 → 1.0.3` —— 隐藏样式改为幂等注入（复用 `#wb-weibo-hide-style`），脚本被重复注入时不再堆叠多份 `<style>` 规则；`node --check` 通过。`Zhihu-AdClean-Focus` 未发现明确收益的改动，保持 `2.1.2`。
- **依赖与元数据检查**：全仓库去重后 57 条 `@require` / `@resource` / `@icon` 外部地址实测 **全部 HTTP 200**，无失效项，故未新增任何元数据补丁；`@match` / `@grant` 冗余、键名与菜单冲突未发现需处理项。
- **新增 / 移除脚本**：桌面导出文件 `篡改猴脚本集合.txt` 已不存在，改用篡改猴扩展 LevelDB 存储兜底比对；最新 `.log` 中可读的 4 个脚本及 `.ldb` 中可辨识名称均与 manifest 一致，**无新增、无移除**，脚本数保持 15（13 第三方 / 2 自有）。
- **校验**：15/15 `node --check` 通过；15 个 `meta.js` 的 `@version` 与对应 `user.js`、manifest 完全一致；`updateURL` / `downloadURL` 均指向本仓库 jsDelivr 地址；`git diff` 确认仅 3 个 `user.js` 变更，且两个同步脚本主体相对上游零改动。上游检查、依赖检查、语法检查均无失败项。
- **更新地址说明**：沿用仓库既有的 jsDelivr CDN 规则（`cdn.jsdelivr.net/gh/angussleeping/tampermonkey-scripts@master/...`），即本仓库内容的 CDN 镜像；未改回 `raw.githubusercontent.com`（该域名曾在本机被拦截，见 2026-11-24 记录）。
- **说明**：下方同日期段落由 `tools/apply_optimizations.py` 按声明式补丁表自动汇总，复述的是历史补丁明细，并非本周新增改动；本周实际变更以本段为准。


## 2026-11-30 — 第三方脚本元数据审查与优化

按「> 200 KiB 视为大型脚本、只跟随上游不改代码」的阈值，对 13 个第三方脚本做了依赖与元数据的实证检查（HTTP 实测 + 代码行号比对）。

### GitHub Plus（`0.7.2` → `0.7.3`）

- `@icon`：`http://github.com/favicon.ico` → `https://github.com/favicon.ico`。图标为明文 http，在 https 页面属混合内容，可能被浏览器阻止加载。
- 补声明 `@grant GM_info`：脚本第 448 行使用 const { name, version } = GM_info.script，但 @grant 未声明 GM_info。

### AC-baidu-重定向优化百度搜狗谷歌必应搜索_favicon_双列（`27.22` → `27.27`）

- 补声明 `@grant GM_info`：上游 27.27 第 565 行使用 GM_info.script.version，但 @grant 仍未声明 GM_info（13 条声明中无此项）；在严格实现的管理器中该 API 不可用，会抛 TypeError。

### Bilibili Evolved（`2.12.0` → `2.12.2`）

- `@require`：`https://raw.githubusercontent.com/lodash/lodash/4.17.21/dist/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9` → `https://cdn.jsdelivr.net/npm/lodash@4.17.21/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9`。raw.githubusercontent.com 在本机实测 HTTP 500（被墙），lodash 加载失败会导致篡改猴放弃注入整个脚本，表现为 Edge 中哔哩哔哩页面完全没有 Bilibili Evolved 面板。jsDelivr 镜像实测 HTTP 200，SHA-256 与 @require 声明的 a9705dfc… 完全一致，功能与校验强度不变。
- `@icon`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo-small.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo-small.png`。同域名被墙，图标 404/超时；仅影响脚本管理面板图标，换成 jsDelivr 镜像无副作用。
- `@icon64`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo.png`。同上。

### Bilibili 解鎖杜比全景聲 & 8K & 開啟 HDR & 直播畫質PRO（`2.7.1.1.13` → `2.7.1.1.14`）

- `@icon`：`https://www.google.com/s2/favicons?domain=bilibili.com` → `https://www.bilibili.com/favicon.ico`。Google 的 s2 favicon 接口在国内网络常不可达，管理面板图标长期加载失败；改用 B站官方 favicon（实测 HTTP 200），去掉第三方依赖。

### 未改动（大型脚本）

- LinkSwift（571 KB）：超过 200 KiB 阈值，按约定完全不动。
- GitHub 中文化（最全翻译版）（202 KB）：超过 200 KiB 阈值，按约定完全不动。

### 仓库侧优化

- 精简 `meta/*.meta.js`：剔除 data URI 图标、`@resource`、`@note` 等与版本判断无关的字段，14 个 meta 合计降至 43.3 KB（原约 100 KB）。不影响篡改猴的版本判断。
- 新增 `tools/optimizations.json`：声明式补丁表，`build_from_export.py` 重建时自动重放，重新导出也不会丢失优化。
- README 新增「依赖与元数据健康检查」「脚本共存与冲突排查」两章。


## 2026-11-26 — 新增 Bilibili 杜比/8K/HDR 解锁脚本

- **新增**：`Bilibili-Unlock-Dolby-8K-HDR`（AlexLI(tkp206093)，上游 GreasyFork 441403），仓库脚本数 14 → 15。`@namespace` / `@name` 保持原样，覆盖安装不会丢失原有设置；版本号提升为 `2.7.1.1.14`（上游 `2.7.1.1.13`），以便篡改猴把仓库版本识别为更新。
- **元数据**：`@icon` 由 `https://www.google.com/s2/favicons?domain=bilibili.com` 改为 `https://www.bilibili.com/favicon.ico`。Google 的 s2 favicon 接口国内常不可达，图标长期加载失败，改为 B站官方图标后无第三方依赖。
- **代码补丁**（脚本 3.8 KB，≤ 200 KiB，已通过 `node --check`）：
  - `'use strict'` 移到 IIFE 顶部 —— 原位置在两条语句之后，此时它不是指令，严格模式实际并未生效。
  - `localStorage` 写入加 `try/catch` —— document-start 阶段在隐私模式或禁用站点数据时会抛 `SecurityError`，原脚本会整体中断。
  - HEVC 回退钩子 —— `originalSetItem` 改名为 `originalGetItem`（原名实际保存的是 `getItem`）；新增 `__hevcHook` 标记，避免重复注入时层层包装；补 `sessionStorage` 不可用时的兜底。
  - `navigator.userAgent` 覆盖 —— 补 `configurable: true` 与 `try/catch`。原定义不可再次定义，页面或其他脚本（如 Bilibili Evolved）二次定义时会抛 `TypeError`。
- **声明式记录**：以上补丁写入 `tools/optimizations.json`，从篡改猴重新导出或每周同步上游时会自动重放。

## 2026-11-25 — 第三方脚本元数据审查与优化

按「> 200 KiB 视为大型脚本、只跟随上游不改代码」的阈值，对 12 个第三方脚本做了依赖与元数据的实证检查（HTTP 实测 + 代码行号比对）。

### GitHub Plus（`0.7.2` → `0.7.3`）

- `@icon`：`http://github.com/favicon.ico` → `https://github.com/favicon.ico`。图标为明文 http，在 https 页面属混合内容，可能被浏览器阻止加载。
- 补声明 `@grant GM_info`：脚本第 448 行使用 const { name, version } = GM_info.script，但 @grant 未声明 GM_info。

### AC-baidu-重定向优化百度搜狗谷歌必应搜索_favicon_双列（`27.21` → `27.22`）

- `@resource` `baiduLiteStyle`：`https://gitcode.net/-/snippets/1906/raw/master/LiteStyle.css?inline=false` → `https://ibaidu.tujidu.com/newcss/baiduLiteStyle.less?t=27.20`。原地址实测 HTTP 404（GitCode 资源下线/迁移）。替代地址为作者自有服务器上同命名规律的等效资源：实测 HTTP 200、60226 字节、文件头标注 Title: baidu-lite、含 #wrapper/.c-container/.result 等百度页面选择器，与另外 22 个 @resource 同域名同版本参数。
- 补声明 `@grant GM_info`：脚本第 405 行使用 GM_info.script.version，但 @grant 未声明 GM_info；在严格实现的管理器中该 API 不可用，会抛 TypeError。

### Bilibili Evolved（`2.12.0` → `2.12.2`）

- `@require`：`https://raw.githubusercontent.com/lodash/lodash/4.17.21/dist/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9` → `https://cdn.jsdelivr.net/npm/lodash@4.17.21/lodash.min.js#sha256=a9705dfc47c0763380d851ab1801be6f76019f6b67e40e9b873f8b4a0603f7a9`。raw.githubusercontent.com 在本机实测 HTTP 500（被墙），lodash 加载失败会导致篡改猴放弃注入整个脚本，表现为 Edge 中哔哩哔哩页面完全没有 Bilibili Evolved 面板。jsDelivr 镜像实测 HTTP 200，SHA-256 与 @require 声明的 a9705dfc… 完全一致，功能与校验强度不变。
- `@icon`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo-small.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo-small.png`。同域名被墙，图标 404/超时；仅影响脚本管理面板图标，换成 jsDelivr 镜像无副作用。
- `@icon64`：`https://raw.githubusercontent.com/the1812/Bilibili-Evolved/preview/images/logo.png` → `https://cdn.jsdelivr.net/gh/the1812/Bilibili-Evolved@preview/images/logo.png`。同上。

### 未改动（大型脚本）

- LinkSwift（571 KB）：超过 200 KiB 阈值，按约定完全不动。
- Bilibili Evolved（1429 KB）：代码主体不动，只替换了 `@require` / `@icon` 等元数据（见上一节）。
- GitHub 中文化（最全翻译版）（203 KB）：超过 200 KiB 阈值，按约定完全不动。

### 仓库侧优化

- 精简 `meta/*.meta.js`：剔除 data URI 图标、`@resource`、`@note` 等与版本判断无关的字段，14 个 meta 合计降至 44.7 KB（原约 100 KB）。不影响篡改猴的版本判断。
- 新增 `tools/optimizations.json`：声明式补丁表，`build_from_export.py` 重建时自动重放，重新导出也不会丢失优化。
- README 新增「依赖与元数据健康检查」「脚本共存与冲突排查」两章。


## 2026-11-24 — 更新地址迁移到 jsDelivr

- **背景**：本机 `raw.githubusercontent.com` 被 DevSidecar 代理拦截（`ERR_INVALID_PROTOCOL`），篡改猴经 raw 地址无法检查更新。
- **迁移**：全部 14 个脚本的 `@updateURL` / `@downloadURL` 改指 `https://cdn.jsdelivr.net/gh/angussleeping/tampermonkey-scripts@master/...`；`tools/build_from_export.py` 的 `RAW_BASE` / `META_BASE` 与 `scripts-manifest.json` 的 `raw_base` / `meta_base` 同步更新，重建时保持一致。
- **版本号**：14 个脚本统一 +1（如 `2.18.5` → `2.18.6`、`2.12.0` → `2.12.1`），使篡改猴按常规「更新」覆盖已安装脚本；不升版则旧安装仍指向 raw，无法自动检查更新。
- **缓存说明**：jsDelivr 对 `@master` 分支引用约 12 小时缓存，推送后可能延迟生效；本轮已用 jsDelivr purge 接口主动刷新。
- **校验**：全部 ≤ 200 KiB 脚本通过 `node --check`；14 个 meta 与 manifest 的版本、字节数一致。

## 2026-11-24 — 审查规则升级 + GitHub 中文化本地修复

- **审查规则**：每次审查都核对全部脚本（含 > 200 KiB 的 Bilibili Evolved、LinkSwift）的上游版本，并判断上游改动属于优化还是回归；本地优化（含代码补丁）仅限 ≤ 200 KiB 的脚本，> 200 KiB 只原样跟随上游。已同步更新 README 与 `tools/optimizations.json` 的 policy。
- **上游复查**：12 个第三方脚本全部核对完成；除已同步的 GitHub 中文化 `2.18.4` 外均无新版本，Bilibili Evolved `2.12.0`、LinkSwift `1.1.3` 与本地一致。
- **本地修复**：GitHub 中文化 `2.18.4` → `2.18.5`：上游搜索框守护只记录非中文输入，用户先输入英文再输入中文时，中文会被 500ms 逻辑还原成旧值（第 3033–3054 行）；改为仅信任用户真实输入（`e.isTrusted`），注入的中文仍会被还原。
- **工具链**：`build_from_export.py` / `apply_optimizations.py` 新增 `replace_code` 代码补丁支持（幂等，仅 ≤ 200 KiB）；补丁以声明式记录，重建时自动重放。
- **校验**：`node --check` 通过；补丁从上游 2.18.4 重放结果与本地文件一致；脚本 204758 字节，仍在 200 KiB 阈值内。

## 2026-11-24 — 每周同步

- **上游检查**：12 个第三方脚本全部完成版本核对；GitHub 中文化由 `2.18.2` 更新至 `2.18.4`，其余 11 个脚本无版本变化。
- **同步内容**：新版扩展搜索输入、搜索建议与命令面板的防误翻译规则，修正简介 / README 开关定位并清理残留按钮；保留本仓库 `@updateURL` / `@downloadURL`，第三方代码主体不做二次修改。
- **审查与校验**：阈值内 12 个脚本通过 `node --check`；42 个去重后的依赖、资源与图标地址最终均可访问，无需新增元数据补丁。两个自有脚本未发现本轮值得修改的明确问题，保持 `1.0.1` / `2.1.1`。
- **已知上游问题**：GitHub 中文化 `2.18.4` 的搜索框守护可能在已有非中文输入记录时误还原后续中文输入（第 3033–3054 行）；按第三方主体零改动规则仅记录，不在本地修补。
- **新增/移除脚本**：无；仓库仍共 14 个脚本。

## 2026-11-23 — 第三方脚本元数据审查与优化

按「> 200 KiB 视为大型脚本、不做改动」的阈值，对 12 个第三方脚本做了依赖与元数据的实证检查（HTTP 实测 + 代码行号比对）。

### GitHub Plus（`0.7.1` → `0.7.2`）

- `@icon`：`http://github.com/favicon.ico` → `https://github.com/favicon.ico`。图标为明文 http，在 https 页面属混合内容，可能被浏览器阻止加载。
- 补声明 `@grant GM_info`：脚本第 448 行使用 const { name, version } = GM_info.script，但 @grant 未声明 GM_info。

### AC-baidu-重定向优化百度搜狗谷歌必应搜索_favicon_双列（`27.20` → `27.21`）

- `@resource` `baiduLiteStyle`：`https://gitcode.net/-/snippets/1906/raw/master/LiteStyle.css?inline=false` → `https://ibaidu.tujidu.com/newcss/baiduLiteStyle.less?t=27.20`。原地址实测 HTTP 404（GitCode 资源下线/迁移）。替代地址为作者自有服务器上同命名规律的等效资源：实测 HTTP 200、60226 字节、文件头标注 Title: baidu-lite、含 #wrapper/.c-container/.result 等百度页面选择器，与另外 22 个 @resource 同域名同版本参数。
- 补声明 `@grant GM_info`：脚本第 405 行使用 GM_info.script.version，但 @grant 未声明 GM_info；在严格实现的管理器中该 API 不可用，会抛 TypeError。

### 未改动（大型脚本）

- LinkSwift（571 KB）：超过 200 KiB 阈值，按约定完全不动。
- Bilibili Evolved（1429 KB）：超过 200 KiB 阈值，按约定完全不动。

### 仓库侧优化

- 精简 `meta/*.meta.js`：剔除 data URI 图标、`@resource`、`@note` 等与版本判断无关的字段，14 个 meta 合计降至 41.0 KB（原约 100 KB）。不影响篡改猴的版本判断。
- 新增 `tools/optimizations.json`：声明式补丁表，`build_from_export.py` 重建时自动重放，重新导出也不会丢失优化。
- README 新增「依赖与元数据健康检查」「脚本共存与冲突排查」两章。


## 2026-11-23 — 仓库初始化

- 创建仓库 `angussleeping/tampermonkey-scripts`，归档篡改猴中全部 14 个脚本。
- 为每个脚本注入 `@updateURL`（指向 `meta/*.meta.js`）与 `@downloadURL`（指向 `scripts/*.user.js`）；原上游地址记录在脚本头注释与 `scripts-manifest.json` 中。
- 保留原 `@namespace` / `@name`，确保篡改猴覆盖安装时用户设置不丢失。
- 规范化非标准版本号：知乎去广告 + 沉浸模式（精简优化版） (`2.1 (2026-11-23)` → `2.1.0`)。
- 第三方脚本代码主体零改动；自有脚本（知乎去广告、微博按时间排序）沿用当前优化版本。
- 新增 `README.md`（逐脚本注释 + 作者致谢）、`scripts-manifest.json`（机器可读清单）、`tools/build_from_export.py`（重建工具）。

## 2026-11-23 — 每周同步（首次闭环）

- **上游检查**：12 个第三方脚本逐一核对上游 `@version`，全部与本地一致（`0.7.1` / `27.20` / `3.25.41.2` / `2.6.41` / `6.6.75` / `1.1.3` / `2.12.0` / `2.18.2` / `1.0.15` / `7.8` / `5.0.5` / `1.5.9`），本周无需同步上游代码，第三方脚本主体与元数据零改动。
- **网络通道说明**：本机直连 `update.greasyfork.org` / `greasyfork.org` 超时、git 代理不转发该域名；改用独立网页读取通道拉取 10 个 `meta.js`，LinkSwift 由 git 代理访问 `scriptcat.org`、Bilibili Evolved 直连 `raw.githubusercontent.com`，最终 12/12 完成版本核对。
- **依赖与冲突检查**：15 个 `@require` URL 全部返回 HTTP 200（codeberg.org、registry.npmmirror.com、bowercdn.net、unpkg.com、raw.githubusercontent.com、s4.zstatic.net）；未发现跨脚本 GM 键名或菜单命令冲突。LinkSwift 存在 2 条重复 `@match`（pan.baidu.com / yun.baidu.com 的 timeline 规则），收益有限且可能系作者有意保留，按审慎原则保持原样。
- **优化（仅自有脚本）**：
  - 微博：按时间排序 + 屏蔽荐读并补齐空位 `1.0.0` → `1.0.1`：去除 1s / 4s 双高频轮询，切换与隐藏统一由 MutationObserver 事件驱动（400ms 节流），仅保留 15s 低频兜底；SPA 导航后立即重试切换。
  - 知乎去广告 + 沉浸模式（精简优化版） `2.1.0` → `2.1.1`：样式注入改为幂等（复用 `#zhihu-adclean-style`），菜单注册前校验 GM 菜单 API 存在性。
  - 两个脚本均通过 `node --check`，并同步更新对应 `meta/*.meta.js` 的 `@version`。
- **新增/移除脚本**：导出文件 `篡改猴脚本集合.txt` 含 14 个脚本，与 manifest 完全一致，未发现新增；本周无移除脚本。扩展存储兜底扫描发现若干历史/残留记录（如「新浪微博净化」「GitHub 中文化插件」「知乎增强」「CSDN免登录」等），因未出现在当前导出文件中，判定为旧版本残留，未纳入仓库。
- **检查失败项**：首轮批量 curl 探测因未使用 git 代理导致 12/12 超时；已按域名分通道重试并全部补齐，最终无遗留失败项。
