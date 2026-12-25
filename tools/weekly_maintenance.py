#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
每周维护闭环（GitHub Actions 版）。

流程:
  1. 读取 scripts-manifest.json；
  2. 对 origin=third_party 的脚本先抓 upstream_meta / upstream_download，解析 @version；
  3. 仅对确认有新版的脚本下载完整代码，按 build_from_export.py 的规则重新注入
     本仓库 @updateURL / @downloadURL，并保证 @version 严格大于仓库当前版本；
  4. 自有脚本做实质优化审查（本脚本支持声明式补丁），第三方脚本只做只读检查；
  5. 重建 meta / README / CHANGELOG / manifest；
  6. 运行 node --check、meta/user 版本一致性、更新地址、主体未被意外改写等校验；
  7. 写出 JSON 报告，供 workflow 输出到 Actions 运行摘要。

本脚本不负责 git 提交/推送/raw 地址验证，这些由 workflow 在拿到报告后执行。
单个上游抓取失败只记录并跳过，不会中断整轮。
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_from_export as B  # noqa: E402
import sync_upstream as S  # noqa: E402

SCRIPTS = os.path.join(ROOT, 'scripts')
META = os.path.join(ROOT, 'meta')
MAN_FILE = os.path.join(ROOT, 'scripts-manifest.json')
OPT_FILE = os.path.join(HERE, 'optimizations.json')
CHANGELOG = os.path.join(ROOT, 'CHANGELOG.md')

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0 Safari/537.36 '
      'tampermonkey-scripts-weekly (+https://github.com/angussleeping/tampermonkey-scripts)')


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def read_text(path):
    with open(path, 'rb') as f:
        return f.read().decode('utf-8', errors='replace')


def write_text(path, text):
    with open(path, 'wb') as f:
        f.write(text.encode('utf-8'))


def script_path(entry):
    return os.path.join(SCRIPTS, entry['file'])


def meta_path(entry):
    return os.path.join(META, entry['meta_file'])


def slug_of(entry):
    return entry['file'][:-len('.user.js')]


def userscript_block(code):
    m = re.search(r'//\s*==UserScript==.*?//\s*==/UserScript==', code, re.S)
    return m.group(0) if m else ''


def version_of(code):
    block = re.search(r'//\s*==UserScript==(.*?)//\s*==/UserScript==', code, re.S)
    body = block.group(1) if block else code
    m = re.search(r'//\s*@version\s+(\S+)', body)
    return m.group(1) if m else ''


def body_of(code):
    marker = '// ==/UserScript=='
    i = code.find(marker)
    return code[i + len(marker):] if i >= 0 else code


def hash_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def identity_of(code):
    block = userscript_block(code)
    return {k: B.first(block, k) for k in ('namespace', 'name', 'author', 'license')}


def bump_last(value):
    nums = [int(x) for x in re.findall(r'\d+', B.norm_version(value or '0'))] or [0]
    nums[-1] += 1
    return '.'.join(str(n) for n in nums)


def target_version(upstream, current):
    """上游版本更高时采用上游版本号；否则递增当前版本末位，保证篡改猴能感知更新。"""
    up = B.norm_version(upstream)
    if B.is_version_newer(up, current):
        return up
    return bump_last(current)


def fetch_text(url, timeout=45, retries=3):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA,
                'Accept': 'text/plain, */*',
                'Cache-Control': 'no-cache',
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            if len(data) < 200:
                raise ValueError('响应过短（%d 字节）' % len(data))
            return data.decode('utf-8', errors='replace')
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
    raise last


def http_status(url, timeout=20):
    """先 HEAD 再 GET；部分 CDN（如 codeberg）会拒绝完整 Chrome UA，回退到短 UA。"""
    clean = url.split('#', 1)[0]
    last = None
    for ua in (UA, 'Mozilla/5.0'):
        for method in ('HEAD', 'GET'):
            try:
                req = urllib.request.Request(clean, method=method, headers={
                    'User-Agent': ua,
                    'Accept': '*/*',
                })
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    if method == 'GET':
                        resp.read(1)
                    return resp.status
            except Exception as exc:  # noqa: BLE001
                last = exc
    raise last


def node_check_text(code, label):
    fd, path = tempfile.mkstemp(prefix='weekly-check-', suffix='.js')
    os.close(fd)
    try:
        write_text(path, code)
        proc = subprocess.run(['node', '--check', path], capture_output=True, text=True)
        return proc.returncode == 0, (proc.stderr or proc.stdout).strip()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def md_escape(value):
    return str(value or '').replace('|', '\\|').replace('\n', ' ').strip()


# ---------------------------------------------------------------------------
# 上游检查
# ---------------------------------------------------------------------------

