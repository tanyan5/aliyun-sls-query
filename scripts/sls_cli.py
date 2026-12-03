# -*- coding: utf-8 -*-
"""统一阿里云 SLS 查询底层（aliyun CLI 方式，不使用 AK/SK 签名）。

背景：运维已关闭 AK 直连权限，本技能统一改走 aliyun CLI 的 OAuth 登录。
CLI 自动管理凭据刷新，脚本本身不接触、不存储任何密钥。

依赖：本机安装 aliyun CLI 并完成 OAuth 登录（`aliyun login`）。
CLI 路径：环境变量 SLS_ALIYUN_CLI > PATH 中的 aliyun > 常见安装位置探测。

对外接口（与旧版「自签名 HTTP」实现的返回格式完全兼容）：
  get_logs(query, frm, to, line, offset, reverse, power_sql, project, logstore, endpoint)
      -> (code, body)  body 为日志 JSON **数组**字符串（与旧版 HTTP 接口一致）
  list_logstores(project=None, region=None) -> (code, body)
  list_projects(region=None) -> (code, body)

查询目标配置（优先级：环境变量 > sls_defaults.local.json > 占位符）：
  SLS_PROJECT / SLS_LOGSTORE / SLS_ENDPOINT
"""
import os
import json
import shutil
import subprocess
import sys
import time
import pathlib

sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sls_auth import load_defaults, require_target

_defaults = load_defaults()

PROJECT  = os.environ.get("SLS_PROJECT",  _defaults.get("project",  "k8s-log-<project-id>"))
ENDPOINT = os.environ.get("SLS_ENDPOINT", _defaults.get("endpoint", "cn-hangzhou.log.aliyuncs.com"))
LOGSTORE = os.environ.get("SLS_LOGSTORE", _defaults.get("logstore", "<module>-backend"))


def find_cli():
    """定位 aliyun CLI 可执行文件。"""
    p = (os.environ.get("SLS_ALIYUN_CLI") or "").strip()
    if p and (os.path.isfile(p) or shutil.which(p)):
        return p
    w = shutil.which("aliyun")
    if w:
        return w
    for cand in ("D:\\AliyunCLI\\aliyun.exe",):
        if os.path.isfile(cand):
            return cand
    raise RuntimeError(
        "未找到 aliyun CLI 可执行文件。请任选其一：\n"
        "  1) 安装 aliyun CLI 并确保命令行可直接执行 aliyun\n"
        "  2) 完成登录: aliyun login（浏览器 OAuth，token 由 CLI 自动刷新）\n"
        "  3) 用环境变量 SLS_ALIYUN_CLI 指定 CLI 绝对路径"
    )


def region_of(endpoint):
    """cn-hangzhou.log.aliyuncs.com -> cn-hangzhou"""
    return (endpoint or "cn-hangzhou.log.aliyuncs.com").split(".")[0]


def _run_cli(args, timeout=120):
    """执行 `aliyun sls <args...>`，返回 (stdout, err_text)。stdout=None 表示调用失败。"""
    exe = find_cli()
    cmd = [exe, "sls"] + list(args)
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout,
                              encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return None, "CLI 调用超时(%ss): sls %s" % (timeout, " ".join(args[:2]))
    except Exception as e:
        return None, "CLI 调用异常: %s" % e
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return None, err or out or ("CLI 退出码 %s" % proc.returncode)
    return out, err


def _parse(out):
    """解析 CLI 的 JSON 输出；失败返回 None。"""
    try:
        return json.loads(out)
    except Exception:
        return None


def get_logs(query="", frm=None, to=None, line=10, offset=0, reverse=True,
             power_sql=False, project=None, logstore=None, endpoint=None):
    """查询日志。返回 (code, body)，body 为日志 JSON 数组字符串（兼容旧版格式）。"""
    now = int(time.time())
    frm = int(frm) if frm is not None else now - 900
    to = int(to) if to is not None else now
    project = project or PROJECT
    logstore = logstore or LOGSTORE
    endpoint = endpoint or ENDPOINT
    require_target(project=project, logstore=logstore, endpoint=endpoint)

    payload = {
        "from": frm, "to": to,
        "query": query if query else "*",
        "line": int(line), "offset": int(offset),
        "reverse": bool(reverse),
    }
    if power_sql:
        payload["powerSql"] = True

    out, err = _run_cli([
        "GetLogs",
        "--project", project,
        "--region", region_of(endpoint),
        "--logstore", logstore,
        "--body", json.dumps(payload, ensure_ascii=False),
    ], timeout=120)
    if out is None:
        return -1, err
    d = _parse(out)
    if d is None:
        return -1, out[:2000]
    if isinstance(d, dict) and "data" in d:
        return 200, json.dumps(d["data"], ensure_ascii=False)
    if isinstance(d, dict) and ("errorCode" in d or "message" in d):
        return -1, out[:2000]
    if isinstance(d, list):
        return 200, json.dumps(d, ensure_ascii=False)
    return -1, out[:2000]


def list_logstores(project=None, region=None):
    """列出 project 下的 logstore。返回 (code, body)，body 为 {"logstores":[...]}。"""
    project = project or PROJECT
    require_target(project=project)
    region = region or region_of(ENDPOINT)
    out, err = _run_cli(["ListLogStores", "--project", project, "--region", region],
                        timeout=60)
    if out is None:
        return -1, err
    d = _parse(out)
    if isinstance(d, dict) and "logstores" in d:
        return 200, json.dumps({"logstores": d["logstores"]}, ensure_ascii=False)
    return -1, out[:2000] or str(err)


def list_projects(region=None):
    """列出某 region 下全部 project。返回 (code, body)，body 为 {"projects":[...]}。"""
    region = region or region_of(ENDPOINT)
    out, err = _run_cli(["ListProject", "--region", region], timeout=60)
    if out is None:
        return -1, err
    d = _parse(out)
    if isinstance(d, dict) and "projects" in d:
        return 200, json.dumps({"projects": d["projects"]}, ensure_ascii=False)
    return -1, out[:2000] or str(err)


if __name__ == "__main__":
    # 冒烟自检：列出默认目标的 logstore，并拉最近 5 分钟 3 条日志
    require_target(PROJECT, LOGSTORE, ENDPOINT)
    code, body = list_logstores()
    print("=== ListLogStores (code=%s) ===" % code)
    print(body[:1200])
    code, body = get_logs(line=3, reverse=True)
    print("\n=== GetLogs 近5分钟 (code=%s) ===" % code)
    print(body[:1500])
