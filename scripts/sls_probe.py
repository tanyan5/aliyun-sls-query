# -*- coding: utf-8 -*-
"""阿里云 SLS 探测：project 所在 region 与 logstore 列表（aliyun CLI 方式）

原理：对候选 region 逐个调 `aliyun sls ListLogStores`，首个成功返回即为命中。
用法:
  python sls_probe.py                          # 用 SLS_PROJECT 默认值探测
  SLS_PROJECT=k8s-log-xxxx python sls_probe.py # 指定 project 探测
"""
import sys, os, json

sys.stdout.reconfigure(encoding='utf-8')

import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sls_auth import load_defaults, require_target
import sls_cli

_defaults = load_defaults()
PROJECT = os.environ.get("SLS_PROJECT", _defaults.get("project", "k8s-log-<project-id>"))
require_target(project=PROJECT)

REGIONS = [
    "cn-hangzhou", "cn-beijing", "cn-shanghai", "cn-shenzhen", "cn-guangzhou",
    "cn-qingdao", "cn-zhangjiakou", "cn-huhehaote", "cn-wulanchabu", "cn-chengdu",
    "cn-nanjing", "cn-fuzhou", "cn-wuhan-lr", "cn-hongkong",
    "ap-southeast-1", "ap-southeast-2", "ap-southeast-3", "ap-southeast-5",
    "ap-southeast-6", "ap-southeast-7", "ap-northeast-1", "ap-northeast-2",
    "ap-south-1", "us-west-1", "us-east-1", "eu-west-1", "eu-central-1",
    "cn-hangzhou-finance", "cn-shanghai-finance-1", "cn-shenzhen-finance-1",
    "cn-beijing-finance-1", "cn-hangzhou-boe", "cn-beijing-nmg",
]


def probe():
    found = []
    for r in REGIONS:
        code, body = sls_cli.list_logstores(PROJECT, region=r)
        if code == 200:
            found.append((r, body))
            print("[HIT] region=%s" % r)
            break
        else:
            print("[..] %-24s %s" % (r, body[:90].replace("\n", " ")))
    return found


if __name__ == "__main__":
    hits = probe()
    print("\n=== RESULT ===")
    print(json.dumps([h[0] for h in hits], ensure_ascii=False))
    if hits:
        region, body = hits[0]
        print("logstores in region=%s:" % region)
        print(body[:3000])
