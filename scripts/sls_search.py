# -*- coding: utf-8 -*-
"""按关键字 / URI 在指定 logstore 检索日志，支持按 traceId 追链路。
用法:
  python sls_search.py <logstore> <query> <hours> [max_lines]
  python sls_search.py <module>-backend delOrder 24
  python sls_search.py <module>-backend "routineOrder/delOrder" 24 50
"""
import sys, json, time, re

sys.stdout.reconfigure(encoding='utf-8')

import os, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sls_cli import get_logs as _cli_get_logs, PROJECT, ENDPOINT
from sls_auth import load_defaults, require_target
_defaults = load_defaults()
require_target(project=PROJECT, endpoint=ENDPOINT)


def get_logs(logstore, query="", frm=None, to=None, line=100, offset=0, reverse=True):
    return _cli_get_logs(query, frm=frm, to=to, line=line, offset=offset,
                         reverse=reverse, project=PROJECT, logstore=logstore,
                         endpoint=ENDPOINT)


def fetch_all(logstore, query, frm, to, max_lines=3000):
    out = []
    offset = 0
    while offset < max_lines:
        code, body = get_logs(logstore, query, frm=frm, to=to, line=100, offset=offset, reverse=False)
        if code != 200:
            print("HTTP %s: %s" % (code, body[:600]))
            break
        try:
            data = json.loads(body)
        except Exception:
            print("解析失败:", body[:600])
            break
        if not data:
            break
        out.extend(data)
        if len(data) < 100:
            break
        offset += len(data)
    return out


RE_TID = re.compile(r'\[(\S{8,})\s+(\S{8,})\]')
RE_OP  = re.compile(r'操作人\s*=\s*(\S+)')
RE_IP  = re.compile(r'IP\s*=\s*(\S+)')
RE_URI = re.compile(r'RUI\s*=\s*\[([^\]]*)\]')


def endpoint_of(content):
    """按 RUI 中的 /app/ 判定 PC 还是 APP 端（坑 F）"""
    m = RE_URI.search(content or "")
    if not m:
        return "?"
    return "APP" if "/app/" in m.group(1) else "PC"


def operator_of(content):
    m = RE_OP.search(content or "")
    return m.group(1) if m else "?"


def tstr(r):
    ts = r.get("__time__")
    return time.strftime("%m-%d %H:%M:%S", time.localtime(int(ts))) if ts else "?"


if __name__ == "__main__":
    logstore = sys.argv[1] if len(sys.argv) > 1 else _defaults.get("logstore", "<module>-backend")
    require_target(logstore=logstore)
    query = sys.argv[2] if len(sys.argv) > 2 else "delOrder"
    hours = int(sys.argv[3]) if len(sys.argv) > 3 else 24
    max_lines = int(sys.argv[4]) if len(sys.argv) > 4 else 100

    now = int(time.time())
    frm, to = now - hours * 3600, now
    print("Logstore: %s | 窗口: %s ~ %s (近 %d 小时)" % (
        logstore,
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(frm)),
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(to)), hours))

    recs = fetch_all(logstore, query, frm, to, max_lines=max_lines)
    print("命中: %d 条" % len(recs))
    for i, r in enumerate(recs):
        c = r.get("content", "")
        tid = "?"
        m = RE_TID.search(c)
        if m:
            tid = m.group(1)
        u = RE_URI.search(c)
        uri = u.group(1) if u else "-"
        pod = r.get("__tag__:_pod_name_", "?")
        op = operator_of(c)
        ep = endpoint_of(c)
        print("\n[%d] %s pod=%s trace=%s endpoint=%s operator=%s uri=%s" % (
            i, tstr(r), pod, tid, ep, op, uri))
        print("    " + c[:300].replace("\n", " "))
