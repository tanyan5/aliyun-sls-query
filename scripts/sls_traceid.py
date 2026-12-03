# -*- coding: utf-8 -*-
"""按 traceId 拉取整条链路日志（含跨线程），本地打印全文。
用法: python sls_traceid.py <traceId> [hours] [logstore]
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


def tstr(r):
    ts = r.get("__time__")
    return time.strftime("%m-%d %H:%M:%S", time.localtime(int(ts))) if ts else "?"


if __name__ == "__main__":
    tid = sys.argv[1]
    hours = int(sys.argv[2]) if len(sys.argv) > 2 else 48
    logstore = sys.argv[3] if len(sys.argv) > 3 else _defaults.get("logstore", "<module>-backend")
    require_target(logstore=logstore)
    now = int(time.time())
    frm, to = now - hours * 3600, now
    print("Logstore: %s | traceId: %s | 窗口近 %d 小时" % (logstore, tid, hours))
    recs = fetch_all(logstore, tid, frm, to, max_lines=2000)
    print("链路日志条数: %d\n" % len(recs))
    # 按时间排序
    recs.sort(key=lambda r: int(r.get("__time__", 0)))
    for r in recs:
        print("[%s] %s" % (tstr(r), r.get("content", "")))
