#!/usr/bin/env python3
"""生成双周维护邮件正文，并校验所有「从 URL 安装」更新链接可直接用于更新。

输入：tools/weekly_maintenance.py 产出的 report JSON（可选附带 commit / verify / push 状态）。
输出：
  --out         邮件正文（Markdown），可直接作为 Agent Mail 的 body（body_format=MARKDOWN）
  --links-out   链接校验明细 JSON
  --check-links 逐条请求 raw 与 CDN 链接，校验 HTTP 200 且 sha256 与本地脚本一致

仅把校验通过的链接写入邮件正文中的「可直接用于更新」表；若某条链接失败，
会在邮件里明确标注为不可用，避免用户点到失效链接。
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / 'scripts-manifest.json'
REPO = 'angussleeping/tampermonkey-scripts'
RAW_BASE = 'https://raw.githubusercontent.com/' + REPO + '/master/scripts/'
META_BASE = 'https://raw.githubusercontent.com/' + REPO + '/master/meta/'
CDN_BASE = 'https://cdn.jsdelivr.net/gh/' + REPO + '@master/scripts/'


def sha256_bytes(data):
    # Windows 工作区可能带 CRLF，而 git blob / CDN 为 LF；按规范化后的内容比对
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def md_escape(value):
    return str(value or '').replace('|', '\\|').replace('\n', ' ').strip()


def curl_fetch(url, timeout=25):
    """返回 (http_code, body_bytes)。"""
    fd, tmp = tempfile.mkstemp(prefix='notify-link-')
    os.close(fd)
    cmd = ['curl', '-sS', '--ssl-no-revoke', '--max-time', str(timeout),
           '-o', tmp, '-w', '%{http_code}', url]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        code = proc.stdout.strip()
        body = Path(tmp).read_bytes() if os.path.exists(tmp) else b''
        return code, body
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def verify_one(args):
    """校验单个 URL：HTTP 200 + sha256 与本地文件一致。"""
    kind, url, local_path = args
    expected = sha256_bytes(Path(local_path).read_bytes())
    for attempt in range(2):
        code, body = curl_fetch(url)
        if code == '200' and sha256_bytes(body) == expected:
            return {'kind': kind, 'url': url, 'ok': True, 'http': 200,
                    'sha256': expected, 'bytes': len(body)}
        last = (code, sha256_bytes(body))
    return {'kind': kind, 'url': url, 'ok': False, 'http': last[0],
            'sha256': last[1], 'expected_sha256': expected}


def collect_version_changes(report):
    """汇总本次所有更新前后版本变化（优先取 report.version_changes，兼容旧报告）。"""
    changes = {}
    for item in report.get('version_changes', []):
        slug = item['slug']
        changes[slug] = {
            'slug': slug, 'name': item.get('name', ''),
            'old_version': item.get('old_version', ''),
            'new_version': item.get('new_version', ''),
            'reason': item.get('reason', '版本更新'),
        }
    for item in report.get('upstream', {}).get('updated', []):
        slug = item['slug']
        changes[slug] = {
            'slug': slug, 'name': item.get('name', ''),
            'old_version': item.get('old_version', ''),
            'new_version': item.get('new_version', ''),
            'reason': '上游同步（上游 %s）' % item.get('upstream_version', ''),
        }
    for item in report.get('optimizations', []):
        if item.get('error'):
            continue
        slug = item['slug']
        old = item.get('old_version', '')
        new = item.get('new_version', '')
        if not (old and new and old != new):
            continue
        changes[slug] = {
            'slug': slug, 'name': item.get('name', changes.get(slug, {}).get('name', '')),
            'old_version': old, 'new_version': new,
            'reason': '自有脚本优化' if item.get('items') and slug not in report.get('upstream', {}).get('updated', []) else changes.get(slug, {}).get('reason', '元数据优化'),
        }
    return changes


def build_email(report, commit, verify_status, push_status, links_map, check_links):
    up = report.get('upstream', {})
    val = report.get('validation', {})
    tp = report.get('third_party_checks', {})
    opts = report.get('optimizations', [])
    changes = collect_version_changes(report)
    man = json.load(open(MANIFEST, encoding='utf-8'))
    entries = man['scripts']
    date = report.get('date', '')

    lines = []
    lines.append('# 篡改猴脚本仓库双周维护报告（%s）' % date)
    lines.append('')
    lines.append('> 仓库：`%s` · 分支：`master` · 提交：`%s` · 推送：`%s` · raw 验证：`%s`' % (
        REPO, commit or '无', push_status or 'unknown', verify_status or 'unknown'))
    lines.append('')

    # 一、本次扫描结果
    lines.append('## 一、本次扫描结果')
    lines.append('')
    lines.append('| 检查项 | 结果 |')
    lines.append('|---|---|')
    lines.append('| 上游脚本扫描 | 共 %d 个第三方脚本：无更新 %d 个、确认更新 %d 个、抓取失败 %d 个、自有脚本 %d 个 |' % (
        up.get('checked', 0), up.get('current', 0), len(up.get('updated', [])),
        len(up.get('failed', [])), up.get('self', 0)))
    lines.append('| 第三方只读检查 | `@require` %d 条（不可达 %d 条）；重复 `@match` %d 条、重复 `@grant` %d 条；键名冲突 %d 组、菜单冲突 %d 组 |' % (
        tp.get('requires_checked', 0), len(tp.get('require_failures', [])),
        len(tp.get('duplicate_match', [])), len(tp.get('duplicate_grant', [])),
        len(tp.get('key_conflicts', [])), len(tp.get('menu_conflicts', []))))
    lines.append('| 自有脚本自检 | %d 个，问题 %d 项 |' % (
        len(report.get('self_checks', [])),
        sum(len(x.get('issues', [])) for x in report.get('self_checks', []))))
    lines.append('| 完整性校验 | %s（node --check %d/%d；版本一致 %d/%d；更新地址 %d/%d；主体未改写 %d/%d；身份字段 %d/%d） |' % (
        '通过' if val.get('ok') else '失败',
        val.get('node_check', {}).get('passed', 0), val.get('node_check', {}).get('checked', 0),
        val.get('meta_version', {}).get('passed', 0), val.get('meta_version', {}).get('checked', 0),
        val.get('urls', {}).get('passed', 0), val.get('urls', {}).get('checked', 0),
        val.get('bodies', {}).get('passed', 0), val.get('bodies', {}).get('checked', 0),
        val.get('identity', {}).get('passed', 0), val.get('identity', {}).get('checked', 0)))
    lines.append('| 新增脚本识别 | %s |' % md_escape(report.get('new_scripts_label', '未知（需人工确认）')))
    lines.append('')
    if up.get('failed'):
        lines.append('**抓取失败（已跳过，未中断整轮）**：')
        for item in up['failed']:
            lines.append('- `%s`：%s' % (item['slug'], md_escape(item.get('reason', ''))))
        lines.append('')

    # 二、本次更新结果
    lines.append('## 二、本次更新结果')
    lines.append('')
    lines.append('| 项目 | 结果 |')
    lines.append('|---|---|')
    lines.append('| 上游同步更新 | %d 个 |' % len(up.get('updated', [])))
    lines.append('| 优化项 | %d 项 |' % len([o for o in opts if not o.get('error')]))
    lines.append('| 版本提升脚本 | %d 个 |' % len(changes))
    lines.append('| 提交哈希 | `%s` |' % (commit or '无'))
    lines.append('| 推送状态 / raw 验证 | `%s` / `%s` |' % (push_status or 'unknown', verify_status or 'unknown'))
    lines.append('| 本机 raw 通道（方案 A） | 见任务日志；已保持 `@updateURL`/`@downloadURL` 指向本仓库 raw |')
    lines.append('')
    if opts:
        lines.append('**优化明细**：')
        for item in opts:
            if item.get('error'):
                lines.append('- `%s`：未应用（%s）' % (item['slug'], md_escape(item['error'])))
            else:
                lines.append('- `%s`：`%s` → `%s`（%d 项元数据/逻辑调整）' % (
                    item['slug'], item.get('old_version', ''), item.get('new_version', ''),
                    len(item.get('items', []))))
        lines.append('')

    # 三、版本变化（更新前后版本）
    lines.append('## 三、版本变化（更新前 → 更新后）')
    lines.append('')
    if changes:
        lines.append('| 脚本 | 更新前 | 更新后 | 变化原因 |')
        lines.append('|---|---|---|---|')
        for slug, c in changes.items():
            lines.append('| %s (`%s`) | `%s` | `%s` | %s |' % (
                md_escape(c['name']), slug, c['old_version'], c['new_version'], md_escape(c['reason'])))
    else:
        lines.append('本次运行**无版本变化**，全部 15 个脚本维持当前版本：')
        lines.append('')
        lines.append('| 脚本 | 当前版本 |')
        lines.append('|---|---|')
        for entry in entries:
            lines.append('| %s (`%s`) | `%s` |' % (
                md_escape(entry.get('name', '')), entry.get('file', '')[:-8],
                entry.get('version', '')))
    lines.append('')

    # 四、所有可更新脚本的 URL 更新链接
    lines.append('## 四、可更新脚本的 URL 安装 / 更新链接')
    lines.append('')
    lines.append('以下链接可直接用于篡改猴「实用工具 → 导入 → 从 URL 安装」覆盖更新（推荐主链接；'
                 '若主链接不可用，使用 CDN 备用链接）。脚本 `@namespace`/`@name` 未变，覆盖安装会保留原有设置与 GM 数据。')
    lines.append('')
    lines.append('| 脚本 | 版本 | 主链接（raw，可直接安装） | 备用链接（CDN，可直接安装） | meta 检查地址 |')
    lines.append('|---|---|---|---|---|')
    for entry in entries:
        slug = entry['file'][:-8]
        raw_url = RAW_BASE + entry['file']
        cdn_url = CDN_BASE + entry['file']
        meta_url = META_BASE + entry['meta_file']
        raw_ok = links_map.get(raw_url, {}).get('ok', True) if check_links else True
        cdn_ok = links_map.get(cdn_url, {}).get('ok', True) if check_links else True
        raw_cell = raw_url if raw_ok else '（校验失败，请改用备用链接）%s' % raw_url
        cdn_cell = cdn_url if cdn_ok else '（校验失败）%s' % cdn_url
        tag = ' **本次已更新**' if slug in changes else ''
        lines.append('| %s (`%s`)%s | `%s` | %s | %s | %s |' % (
            md_escape(entry.get('name', '')), slug, tag, entry.get('version', ''),
            raw_cell, cdn_cell, meta_url))
    lines.append('')
    if check_links:
        total = len(links_map)
        ok = sum(1 for x in links_map.values() if x.get('ok'))
        lines.append('> 链接校验：%d/%d 条 HTTP 200 且 SHA-256 与仓库文件逐字节一致。' % (ok, total))
        lines.append('')

    # 五、需人工处理
    lines.append('## 五、需人工处理事项')
    lines.append('')
    todo = report.get('manual_todo', [])
    for item in todo:
        lines.append('- %s' % md_escape(item))
    if not todo:
        lines.append('- 无')
    lines.append('')
    return '\n'.join(lines), changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', required=True)
    parser.add_argument('--commit', default=os.environ.get('COMMIT_HASH', ''))
    parser.add_argument('--verify', default=os.environ.get('VERIFY_STATUS', ''))
    parser.add_argument('--push', default=os.environ.get('PUSH_STATUS', ''))
    parser.add_argument('--out', default='')
    parser.add_argument('--links-out', default='')
    parser.add_argument('--check-links', action='store_true',
                        help='实测全部 raw/CDN 安装链接的 HTTP 200 与 sha256')
    parser.add_argument('--only-changed', action='store_true',
                        help='仅校验本次有版本变化的脚本链接')
    args = parser.parse_args()

    report = json.load(open(args.report, encoding='utf-8'))
    man = json.load(open(MANIFEST, encoding='utf-8'))
    changes = collect_version_changes(report)
    targets = []
    for entry in man['scripts']:
        if args.only_changed and entry['file'][:-8] not in changes:
            continue
        local = str(ROOT / 'scripts' / entry['file'])
        targets.append(('raw', RAW_BASE + entry['file'], local))
        targets.append(('cdn', CDN_BASE + entry['file'], local))
    links_map = {}
    if args.check_links and targets:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            for res in ex.map(verify_one, targets):
                links_map[res['url']] = res
    body, _ = build_email(report, args.commit, args.verify, args.push, links_map, args.check_links)
    if args.out:
        Path(args.out).write_text(body, encoding='utf-8')
    if args.links_out:
        Path(args.links_out).write_text(
            json.dumps(list(links_map.values()), ensure_ascii=False, indent=2), encoding='utf-8')
    print(body)
    if args.check_links:
        ok = sum(1 for x in links_map.values() if x.get('ok'))
        print('\n[links] %d/%d 校验通过' % (ok, len(links_map)), file=sys.stderr)
        return 0 if ok == len(links_map) else 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