def check_upstream(entry):
    slug = slug_of(entry)
    result = {
        'slug': slug,
        'file': entry['file'],
        'name': entry.get('name', ''),
        'origin': entry.get('origin', ''),
        'manifest_version': entry.get('version', ''),
        'baseline_version': entry.get('original_version', ''),
        'status': 'skipped',
        'errors': [],
    }
    if entry.get('origin') != 'third_party':
        result['status'] = 'self'
        result['reason'] = '自有脚本，不检查上游'
        return result
    if not entry.get('enabled', True):
        result['status'] = 'disabled'
        result['reason'] = 'manifest 中标记为 disabled'
        return result

    meta_url = (entry.get('upstream_meta') or '').strip()
    dl_url = (entry.get('upstream_download') or entry.get('file_url') or '').strip()
    upstream = ''
    source = ''
    full_code = None

    if meta_url:
        try:
            text = fetch_text(meta_url)
            upstream = version_of(text)
            if upstream:
                source = 'meta'
            else:
                result['errors'].append('meta 中未找到 @version')
        except Exception as exc:  # noqa: BLE001
            result['errors'].append('meta 抓取失败: %s' % exc)

    if not upstream and dl_url:
        try:
            full_code = fetch_text(dl_url)
            upstream = version_of(full_code)
            if upstream:
                source = 'download' if not source else source + '+download'
            else:
                result['errors'].append('上游代码中未找到 @version')
        except Exception as exc:  # noqa: BLE001
            result['errors'].append('上游代码抓取失败: %s' % exc)

    if not upstream:
        result['status'] = 'failed'
        result['reason'] = '抓取/解析失败，已跳过'
        return result

    current = version_of(read_text(script_path(entry))) or entry.get('version', '')
    manifest_v = entry.get('version', '')
    baseline = entry.get('original_version', '')
    newer_than_manifest = B.is_version_newer(upstream, manifest_v)
    newer_than_baseline = B.is_version_newer(upstream, baseline)
    result.update({
        'upstream_version': upstream,
        'source': source,
    })
    if full_code is not None:
        result['_full_code'] = full_code

    if newer_than_manifest or newer_than_baseline:
        result['status'] = 'update'
        result['reason'] = '上游 %s 高于 manifest %s / 基线 %s' % (
            upstream, manifest_v or '—', baseline or '—')
    else:
        result['status'] = 'current'
        result['reason'] = '上游 %s 不高于当前仓库版本 %s' % (upstream, current or manifest_v)
    return result


# ---------------------------------------------------------------------------
# 同步
# ---------------------------------------------------------------------------

def sync_entry(entry, check, patches, today):
    slug = slug_of(entry)
    dl_url = (entry.get('upstream_download') or entry.get('file_url') or '').strip()
    full_code = check.get('_full_code')
    if not full_code:
        full_code = fetch_text(dl_url)
    if '==UserScript==' not in full_code[:8192] or '==/UserScript==' not in full_code[:32768]:
        raise ValueError('返回内容不是用户脚本')

    stripped = S.strip_banner(full_code)
    incoming = version_of(stripped) or check.get('upstream_version', '')
    if not incoming:
        raise ValueError('上游缺少 @version')
    current = version_of(read_text(script_path(entry))) or entry.get('version', '')
    target = target_version(incoming, current)

    old_bump = patches.get(slug, {}).get('version_bump')
    old_b_opt = (B.OPT_PATCHES.get(slug) or {}).get('version_bump')
    B.OPT_PATCHES.setdefault(slug, {})['version_bump'] = target
    patches.setdefault(slug, {})['version_bump'] = target
    upstream_identity = {}

    try:
        patched, info = B.patch_code(
            stripped, slug,
            entry.get('upstream_meta', ''), dl_url, entry.get('file_url', ''),
        )
        if '==/UserScript==' not in patched[:32768]:
            raise ValueError('打补丁后元数据块损坏')
        if version_of(patched) != target:
            raise ValueError('打补丁后 @version 不是目标版本 %s' % target)
        upstream_identity = identity_of(stripped)
        if identity_of(patched) != upstream_identity:
            raise ValueError('@namespace/@name/@author/@license 被意外改动')
        ok, err = node_check_text(patched, slug)
        if not ok:
            raise ValueError('node --check 失败: %s' % err)
    except Exception:
        # 回滚补丁表中的版本，避免留下与文件不一致的记录
        if old_bump is None:
            patches.get(slug, {}).pop('version_bump', None)
        else:
            patches.setdefault(slug, {})['version_bump'] = old_bump
        if old_b_opt is None:
            B.OPT_PATCHES.get(slug, {}).pop('version_bump', None)
        else:
            B.OPT_PATCHES.setdefault(slug, {})['version_bump'] = old_b_opt
        raise

    write_text(script_path(entry), patched)
    entry.update({
        'version': target,
        'original_version': incoming,
        'version_bumped_from': incoming,
        'version_normalized': B.norm_version(incoming) != incoming,
        'optimized': bool(info.get('applied')),
        'optimizations': info.get('applied') or [],
    })
    return {
        'slug': slug,
        'name': entry.get('name', ''),
        'old_version': current,
        'new_version': target,
        'upstream_version': incoming,
        'upstream_body_hash': hash_text(body_of(stripped)),
        'upstream_identity': upstream_identity,
        'applied': info.get('applied') or [],
    }


# ---------------------------------------------------------------------------
# 自有脚本优化（声明式补丁，默认无补丁时不改动）
# ---------------------------------------------------------------------------

