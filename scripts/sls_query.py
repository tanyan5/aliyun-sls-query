# -*- coding: utf-8 -*-
"""阿里云 SLS 查询指定 logstore 近 15 分钟日志（aliyun CLI 方式，不走 AK/SK 签名）"""
import sys, json, time

sys.stdout.reconfigure(encoding='utf-8')

import os, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sls_cli import get_logs, PROJECT, ENDPOINT, LOGSTORE
from sls_auth import require_target
require_target(PROJECT, LOGSTORE, ENDPOINT)


SQLS = {
    "uri": r"""* | select regexp_extract(content, 'RUI = \[([^\]]*)\]', 1) as uri, count(*) as cnt group by uri order by cnt desc limit 60""",
    "api": r"""* | select regexp_extract(content, '\[inc\]-\[([^\]]*)\]', 1) as api, count(*) as cnt group by api order by cnt desc limit 40""",
    "level": r"""* | select regexp_extract(content, '^\d{4}-\d{2}-\d{2} \S+ (ERROR|WARN|INFO|DEBUG)', 1) as lvl, count(*) as cnt group by lvl order by cnt desc""",
    "slow": r"""* | select regexp_extract(content, 'RUI = \[([^\]]*)\]', 1) as uri, max(cast(regexp_extract(content, '耗时 = \[(\d+)\]', 1) as bigint)) as max_ms, avg(cast(regexp_extract(content, '耗时 = \[(\d+)\]', 1) as bigint)) as avg_ms, count(*) as cnt group by uri having max_ms is not null order by max_ms desc limit 15""",
    "err": r"""ERROR | select content order by __time__ desc limit 20""",
}


def run(mode="analyze"):
    import time as _t
    now = int(_t.time())
    print("时间窗口: %s ~ %s (近15分钟, 本地时间 GMT+8)" % (
        _t.strftime("%H:%M:%S", _t.localtime(now - 900)),
        _t.strftime("%H:%M:%S", _t.localtime(now))))
    for name, q in SQLS.items():
        if mode != "analyze" and mode != name:
            continue
        code, body = get_logs(q, line=100)
        print("\n===== %s (code=%s) =====" % (name, code))
        try:
            data = json.loads(body)
            if name == "err":
                for r in data[:15]:
                    print(" ", r.get("content", "")[:200])
            else:
                for r in data:
                    print("  " + json.dumps(r, ensure_ascii=False))
        except Exception:
            print(body[:1500])


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "sample"
    if mode == "analyze" or mode in SQLS:
        run(mode)
    elif mode == "sample":
        code, body = get_logs("", line=5)
        print("code=", code)
        try:
            data = json.loads(body)
            print("count=", len(data))
            for i, rec in enumerate(data[:5]):
                print("\n--- record %d ---" % i)
                print(json.dumps(rec, ensure_ascii=False)[:1500])
        except Exception:
            print(body[:2000])
    else:
        q = sys.argv[2]
        code, body = get_logs(q, line=100, power_sql=True)
        print("code=", code)
        print(body[:6000])
