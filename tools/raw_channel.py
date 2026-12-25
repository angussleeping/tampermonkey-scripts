#!/usr/bin/env python3
"""方案 A：修复本机 raw.githubusercontent.com 链路，保持仓库 @updateURL/@downloadURL 不变。

原理：本机直连 185.199.108~111.133（raw.githubusercontent.com 的 Fastly IP）大量超时，
DevSidecar 官方规则又对 *.githubusercontent.com 强制 sni=baidu.com，导致间歇 500。
本工具仅针对本仓库路径，在 DevSidecar 用户配置中加装精确拦截规则：
    raw.githubusercontent.com/<owner>/<repo>/<ref>/(meta|scripts)/<file>
  -> https://cdn.jsdelivr.net/gh/<owner>/<repo>@<ref>/(meta|scripts)/<file>（真实 SNI）
并把响应缓存头修正为与 GitHub raw 一致的 max-age=300，避免 CDN 的 7 天浏览器缓存造成版本滞后。

子命令：
  check   实测 raw 通道完整一致率
  apply   备份并写入 DevSidecar 规则、重启生效、复测
  revert  从最近备份恢复用户配置、重启生效
  purge   同步推送后刷新 jsDelivr 边缘缓存（供工作流/定时任务调用）

所有写操作均先备份到 ~/.dev-sidecar/raw-channel-backups/，不改动其他域名规则，
也不改动仓库内 15 个脚本的 @updateURL / @downloadURL。
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DS_DIR = Path(os.environ.get('USERPROFILE', str(Path.home()))) / '.dev-sidecar'
CONFIG_JSON = DS_DIR / 'config.json'
RUNNING_JSON = DS_DIR / 'running.json'
BACKUP_DIR = DS_DIR / 'raw-channel-backups'
PROXY = 'http://127.0.0.1:31181'
REPO = 'angussleeping/tampermonkey-scripts'
RAW_BASE = 'https://raw.githubusercontent.com/' + REPO + '/master/'
CDN_BASE = 'https://cdn.jsdelivr.net/gh/' + REPO + '@master/'
PURGE_BASE = 'https://purge.jsdelivr.net/gh/' + REPO + '@master/'

# 仅匹配本仓库 meta/ 与 scripts/ 路径，不影响其他 GitHub 仓库或域名
RULE_KEY = r'^/angussleeping/tampermonkey-scripts/([^/]+)/(meta|scripts)/(.+)$'
RULE = {
    'replace': RULE_KEY,
    'proxy': ('https://cdn.jsdelivr.net/gh/angussleeping/tampermonkey-scripts@$1/$2/$3'),
    'sni': 'cdn.jsdelivr.net',
    'requestReplace': {'headers': {'accept-language': 'en-US,en;q=0.8'}},
    'responseReplace': {
        'headers': {
            'cache-control': 'max-age=300',
            'access-control-allow-origin': '*',
        }
    },
    'desc': '方案A：本仓库 raw 链路稳定化（转发 jsDelivr 官方 CDN，缓存 5 分钟），不改脚本更新地址',
}


def sha256_bytes(data):
    # Windows 工作区可能带 CRLF，而 git blob / CDN 为 LF；按规范化后的内容比对
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def curl_get(url, timeout=20, use_proxy=True):
    """返回 (http_code, body_bytes, headers_text)。"""
    fd, tmp = tempfile.mkstemp(prefix='raw-channel-')
    os.close(fd)
    hdr = tmp + '.hdr'
    cmd = ['curl', '-sS', '--ssl-no-revoke', '--max-time', str(timeout),
           '-D', hdr, '-o', tmp, '-w', '%{http_code}']
    if not use_proxy:
        cmd += ['--noproxy', '*']
    cmd.append(url)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        code = proc.stdout.strip()
        body = Path(tmp).read_bytes() if os.path.exists(tmp) else b''
        headers = Path(hdr).read_text(encoding='utf-8', errors='replace') if os.path.exists(hdr) else ''
        return code, body, headers
    finally:
        for p in (tmp, hdr):
            try:
                os.remove(p)
            except OSError:
                pass


def header_value(headers, name):
    m = re.search(r'^' + re.escape(name) + r':\s*(.+)$', headers, re.I | re.M)
    return m.group(1).strip() if m else ''


def probe(count=6, rel='scripts/Weibo-Chronological.user.js', use_proxy=True):
    """多次请求 raw 地址并与本地文件逐字节比对。"""
    local = ROOT / rel
    expected = sha256_file(local)
    url = RAW_BASE + rel
    codes = []
    ok = 0
    cache_control = ''
    acao = ''
    for _ in range(count):
        code, body, headers = curl_get(url, timeout=20, use_proxy=use_proxy)
        codes.append(code or '000')
        if code == '200' and sha256_bytes(body) == expected:
            ok += 1
            cache_control = header_value(headers, 'cache-control') or cache_control
            acao = header_value(headers, 'access-control-allow-origin') or acao
    return {
        'url': url,
        'expected_sha256': expected,
        'expected_bytes': local.stat().st_size,
        'ok': ok,
        'total': count,
        'codes': codes,
        'cache_control': cache_control,
        'access_control_allow_origin': acao,
    }


def backup_configs():
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    target = BACKUP_DIR / stamp
    target.mkdir(parents=True, exist_ok=True)
    saved = []
    for src in (CONFIG_JSON, RUNNING_JSON):
        if src.exists():
            dst = target / src.name
            shutil.copy2(src, dst)
            saved.append(str(dst))
    return target, saved


def latest_backup():
    if not BACKUP_DIR.exists():
        return None
    items = sorted((p for p in BACKUP_DIR.iterdir() if p.is_dir()), reverse=True)
    for item in items:
        if (item / CONFIG_JSON.name).exists():
            return item
    return None


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def devsidecar_restart():
    """重启 DevSidecar，使 config.json 生效。

    注意：若继承 ELECTRON_RUN_AS_NODE=1 或 NODE_OPTIONS，Electron 主程序会退化为
    纯 Node 进程并立即退出，因此必须清理这两个变量后以独立进程启动。
    """
    ps = (
        "$p = Get-CimInstance Win32_Process -Filter \"name='dev-sidecar.exe'\"; "
        "if ($p) { Stop-Process -Id $p.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }; "
        "Start-Sleep -Seconds 2"
    )
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps],
                   capture_output=True, text=True)
    # 强杀后 proper-lockfile 可能残留空锁目录，导致新实例无法启动
    lock = DS_DIR / 'dev-sidecar.lock'
    if lock.is_dir() and not any(lock.iterdir()):
        try:
            lock.rmdir()
        except OSError:
            pass
    exe = r'C:\Program Files\dev-sidecar\dev-sidecar.exe'
    env = {k: v for k, v in os.environ.items()
           if k not in ('ELECTRON_RUN_AS_NODE', 'NODE_OPTIONS')}
    subprocess.Popen(
        [exe, '--hideWindow=true'], env=env,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
    )
    # 直接探测 TCP 端口（代理只接受 CONNECT，GET 根路径会返回非 2xx）
    import socket
    for _ in range(30):
        sock = socket.socket()
        sock.settimeout(1)
        try:
            sock.connect(('127.0.0.1', 31181))
            return True
        except OSError:
            time.sleep(1)
        finally:
            sock.close()
    raise RuntimeError('DevSidecar 代理端口 31181 未在 30 秒内就绪')


def apply_rule():
    target, saved = backup_configs()
    cfg = load_json(CONFIG_JSON) if CONFIG_JSON.exists() else {}
    server = cfg.setdefault('server', {})
    intercepts = server.setdefault('intercepts', {})
    host_rules = intercepts.setdefault('raw.githubusercontent.com', {})
    existed = RULE_KEY in host_rules
    host_rules[RULE_KEY] = RULE
    save_json(CONFIG_JSON, cfg)
    devsidecar_restart()
    result = probe(6)
    print('备份目录: %s' % target)
    print('已写入规则: %s（%s）' % (RULE_KEY, '更新' if existed else '新增'))
    print('raw 复测: %d/%d 完整一致，codes=%s' % (result['ok'], result['total'], ' '.join(result['codes'])))
    print('cache-control: %s | ACAO: %s' % (result['cache_control'], result['access_control_allow_origin']))
    return 0 if result['ok'] == result['total'] else 2


def revert_rule():
    target = latest_backup()
    if not target:
        print('未找到可回退备份', file=sys.stderr)
        return 1
    shutil.copy2(target / CONFIG_JSON.name, CONFIG_JSON)
    devsidecar_restart()
    print('已从 %s 恢复 config.json' % target)
    return 0


def purge_changed(report_path):
    report = load_json(report_path)
    paths = set()
    for line in report.get('changed_files', []):
        line = line.strip()
        if line.startswith(('scripts/', 'meta/')) and line.endswith('.js'):
            paths.add(line)
    for item in report.get('upstream', {}).get('updated', []):
        slug = item.get('slug')
        if slug:
            paths.add('scripts/%s.user.js' % slug)
            paths.add('meta/%s.meta.js' % slug)
    for item in report.get('optimizations', []):
        slug = item.get('slug')
        if slug:
            paths.add('scripts/%s.user.js' % slug)
            paths.add('meta/%s.meta.js' % slug)
    if not paths:
        print('无变更文件需要刷新 CDN 缓存')
        return 0
    ok = 0
    for rel in sorted(paths):
        url = PURGE_BASE + rel
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'tampermonkey-scripts/1.0'})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode('utf-8', errors='replace'))
                if data.get('status') == 'finished':
                    ok += 1
                    print('purge ok: %s' % rel)
                else:
                    print('purge warn: %s -> %s' % (rel, data.get('status')))
        except Exception as exc:  # noqa: BLE001
            print('purge fail: %s -> %s' % (rel, exc))
    print('CDN 刷新完成: %d/%d' % (ok, len(paths)))
    return 0 if ok == len(paths) else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd')
    p_check = sub.add_parser('check', help='实测 raw 通道完整一致率')
    p_check.add_argument('--count', type=int, default=6)
    p_check.add_argument('--file', default='scripts/Weibo-Chronological.user.js')
    p_check.add_argument('--direct', action='store_true')
    sub.add_parser('apply', help='备份并写入 DevSidecar 规则、重启生效、复测')
    sub.add_parser('revert', help='从最近备份恢复用户配置')
    p_purge = sub.add_parser('purge', help='推送后刷新 jsDelivr 边缘缓存')
    p_purge.add_argument('--report', required=True)
    args = parser.parse_args()

    if args.cmd == 'check':
        res = probe(args.count, args.file, use_proxy=not args.direct)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res['ok'] == res['total'] else 2
    if args.cmd == 'apply':
        return apply_rule()
    if args.cmd == 'revert':
        return revert_rule()
    if args.cmd == 'purge':
        return purge_changed(args.report)
    parser.print_help()
    return 1


if __name__ == '__main__':
    sys.exit(main())