def apply_self_optimizations(entry, patches):
    slug = slug_of(entry)
    opt = patches.get(slug) or {}
    if not any(opt.get(k) for k in ('replace_meta', 'add_grant', 'replace_code')):
        return None

    code = read_text(script_path(entry))
    applied = []
    new_code = code

    # 元数据替换
    for rep in opt.get('replace_meta') or []:
        field = rep.get('field')
        old = (rep.get('old') or '').strip()
        new = rep.get('new') or ''
        name = rep.get('name')
        if field == 'resource' and name:
            pat = re.compile(r'(//[ \t]*@resource[ \t]+' + re.escape(name) + r'[ \t]+)(\S+)')
        else:
            pat = re.compile(r'(//[ \t]*@' + re.escape(field or '') + r'[ \t]+)(\S+)')
        m = pat.search(new_code)
        if not m:
            continue
        if m.group(2) == new:
            continue
        if m.group(2) != old:
            continue
        new_code = new_code[:m.start(2)] + new + new_code[m.end(2):]
        applied.append({'field': field, 'name': name or '', 'old': old, 'new': new,
                        'reason': rep.get('reason', '')})

    # 补声明 @grant
    declared = set(re.findall(r'//[ \t]*@grant[ \t]+(\S+)', new_code))
    nl = '\r\n' if '\r\n' in new_code else '\n'
    for grant in opt.get('add_grant') or []:
        if grant in declared:
            continue
        anchor = '// ==/UserScript=='
        new_code = new_code.replace(anchor, '// @grant        ' + grant + nl + anchor, 1)
        declared.add(grant)
        applied.append({'field': 'grant', 'name': grant, 'old': '(未声明)', 'new': grant,
                        'reason': opt.get('grant_reason', '')})

    # 代码级补丁（仅限未超过阈值的脚本）
    if len(new_code.encode('utf-8')) <= B.LARGE_THRESHOLD:
        new_code = B.apply_code_replacements(new_code, opt.get('replace_code'), applied, nl)

    if not applied:
        return None

    current = version_of(code)
    target = opt.get('version_bump') or ''
    if not B.is_version_newer(target, current):
        target = bump_last(current)
    new_code = re.sub(r'(//[ \t]*@version[ \t]+)\S+', lambda m: m.group(1) + target,
                      new_code, count=1)
    ok, err = node_check_text(new_code, slug)
    if not ok:
        return {'slug': slug, 'name': entry.get('name', ''), 'error': 'node --check 失败: %s' % err}

    patches.setdefault(slug, {})['version_bump'] = target
    write_text(script_path(entry), new_code)
    entry.update({
        'version': target,
        'version_bumped_from': current,
        'optimized': True,
        'optimizations': applied,
    })
    return {
        'slug': slug,
        'name': entry.get('name', ''),
        'old_version': current,
        'new_version': target,
        'items': applied,
    }


# ---------------------------------------------------------------------------
# 第三方只读检查
# ---------------------------------------------------------------------------

def gm_keys(code):
    keys = re.findall(r"GM_(?:get|set|delete)Value\s*\(\s*['\"]([^'\"]+)['\"]", code)
    keys += re.findall(r"GM\.(?:get|set|delete)Value\s*\(\s*['\"]([^'\"]+)['\"]", code)
    return set(keys)


def gm_menus(code):
    return set(re.findall(r"GM_registerMenuCommand\s*\(\s*['\"]([^'\"]+)['\"]", code))


def health_checks(man):
    third = [e for e in man['scripts'] if e.get('origin') == 'third_party']
    codes = {slug_of(e): read_text(script_path(e)) for e in third}
    blocks = {slug: userscript_block(code) for slug, code in codes.items()}

    requires = {}
    duplicate_match = []
    duplicate_grant = []
    grant_none = []
    for slug, block in blocks.items():
        for url in B.meta_values(block, 'require'):
            requires.setdefault(url, []).append(slug)
        matches = B.meta_values(block, 'match') + B.meta_values(block, 'include')
        seen = set()
        for m in matches:
            if m in seen:
                duplicate_match.append({'slug': slug, 'value': m})
            seen.add(m)
        grants = B.meta_values(block, 'grant')
        seen = set()
        for g in grants:
            if g in seen:
                duplicate_grant.append({'slug': slug, 'value': g})
            seen.add(g)
        if 'none' in grants and len(grants) > 1:
            grant_none.append({'slug': slug, 'grants': grants})

    unique_requires = list(requires)
    statuses = {}
    if unique_requires:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futures = {ex.submit(http_status, u): u for u in unique_requires}
            for fut in concurrent.futures.as_completed(futures):
                url = futures[fut]
                try:
                    statuses[url] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    statuses[url] = 'ERROR: %s' % exc
    require_failures = [
        {'url': url, 'scripts': sorted(set(requires[url])), 'status': status}
        for url, status in statuses.items()
        if not (isinstance(status, int) and 200 <= status < 400)
    ]

    key_map = {}
    menu_map = {}
    for slug, code in codes.items():
        for k in gm_keys(code):
            key_map.setdefault(k, set()).add(slug)
        for title in gm_menus(code):
            menu_map.setdefault(title, set()).add(slug)
    key_conflicts = [{'key': k, 'scripts': sorted(v)} for k, v in key_map.items() if len(v) > 1]
    menu_conflicts = [{'title': t, 'scripts': sorted(v)} for t, v in menu_map.items() if len(v) > 1]

    return {
        'requires_checked': len(unique_requires),
        'require_failures': require_failures,
        'duplicate_match': duplicate_match,
        'duplicate_grant': duplicate_grant,
        'grant_none_conflicts': grant_none,
        'key_conflicts': key_conflicts,
        'menu_conflicts': menu_conflicts,
    }


