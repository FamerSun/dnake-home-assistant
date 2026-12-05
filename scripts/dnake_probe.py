#!/usr/bin/env python3
"""
狄耐克（Dnake）网关只读探测器。

用法：
    export DNAKE_GATEWAY=http://192.168.2.18
    export DNAKE_USER=admin
    export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
    python3 dnake_probe.py

只读：不会修改网关、路由器或 HA。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from typing import Any

import requests
from requests.auth import HTTPBasicAuth


def die(msg: str, code: int = 1) -> None:
    print(f"[error] {msg}", file=sys.stderr)
    raise SystemExit(code)


def get_json(session: requests.Session, url: str, *, timeout: float) -> Any:
    r = session.get(url, timeout=timeout)
    r.raise_for_status()
    try:
        return r.json()
    except ValueError:
        die(f"{url} 返回的不是 JSON（HTTP {r.status_code}）：{r.text[:200]}")


def main() -> None:
    p = argparse.ArgumentParser(description="Dnake gateway read-only probe")
    p.add_argument("--gateway", default=os.getenv("DNAKE_GATEWAY", "http://192.168.2.18"))
    p.add_argument("--user", default=os.getenv("DNAKE_USER", "admin"))
    p.add_argument("--password", default=os.getenv("DNAKE_PASSWORD"))
    p.add_argument("--timeout", type=float, default=8.0)
    p.add_argument("--delay", type=float, default=0.2, help="分页之间的间隔秒数")
    p.add_argument("--out", help="把原始结果写到 JSON（含 MAC/云端 ID，勿提交仓库）")
    args = p.parse_args()

    if not args.password:
        die("请设置 DNAKE_PASSWORD 环境变量或 --password")

    base = args.gateway.rstrip("/")
    s = requests.Session()
    s.auth = HTTPBasicAuth(args.user, args.password)

    # 1) 网关身份
    iot = get_json(s, f"{base}/smart/iot.info", timeout=args.timeout)
    if not isinstance(iot, dict):
        die(f"iot.info 结构异常：{iot!r}")
    from_dev = iot.get("devIotName")
    to_dev = iot.get("gwIotName")
    if not from_dev or not to_dev:
        die("iot.info 缺少 devIotName/gwIotName，可能不是狄耐克网关")

    # 2) 前端名称表
    device_info = get_json(s, f"{base}/smart/extra/device.info", timeout=args.timeout)
    zone_info = get_json(s, f"{base}/smart/extra/zone.info", timeout=args.timeout)
    floor_info = []
    try:
        floor_info = get_json(s, f"{base}/smart/extra/floor.info", timeout=args.timeout)
    except requests.HTTPError:
        pass

    def call(data: dict[str, Any]) -> dict[str, Any]:
        payload = dict(data)
        payload["uuid"] = str(uuid.uuid4())
        body = {"fromDev": from_dev, "toDev": to_dev, "data": payload}
        r = s.post(f"{base}/route.cgi?api=request", json=body, timeout=args.timeout)
        r.raise_for_status()
        try:
            j = r.json()
        except ValueError:
            die(f"route.cgi 返回非 JSON：{r.text[:200]}")
        if isinstance(j, dict) and isinstance(j.get("data"), dict):
            j = j["data"]
        if not isinstance(j, dict):
            die(f"route.cgi 结构异常：{j!r}")
        if j.get("result") != "ok":
            die(f"{data.get('action')} 失败：{j}")
        return j

    def read_all(fields: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for index in range(128):
            page = call({"action": "readDev", "fields": fields, "scope": "all", "index": index})
            chunk = page.get("devList") or []
            out.extend(chunk)
            if int(page.get("pageNo", 1)) >= int(page.get("totalPage", 1)):
                break
            if args.delay > 0:
                time.sleep(args.delay)
        return out

    profiles = read_all("profile")
    states = read_all("state")

    # 3) 汇总
    channels = [
        (d.get("devNo"), c.get("devCh"), c.get("devType"))
        for d in profiles
        for c in (d.get("chList") or [])
    ]
    named = [x for x in device_info if x.get("gatewayDeviceInfo")]
    zones = {z.get("zoneUid"): z.get("zoneName") for z in zone_info}
    gid = str(iot.get("gwIotName") or "")
    masked = f"{gid[:2]}***" if len(gid) > 4 else "***"
    print(f"gateway      : {masked}")
    print(f"sdk/coor     : {iot.get('sdkVersion')} / {iot.get('coorVersion')}")
    print(f"device.info  : {len(device_info)} entries, {len(named)} with gatewayDeviceInfo")
    print(f"zone.info    : {len(zone_info)} zones: {', '.join(str(v) for v in zones.values())}")
    print(f"floor.info   : {len(floor_info)} floors")
    print(f"profiles     : {len(profiles)} devices, {len(channels)} channels")
    print(f"states       : {len(states)} items")
    missing = [c for c in channels if not any((x.get("devNo"), x.get("devCh")) == (c[0], c[1]) for x in states)]
    print(f"missing state: {len(missing)} channels")
    if missing:
        print("  devNos:", sorted({c[0] for c in missing}))

    if args.out:
        bundle = {
            "iot": {k: iot.get(k) for k in ("devIotName", "gwIotName", "sdkVersion", "coorVersion")},
            "device_info": device_info,
            "zone_info": zone_info,
            "floor_info": floor_info,
            "profiles": profiles,
            "states": states,
        }
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False, indent=2)
        print(f"raw json     : {args.out}  (含 MAC/云端 ID，勿提交仓库)")


if __name__ == "__main__":
    main()
