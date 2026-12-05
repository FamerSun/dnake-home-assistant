#!/usr/bin/env python3
"""
把狄耐克网关的「房间 + 设备名」写入 Home Assistant 实体名和区域。

默认只处理能在 /smart/extra/device.info 里找到的 41 个设备；
三联面板未绑定的 12 个空调/新风通道保持原样。

用法：
    export DNAKE_GATEWAY=http://192.168.2.18
    export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
    export HA_URL=http://192.168.2.10:8123
    export HA_TOKEN='<HA_LONG_LIVED_TOKEN>'
    python3 apply_entity_names.py --dry-run   # 先看
    python3 apply_entity_names.py             # 再写

注意：会修改 HA 的实体名/区域，不会改 entity_id。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

import requests
import websocket
from requests.auth import HTTPBasicAuth


def die(msg: str, code: int = 1) -> None:
    print(f"[error] {msg}", file=sys.stderr)
    raise SystemExit(code)


class HA:
    def __init__(self, url: str, token: str, timeout: float = 20.0):
        ws_url = url.rstrip("/")
        if ws_url.startswith("https://"):
            ws_url = "wss://" + ws_url[len("https://"):]
        elif ws_url.startswith("http://"):
            ws_url = "ws://" + ws_url[len("http://"):]
        if not ws_url.endswith("/api/websocket"):
            ws_url += "/api/websocket"
        self.ws = websocket.create_connection(ws_url, timeout=timeout)
        self._id = 0
        first = self._recv()
        if first.get("type") != "auth_required":
            die(f"HA WebSocket 握手异常：{first}")
        self.ws.send(json.dumps({"type": "auth", "access_token": token}))
        auth = self._recv()
        if auth.get("type") != "auth_ok":
            die(f"HA 认证失败：{auth}")

    def _recv(self) -> dict[str, Any]:
        return json.loads(self.ws.recv())

    def call(self, msg_type: str, **kwargs: Any) -> Any:
        self._id += 1
        payload = {"id": self._id, "type": msg_type}
        payload.update(kwargs)
        self.ws.send(json.dumps(payload))
        while True:
            msg = self._recv()
            if msg.get("id") == self._id:
                if not msg.get("success"):
                    die(f"{msg_type} 失败：{msg.get('error')}")
                return msg.get("result")


def parse_entity(entity_id: str) -> tuple[int, int, str] | None:
    m = re.match(r"light\.deng_guang_(\d+)_(\d+)$", entity_id)
    if m:
        return int(m.group(1)), int(m.group(2)), "light"
    m = re.match(r"climate\.kong_diao_57_(\d+)$", entity_id)
    if m:
        return 57, int(m.group(1)), "ac"
    m = re.match(r"climate\.di_nuan_(\d+)_3$", entity_id)
    if m:
        return int(m.group(1)), 3, "floor"
    if entity_id == "fan.xin_feng_70_1":
        return 70, 1, "fresh"
    return None


def main() -> None:
    p = argparse.ArgumentParser(description="Apply Dnake room/device names to HA")
    p.add_argument("--gateway", default=os.getenv("DNAKE_GATEWAY", "http://192.168.2.18"))
    p.add_argument("--user", default=os.getenv("DNAKE_USER", "admin"))
    p.add_argument("--password", default=os.getenv("DNAKE_PASSWORD"))
    p.add_argument("--ha-url", default=os.getenv("HA_URL", "http://homeassistant.local:8123"))
    p.add_argument("--ha-token", default=os.getenv("HA_TOKEN"))
    p.add_argument("--timeout", type=float, default=10.0)
    p.add_argument("--dry-run", action="store_true", help="只打印，不写 HA")
    args = p.parse_args()

    if not args.password:
        die("请设置 DNAKE_PASSWORD")
    if not args.ha_token:
        die("请设置 HA_TOKEN")

    base = args.gateway.rstrip("/")
    s = requests.Session()
    s.auth = HTTPBasicAuth(args.user, args.password)
    device_info = s.get(f"{base}/smart/extra/device.info", timeout=args.timeout).json()
    zone_info = s.get(f"{base}/smart/extra/zone.info", timeout=args.timeout).json()
    zones = {z.get("zoneUid"): z.get("zoneName") for z in zone_info}
    by_key: dict[tuple[int, int], dict[str, Any]] = {}
    for d in device_info:
        g = d.get("gatewayDeviceInfo") or {}
        if g.get("devNo") is None or g.get("devCh") is None:
            continue
        by_key[(int(g["devNo"]), int(g["devCh"]))] = d

    ha = HA(args.ha_url, args.ha_token, args.timeout)
    entities = [e for e in ha.call("config/entity_registry/list") if e.get("platform") == "dnake_home"]
    areas = {a["name"]: a["area_id"] for a in ha.call("config/area_registry/list")}

    updates: list[tuple[str, str, str]] = []  # entity_id, name, area
    for e in entities:
        eid = e.get("entity_id", "")
        parsed = parse_entity(eid)
        if not parsed:
            continue
        no, ch, kind = parsed
        d = by_key.get((no, ch))
        if not d:
            continue
        zone = zones.get(d.get("zoneUid"), "") or ""
        dev_name = d.get("devName") or ""
        area = zone
        if dev_name.startswith("厨房"):
            area = "厨房"
        elif dev_name.startswith("餐厅"):
            area = "餐厅"
        if no == 64:
            area = "厨房"
        if kind == "light":
            if no == 64 and dev_name == "橱柜灯带":
                name = dev_name
            elif dev_name.startswith(area) or dev_name.startswith(("餐厅", "厨房", "客厅")):
                name = dev_name
            else:
                name = f"{area}{dev_name}" if area else dev_name
        elif kind == "ac":
            name = "中弘空调网关" if (no == 57 and ch == 1) else f"{area}空调"
        elif kind == "floor":
            name = f"{area}地暖"
        else:
            name = f"{area}新风"
        updates.append((eid, name, area))

    print(f"{'DRY-RUN ' if args.dry_run else ''}plan: {len(updates)} entities")
    for eid, name, area in updates:
        print(f"  {eid:45s} -> {name}  [{area}]")

    if args.dry_run:
        return

    for area in sorted({u[2] for u in updates if u[2]}):
        if area not in areas:
            res = ha.call("config/area_registry/create", name=area)
            areas[area] = res["area_id"]
            print(f"created area: {area}")

    ok = 0
    for eid, name, area in updates:
        ha.call(
            "config/entity_registry/update",
            entity_id=eid,
            name=name,
            area_id=areas.get(area),
        )
        ok += 1
    print(f"updated: {ok}/{len(updates)}")


if __name__ == "__main__":
    main()