def self_checks(man):
    out = []
    for entry in man['scripts']:
        if entry.get('origin') != 'self':
            continue
        code = read_text(script_path(entry))
        block = userscript_block(code)
        issues = []
        requires = B.meta_values(block, 'require')
        if requires:
            issues.append('仍依赖 @require: %s' % ', '.join(requires))
        numeric_intervals = [int(x) for x in re.findall(r'\bsetInterval\s*\([^,]+,\s*(\d+)', code)]
        high = [x for x in numeric_intervals if x < 1000]
        if high:
            issues.append('存在高频 setInterval: %s' % high)
        notes = []
        if 'MutationObserver' in code:
            notes.append('已使用 MutationObserver')
        if 'setInterval' in code:
            notes.append('保留低频兜底定时器')
        if not requires:
            notes.append('无外部 @require 依赖')
        out.append({
            'slug': slug_of(entry),
            'name': entry.get('name', ''),
            'issues': issues,
            'notes': notes,
        })
    return out


# ---------------------------------------------------------------------------
# 文档与清单
# ---------------------------------------------------------------------------

def regenerate_meta_and_manifest(man, today):
    for entry in man['scripts']:
        code = read_text(script_path(entry))
        block = userscript_block(code)
        meta_text = block or code
        mnl = '\r\n' if '\r\n' in meta_text else '\n'
        slimmed = B.slim_meta(meta_text, B.META_SLIM)
        payload = (slimmed.rstrip('\r\n') + mnl).encode('utf-8')
        with open(meta_path(entry), 'wb') as f:
            f.write(payload)
        entry['meta_bytes'] = len(payload)
        entry['size_bytes'] = len(code.encode('utf-8'))
        entry['oversize'] = entry['size_bytes'] > B.LARGE_THRESHOLD
        entry['version'] = version_of(code) or entry.get('version', '')

    per_matches = {}
    for entry in man['scripts']:
        block = userscript_block(read_text(script_path(entry)))
        per_matches[slug_of(entry)] = B.meta_values(block, 'match') + B.meta_values(block, 'include')
    man['generated_at'] = today
    man['script_count'] = len(man['scripts'])
    man['large_script_threshold_bytes'] = B.LARGE_THRESHOLD
    man['site_overlaps'] = B.compute_overlaps(per_matches)

    with open(MAN_FILE, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(man, f, ensure_ascii=False, indent=2)
    B.write_readme(ROOT, man)


def changelog_section(report):
    up = report['upstream']
    lines = ['## %s — 每周自动维护（GitHub Actions）' % report['date'], '']
    lines.append('- **运行**：%s（run `%s`）。' % (
        report.get('trigger') or '定时/手动', report.get('run_id') or 'local'))
    lines.append('- **上游核对**：检查 %d 个第三方脚本，更新 %d 个，无更新 %d 个，失败 %d 个。' % (
        up.get('checked', 0), len(up.get('updated', [])),
        up.get('current', 0), len(up.get('failed', []))))
    for item in up.get('updated', []):
        lines.append('  - `%s`：`%s` → `%s`（上游 `%s`）。' % (
            item['slug'], item['old_version'], item['new_version'], item['upstream_version']))
    for item in up.get('failed', []):
        lines.append('  - 抓取失败、已跳过：`%s`（%s）。' % (item['slug'], item.get('reason', '')))

    opts = report.get('optimizations', [])
    if opts:
        lines.append('- **优化**：')
        for item in opts:
            if item.get('error'):
                lines.append('  - `%s`：优化未应用（%s）。' % (item['slug'], item['error']))
            else:
                lines.append('  - `%s`：`%s` → `%s`。' % (
                    item['slug'], item.get('old_version', ''), item.get('new_version', '')))
                for entry in item.get('items', []):
                    if entry.get('field') == 'grant':
                        lines.append('    - 补声明 `@grant %s`。' % entry.get('name', ''))
                    elif entry.get('field') == 'code':
                        lines.append('    - 代码补丁 `%s`。' % (entry.get('name') or '未命名'))
                    else:
                        lines.append('    - `@%s`%s：`%s` → `%s`。' % (
                            entry.get('field', ''), (' ' + entry['name']) if entry.get('name') else '',
                            entry.get('old', ''), entry.get('new', '')))
    else:
        lines.append('- **自有脚本优化**：自检通过，本周未发现需要改动的问题。')

    tp = report.get('third_party_checks', {})
    lines.append('- **第三方只读检查**：`@require` %d 条，不可达 %d 条；重复 `@match` %d 条、重复 `@grant` %d 条；键名冲突 %d 组、菜单冲突 %d 组。' % (
        tp.get('requires_checked', 0), len(tp.get('require_failures', [])),
        len(tp.get('duplicate_match', [])), len(tp.get('duplicate_grant', [])),
        len(tp.get('key_conflicts', [])), len(tp.get('menu_conflicts', []))))
    lines.append('- **新增脚本识别**：%s' % report.get('new_scripts_note', '需人工执行。'))

    val = report.get('validation', {})
    lines.append('- **校验**：%s（node --check %d/%d；meta/user 版本一致 %d/%d；更新地址正确 %d/%d；第三方主体未意外改写 %d/%d）。' % (
        '通过' if val.get('ok') else '存在失败项',
        val.get('node_check', {}).get('passed', 0), val.get('node_check', {}).get('checked', 0),
        val.get('meta_version', {}).get('passed', 0), val.get('meta_version', {}).get('checked', 0),
        val.get('urls', {}).get('passed', 0), val.get('urls', {}).get('checked', 0),
        val.get('bodies', {}).get('passed', 0), val.get('bodies', {}).get('checked', 0)))
    todo = report.get('manual_todo', [])
    lines.append('- **需人工处理**：%s' % ('；'.join(todo) if todo else '无。'))
    lines.append('')
    return lines


def upsert_changelog(report):
    if not os.path.exists(CHANGELOG):
        return
    text = read_text(CHANGELOG)
    lines = text.split('\n')
    section = changelog_section(report)
    prefix = '## %s — 每周自动维护（GitHub Actions）' % report['date']
    idx = next((i for i, line in enumerate(lines) if line.startswith(prefix)), None)
    if idx is not None:
        end = next((j for j in range(idx + 1, len(lines)) if lines[j].startswith('## ')), len(lines))
        new_lines = lines[:idx] + section + lines[end:]
    else:
        insert_at = next((i for i, line in enumerate(lines) if line.startswith('## ')), len(lines))
        new_lines = lines[:insert_at] + section + lines[insert_at:]
    with open(CHANGELOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(new_lines))


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def validate(man, snapshot, sync_results):
    node_failed = []
    node_checked = 0
    for entry in man['scripts']:
        node_checked += 1
        proc = subprocess.run(['node', '--check', script_path(entry)],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            node_failed.append({
                'slug': slug_of(entry),
                'error': (proc.stderr or proc.stdout).strip()[:800],
            })

    meta_mismatch = []
    for entry in man['scripts']:
        user_v = version_of(read_text(script_path(entry)))
        meta_v = version_of(read_text(meta_path(entry)))
        if not user_v or user_v != meta_v:
            meta_mismatch.append({
                'slug': slug_of(entry),
                'user_version': user_v,
                'meta_version': meta_v,
            })

    url_bad = []
    for entry in man['scripts']:
        expected_update = B.META_BASE + entry['meta_file']
        expected_download = B.RAW_BASE + entry['file']
        for kind, path in (('user', script_path(entry)), ('meta', meta_path(entry))):
            text = read_text(path)
            if not re.search(r'//\s*@updateURL\s+' + re.escape(expected_update) + r'\s*$', text, re.M):
                url_bad.append({'slug': slug_of(entry), 'kind': kind, 'field': 'updateURL'})
            if not re.search(r'//\s*@downloadURL\s+' + re.escape(expected_download) + r'\s*$', text, re.M):
                url_bad.append({'slug': slug_of(entry), 'kind': kind, 'field': 'downloadURL'})

    updated = {x['slug']: x for x in sync_results}
    body_changed = []
    identity_changed = []
    body_checked = 0
    identity_checked = 0
    for entry in man['scripts']:
        slug = slug_of(entry)
        snap = snapshot[slug]
        code = read_text(script_path(entry))
        if entry.get('origin') == 'third_party':
            body_checked += 1
            new_body_hash = hash_text(body_of(code))
            if slug in updated:
                expected = updated[slug]['upstream_body_hash']
                applied = updated[slug].get('applied') or []
                has_code_patch = any(a.get('field') == 'code' for a in applied)
                if new_body_hash != expected and not has_code_patch:
                    body_changed.append({'slug': slug, 'reason': '与上游主体不一致且无代码补丁'})
            elif new_body_hash != snap['body_hash']:
                body_changed.append({'slug': slug, 'reason': '未同步脚本的主体发生变化'})

            identity_checked += 1
            if slug in updated:
                expected_id = updated[slug]['upstream_identity']
            else:
                expected_id = snap['identity']
            if identity_of(code) != expected_id:
                identity_changed.append({'slug': slug})
    ok = not (node_failed or meta_mismatch or url_bad or body_changed or identity_changed)
    return {
        'ok': ok,
        'node_check': {'checked': node_checked, 'passed': node_checked - len(node_failed), 'failed': node_failed},
        'meta_version': {'checked': len(man['scripts']), 'passed': len(man['scripts']) - len(meta_mismatch), 'mismatched': meta_mismatch},
        'urls': {'checked': len(man['scripts']) * 2, 'passed': len(man['scripts']) * 2 - len(url_bad), 'bad': url_bad},
        'bodies': {'checked': body_checked, 'passed': body_checked - len(body_changed), 'unexpected': body_changed},
        'identity': {'checked': identity_checked, 'passed': identity_checked - len(identity_changed), 'changed': identity_changed},
    }


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

def collect_git_info():
    status = subprocess.run(['git', '-C', ROOT, 'status', '--porcelain'],
                            capture_output=True, text=True).stdout.strip()
    diff = subprocess.run(['git', '-C', ROOT, 'diff', '--stat'],
                          capture_output=True, text=True).stdout.strip()
    return {
        'changed_files': [x for x in status.splitlines() if x.strip()],
        'diff_stat': diff,
    }


def build_verify_targets(man, updated_slugs):
    entries = man['scripts']
    if not entries:
        return []
    updated = [e for e in entries if slug_of(e) in updated_slugs]
    stable = [e for e in entries if slug_of(e) not in updated_slugs]
    meta_entry = (updated or stable)[0]
    user_entry = (stable or updated)[0]
    if user_entry is meta_entry and len(entries) > 1:
        user_entry = entries[1] if entries[1] is not meta_entry else entries[0]
    return [
        {'kind': 'meta', 'url': B.META_BASE + meta_entry['meta_file'],
         'name': meta_entry.get('name', ''), 'version': meta_entry.get('version', ''),
         'file': meta_entry['meta_file']},
        {'kind': 'user', 'url': B.RAW_BASE + user_entry['file'],
         'name': user_entry.get('name', ''), 'version': user_entry.get('version', ''),
         'file': user_entry['file']},
    ]


def print_summary(report, commit, verify_status, push_status):
    up = report.get('upstream', {})
    val = report.get('validation', {})
    opts = report.get('optimizations', [])
    tp = report.get('third_party_checks', {})
    print('## 每周维护运行结果')
    print('')
    print('| 项目 | 结果 |')
    print('|------|------|')
    print('| 运行日期 | %s |' % report.get('date', ''))
    print('| 触发方式 | %s |' % md_escape(report.get('trigger') or '定时/手动'))
    print('| 上游更新数量 | **%d** 个 |' % len(up.get('updated', [])))
    print('| 优化项 | %d 项 |' % len([o for o in opts if not o.get('error')]))
    print('| 是否发现新增脚本 | %s |' % md_escape(report.get('new_scripts_label', '未知（需人工确认）')))
    print('| 提交哈希 | `%s` |' % (commit or '无'))
    print('| 推送状态 | %s |' % (push_status or 'unknown'))
    print('| raw 地址验证 | %s |' % (verify_status or 'unknown'))
    print('| 校验结果 | %s |' % ('通过' if val.get('ok') else '失败'))
    print('| 需人工处理 | %s |' % md_escape('；'.join(report.get('manual_todo', [])) or '无'))
    print('')

    if up.get('updated'):
        print('### 上游更新')
        for item in up['updated']:
            print('- `%s`：`%s` → `%s`（上游 `%s`）' % (
                item['slug'], item['old_version'], item['new_version'], item['upstream_version']))
        print('')
    if report.get('version_changes'):
        print('### 版本变化（更新前 → 更新后）')
        for item in report['version_changes']:
            print('- `%s`：`%s` → `%s`' % (
                item['slug'], item['old_version'], item['new_version']))
        print('')
    if up.get('failed'):
        print('### 上游抓取失败（已跳过，未中断整轮）')
        for item in up['failed']:
            print('- `%s`：%s' % (item['slug'], md_escape(item.get('reason', ''))))
        print('')
    if opts:
        print('### 优化项')
        for item in opts:
            if item.get('error'):
                print('- `%s`：未应用（%s）' % (item['slug'], md_escape(item['error'])))
            else:
                print('- `%s`：`%s` → `%s`' % (
                    item['slug'], item.get('old_version', ''), item.get('new_version', '')))
                for entry in item.get('items', []):
                    print('  - `@%s`%s：`%s` → `%s`' % (
                        entry.get('field'), (' ' + entry['name']) if entry.get('name') else '',
                        entry.get('old', ''), entry.get('new', '')))
        print('')

    print('### 第三方只读检查')
    print('- `@require` 检查 %d 条，不可达 %d 条' % (
        tp.get('requires_checked', 0), len(tp.get('require_failures', []))))
    print('- 重复 `@match` %d 条、重复 `@grant` %d 条、`@grant none` 混用 %d 个' % (
        len(tp.get('duplicate_match', [])), len(tp.get('duplicate_grant', [])),
        len(tp.get('grant_none_conflicts', []))))
    print('- 键名冲突 %d 组、菜单冲突 %d 组' % (
        len(tp.get('key_conflicts', [])), len(tp.get('menu_conflicts', []))))
    if tp.get('require_failures'):
        print('')
        print('| 不可达 @require | 涉及脚本 | 状态 |')
        print('|-----------------|----------|------|')
        for item in tp['require_failures']:
            print('| `%s` | %s | %s |' % (
                md_escape(item['url']), '、'.join(item['scripts']), md_escape(item['status'])))
    print('')

    print('### 新增脚本识别')
    print(report.get('new_scripts_note', '需人工执行。'))
    print('')

    print('### 校验明细')
    print('- `node --check`：%d/%d 通过' % (
        val.get('node_check', {}).get('passed', 0), val.get('node_check', {}).get('checked', 0)))
    print('- meta/user `@version` 一致：%d/%d' % (
        val.get('meta_version', {}).get('passed', 0), val.get('meta_version', {}).get('checked', 0)))
    print('- 更新地址：%d/%d 正确' % (
        val.get('urls', {}).get('passed', 0), val.get('urls', {}).get('checked', 0)))
    print('- 第三方主体：%d/%d 未意外改写' % (
        val.get('bodies', {}).get('passed', 0), val.get('bodies', {}).get('checked', 0)))
    print('- 身份字段（namespace/name/author/license）：%d/%d 保持不变' % (
        val.get('identity', {}).get('passed', 0), val.get('identity', {}).get('checked', 0)))
    for key, label in (('node_check', 'node --check 失败'),
                       ('meta_version', '版本不一致'),
                       ('urls', '更新地址异常'),
                       ('bodies', '主体意外变化'),
                       ('identity', '身份字段变化')):
        data = val.get(key, {})
        items = data.get('failed') or data.get('mismatched') or data.get('bad') or data.get('unexpected') or data.get('changed') or []
        if items:
            print('')
            print('**%s**：' % label)
            for item in items:
                print('- `%s`：%s' % (item.get('slug', '?'), md_escape(item.get('reason') or item.get('error') or item.get('field') or item.get('kind') or '')))
    print('')

    if report.get('changed_files'):
        print('### 本次变更文件')
        print('```')
        for line in report['changed_files']:
            print(line)
        print('```')
        print('')
    if report.get('diff_stat'):
        print('### git diff --stat')
        print('```')
        print(report['diff_stat'])
        print('```')
        print('')


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def run(args):
    man = json.load(open(MAN_FILE, encoding='utf-8'))
    opt_all = json.load(open(OPT_FILE, encoding='utf-8'))
    patches = opt_all.setdefault('patches', {})
    today = datetime.date.today().isoformat()
    run_id = os.environ.get('GITHUB_RUN_ID', 'local')
    trigger = 'workflow_dispatch' if os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' else (
        os.environ.get('GITHUB_EVENT_NAME') or 'local')

    snapshot = {}
    for entry in man['scripts']:
        code = read_text(script_path(entry))
        snapshot[slug_of(entry)] = {
            'body_hash': hash_text(body_of(code)),
            'identity': identity_of(code),
            'version': version_of(code),
        }

    entries = man['scripts']
    checks = []
    if args.skip_upstream:
        for entry in entries:
            checks.append({
                'slug': slug_of(entry), 'file': entry['file'], 'name': entry.get('name', ''),
                'origin': entry.get('origin', ''), 'status': 'skipped',
                'reason': '本次运行通过参数跳过上游检查',
            })
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            checks = list(ex.map(check_upstream, entries))

    checks_by_slug = {c['slug']: c for c in checks}
    sync_results = []
    sync_failures = []
    for entry in entries:
        check = checks_by_slug[slug_of(entry)]
        if check.get('status') != 'update':
            continue
        try:
            result = sync_entry(entry, check, patches, today)
            sync_results.append(result)
            print('[sync] %-44s %s -> %s（上游 %s）' % (
                result['slug'], result['old_version'], result['new_version'], result['upstream_version']))
        except Exception as exc:  # noqa: BLE001
            check['status'] = 'failed'
            check['errors'].append(str(exc))
            check['reason'] = '同步失败，已保留仓库原文件: %s' % exc
            sync_failures.append({'slug': check['slug'], 'reason': str(exc)})
            print('[fail] %-44s %s' % (check['slug'], exc))

    optimizations = []
    for item in sync_results:
        if item.get('applied'):
            optimizations.append({
                'slug': item['slug'], 'name': item['name'],
                'old_version': item['old_version'], 'new_version': item['new_version'],
                'items': item['applied'],
            })
    self_changed = False
    for entry in entries:
        if entry.get('origin') != 'self':
            continue
        try:
            result = apply_self_optimizations(entry, patches)
            if result:
                optimizations.append(result)
                if not result.get('error'):
                    self_changed = True
                print('[self] %-44s %s' % (result['slug'], result.get('error') or (
                    '%s -> %s' % (result.get('old_version'), result.get('new_version')))))
        except Exception as exc:  # noqa: BLE001
            optimizations.append({'slug': slug_of(entry), 'name': entry.get('name', ''),
                                  'error': str(exc)})
            print('[self] %-44s 失败: %s' % (slug_of(entry), exc))

    third_party = health_checks(man)
    self_check = self_checks(man)

    if sync_results or self_changed:
        opt_all['updated_at'] = today
        with open(OPT_FILE, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(opt_all, f, ensure_ascii=False, indent=2)

    regenerate_meta_and_manifest(man, today)

    updated_slugs = {x['slug'] for x in sync_results}
    validation = validate(man, snapshot, sync_results)

    upstream_updated = [
        {'slug': x['slug'], 'name': x['name'], 'old_version': x['old_version'],
         'new_version': x['new_version'], 'upstream_version': x['upstream_version']}
        for x in sync_results
    ]
    version_changes = []
    for entry in entries:
        slug = slug_of(entry)
        old_ver = snapshot.get(slug, {}).get('version', '')
        new_ver = version_of(read_text(script_path(entry)))
        if old_ver and new_ver and old_ver != new_ver:
            version_changes.append({
                'slug': slug, 'name': entry.get('name', ''),
                'old_version': old_ver, 'new_version': new_ver,
            })
    upstream_failed = [c for c in checks if c.get('status') == 'failed']
    upstream_current = [c for c in checks if c.get('status') == 'current']
    upstream_self = [c for c in checks if c.get('status') == 'self']
    upstream_skipped = [c for c in checks if c.get('status') in ('skipped', 'disabled')]

    manual_todo = []
    if check_failed := (sync_failures or upstream_failed):
        manual_todo.append('检查上游抓取/同步失败项：%s' % '、'.join(
            x['slug'] for x in (sync_failures + [c for c in upstream_failed if c.get('slug') not in {f['slug'] for f in sync_failures}])))
    if third_party.get('require_failures'):
        manual_todo.append('确认不可达的 @require：%s' % '、'.join(
            x['url'] for x in third_party['require_failures'][:5]))
    if third_party.get('key_conflicts') or third_party.get('menu_conflicts'):
        manual_todo.append('排查跨脚本 GM 键名 / 菜单冲突')
    if validation.get('node_check', {}).get('failed'):
        manual_todo.append('修复 node --check 失败的脚本')
    if validation.get('meta_version', {}).get('mismatched'):
        manual_todo.append('修复 meta/user @version 不一致')
    if validation.get('urls', {}).get('bad'):
        manual_todo.append('修复 @updateURL/@downloadURL')
    if validation.get('bodies', {}).get('unexpected'):
        manual_todo.append('核对第三方脚本主体意外变化')
    if validation.get('identity', {}).get('changed'):
        manual_todo.append('核对 @namespace/@name/@author/@license 变化')
    for item in self_check:
        if item.get('issues'):
            manual_todo.append('自有脚本 %s：%s' % (item['slug'], '；'.join(item['issues'])))

    # 去重并保持顺序
    seen = set()
    manual_todo = [x for x in manual_todo if not (x in seen or seen.add(x))]

    git_info = collect_git_info()
    report = {
        'date': today,
        'run_id': run_id,
        'trigger': trigger,
        'upstream': {
            'checked': sum(1 for c in checks
                           if c.get('origin') == 'third_party'
                           and c.get('status') not in ('skipped', 'disabled')),
            'updated': upstream_updated,
            'current': len(upstream_current),
            'failed': [{'slug': c['slug'], 'reason': c.get('reason', ''), 'errors': c.get('errors', [])}
                       for c in upstream_failed],
            'self': len(upstream_self),
            'skipped': [{'slug': c['slug'], 'reason': c.get('reason', '')} for c in upstream_skipped],
        },
        'optimizations': optimizations,
        'version_changes': version_changes,
        'self_checks': self_check,
        'third_party_checks': third_party,
        'new_scripts': 'unknown',
        'new_scripts_label': '未知（需人工确认）',
        'new_scripts_note': ('新增脚本识别需人工执行：Actions Linux 环境无法访问本机桌面导出文件'
                             '（C:\\Users\\...\\Desktop\\篡改猴脚本集合.txt）与 Chrome 扩展存储目录，'
                             '请在本机运行导出/比对流程确认是否有新增脚本。'),
        'validation': validation,
        'manual_todo': manual_todo,
        'changed_files': git_info['changed_files'],
        'diff_stat': git_info['diff_stat'],
    }
    upsert_changelog(report)
    # CHANGELOG 变更后重新采集一次，确保报告里的文件列表包含它
    git_info = collect_git_info()
    report['changed_files'] = git_info['changed_files']
    report['diff_stat'] = git_info['diff_stat']

    report_path = args.report or os.path.join(os.environ.get('RUNNER_TEMP', ROOT), 'weekly-report.json')
    os.makedirs(os.path.dirname(os.path.abspath(report_path)) or '.', exist_ok=True)
    with open(report_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    verify_path = args.verify_targets or os.path.join(os.path.dirname(os.path.abspath(report_path)), 'verify-targets.json')
    with open(verify_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(build_verify_targets(man, updated_slugs), f, ensure_ascii=False, indent=2)

    print()
    print('=== 汇总 ===')
    print('上游更新: %d 个，无更新: %d 个，失败: %d 个' % (
        len(upstream_updated), len(upstream_current), len(upstream_failed)))
    print('优化项: %d 个' % len([o for o in optimizations if not o.get('error')]))
    print('校验: %s' % ('通过' if validation.get('ok') else '失败'))
    print('报告: %s' % report_path)
    print('校验目标: %s' % verify_path)
    if args.github_output:
        with open(args.github_output, 'a', encoding='utf-8') as f:
            f.write('changed=%s\n' % ('true' if report['changed_files'] else 'false'))
            f.write('validation_ok=%s\n' % ('true' if validation.get('ok') else 'false'))
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', default='')
    parser.add_argument('--verify-targets', default='')
    parser.add_argument('--skip-upstream', action='store_true',
                        default=os.environ.get('SKIP_UPSTREAM', '').lower() == 'true')
    parser.add_argument('--summary', action='store_true')
    parser.add_argument('--commit', default=os.environ.get('COMMIT_HASH', ''))
    parser.add_argument('--verify', default=os.environ.get('VERIFY_STATUS', ''))
    parser.add_argument('--push', default=os.environ.get('PUSH_STATUS', ''))
    parser.add_argument('--github-output', default=os.environ.get('GITHUB_OUTPUT', ''))
    args = parser.parse_args()

    if args.summary:
        report_path = args.report or os.path.join(os.environ.get('RUNNER_TEMP', ROOT), 'weekly-report.json')
        if not os.path.exists(report_path):
            print('## 每周维护运行结果')
            print('')
            print('维护脚本未生成报告，请查看上方日志。')
            return 0
        report = json.load(open(report_path, encoding='utf-8'))
        print_summary(report, args.commit, args.verify, args.push)
        return 0

    return run(args)


if __name__ == '__main__':
    sys.exit(main())
