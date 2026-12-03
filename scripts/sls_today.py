# -*- coding: utf-8 -*-
"""找今天最新的 /inc/dataCenter/syncStoreEstQuantity 请求；若给定物料编码，再定位它的入参 est* 字段。

用法: python sls_today.py [hours] [物料编码]
"""
import sys, json, time, re

sys.stdout.reconfigure(encoding='utf-8')

import os, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sls_cli import get_logs as _cli_get_logs, PROJECT, ENDPOINT, LOGSTORE
from sls_auth import require_target
require_target(PROJECT, LOGSTORE, ENDPOINT)


def get_logs(query="", frm=None, to=None, line=100, offset=0, reverse=True):
    return _cli_get_logs(query, frm=frm, to=to, line=line, offset=offset,
                         reverse=reverse, project=PROJECT, logstore=LOGSTORE,
                         endpoint=ENDPOINT)


def fetch_all(query, frm, to, max_lines=3000):
    out = []
    offset = 0
    while offset < max_lines:
        code, body = get_logs(query, frm=frm, to=to, line=100, offset=offset, reverse=False)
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
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts))) if ts else "?"


if __name__ == "__main__":
    hours = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    merch = sys.argv[2] if len(sys.argv) > 2 else None
    now = int(time.time())
    frm, to = now - hours * 3600, now
    print("窗口: %s ~ %s" % (
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(frm)),
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(to))))

    recs = fetch_all('syncStoreEstQuantity', frm, to)
    print("syncStoreEstQuantity 命中:", len(recs))

    # 请求行：含完整 URI /inc/dataCenter/syncStoreEstQuantity
    reqs = [r for r in recs if '/inc/dataCenter/syncStoreEstQuantity' in r.get('content', '')]
    print("其中请求行(/inc/dataCenter/...):", len(reqs))
    reqs.sort(key=lambda r: int(r.get('__time__', 0)))
    if not reqs:
        print("无请求日志记录，退出")
        sys.exit(0)

    latest = reqs[-1]
    print("\n===== 最新请求 @ %s =====" % tstr(latest))
    c = latest.get('content', '')
    m = re.match(r'^\S+ \S+\s+\w+\s+\[(\S+)\s+(\S+)\]', c)
    tid = m.group(1) if m else '?'
    span = m.group(2) if m else '?'
    print("traceId=", tid, "spanId=", span)
    print("耗时:", (re.search(r'耗时 = \[(\d+)\]', c) or [None, '?'])[1])
    # 打印请求行头部(不含超长 body)
    head = c[:500]
    print("HEAD:", head)
    print("body 总长:", len(c))

    # 把完整请求日志存盘
    with open("latest_request.txt", "w", encoding="utf-8") as f:
        f.write(c)
    print("已写入 latest_request.txt")

    # 在 body 里定位该物料的入参块（含 estQuantity / estQuality 等字段）
    # 兼容 JSON 风格 / 紧凑风格
    if not merch:
        print("\n(未指定物料编码，跳过入参字段定位；如需定位请加第二个参数传物料编码)")
    else:
        mc = re.escape(merch)
        for pat in [r'\{[^{}]*' + mc + r'[^{}]*\}', r'"merchandiseCode"\s*:\s*"' + mc + r'".{0,400}']:
            for mm in re.finditer(pat, c):
                seg = mm.group(0)
                print("\n--- 命中物料块 ---")
                print(seg[:700])
                # 提取 est* 字段
                for fld in re.findall(r'"(est[A-Za-z]+)"\s*:\s*("?-?\d+\.?\d*"?|null)', seg):
                    print("  字段:", fld)

        # 也全局搜 estQuality / estQuantity 紧跟该物料编码的上下文
        for kw in ['estQuality', 'estQuantity']:
            idx = c.find(merch)
            while idx != -1:
                window = c[max(0, idx - 200): idx + 200]
                if kw in window:
                    print("\n[上下文] %s 出现在 %s 附近:" % (kw, merch))
                    print(window)
                idx = c.find(merch, idx + 1)

    print("\n======== traceId %s 用于下一步追链路 =====" % tid)
    with open("latest_tid.txt", "w", encoding="utf-8") as f:
        f.write(tid)
