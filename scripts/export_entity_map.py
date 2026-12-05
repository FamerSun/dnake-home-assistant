#!/usr/bin/env python3
"""
导出「狄耐克网关房间/设备 → Home Assistant 实体」映射 CSV。

数据源：
  - 网关：/smart/extra/device.info、/smart/extra/zone.info（HTTP Basic）
  - HA ：WebSocket config/entity_registry/list

用法：
    export DNAKE_GATEWAY=http://192.168.2.18
    export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
    export HA_URL=http://192.168.2.10:8123
    export HA_TOKEN='<HA_LONG_LIVED_TOKEN>'
    python3 export_entity_map.py --out entity_map.csv

只读：不会修改 HA。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from typing import Any

import requests
import websocket
from requests.auth import HTTPBasicAuth

LABELS = {256: "灯光", 1536: "空调", 1792: "新风", 2048: "地暖"}


def die(msg: str, code: int = 1) -> None:
    print(f"[error] {msg}", file=sys.stderr)
    raise SystemExit(code)


def fetch_json(session: requests.Session, url: str, timeout: float) -> Any:
    r = session.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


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
    """把 entity_id 解析成 (devNo, devCh, kind)；解析不了返回 None。"""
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
    m = re.match(r"climate\.kong_diao_mian_ban_(\d+)_1$", entity_id)
    if m:
        return int(m.group(1)), 1, "panel_ac"
    m = re.match(r"fan\.xin_feng_mian_ban_(\d+)_2$", entity_id)
    if m:
        return int(m.group(1)), 2, "panel_fresh"
    return None


def main() -> None:
    p = argparse.ArgumentParser(description="Export Dnake gateway -> HA entity map")
    p.add_argument("--gateway", default=os.getenv("DNAKE_GATEWAY", "http://192.168.2.18"))
    p.add_argument("--user", default=os.getenv("DNAKE_USER", "admin"))
    p.add_argument("--password", default=os.getenv("DNAKE_PASSWORD"))
    p.add_argument("--ha-url", default=os.getenv("HA_URL", "http://homeassistant.local:8123"))
    p.add_argument("--ha-token", default=os.getenv("HA_TOKEN"))
    p.add_argument("--timeout", type=float, default=10.0)
    p.add_argument("--out", default="entity_map.csv")
    args = p.parse_args()

    if not args.password:
        die("请设置 DNAKE_PASSWORD")
    if not args.ha_token:
        die("请设置 HA_TOKEN（HA 长期访问令牌）")

    base = args.gateway.rstrip("/")
    s = requests.Session()
    s.auth = HTTPBasicAuth(args.user, args.password)
    device_info = fetch_json(s, f"{base}/smart/extra/device.info", args.timeout)
    zone_info = fetch_json(s, f"{base}/smart/extra/zone.info", args.timeout)
    zones = {z.get("zoneUid"): z.get("zoneName") for z in zone_info}

    # (devNo, devCh) -> device.info entry
    by_key: dict[tuple[int, int], dict[str, Any]] = {}
    for d in device_info:
        g = d.get("gatewayDeviceInfo") or {}
        if g.get("devNo") is None or g.get("devCh") is None:
            continue
        by_key[(int(g["devNo"]), int(g["devCh"]))] = d

    # devNo -> 地暖 entry 的 zone（用于推断三联面板未绑定通道）
    panel_zone: dict[int, str] = {}
    for (no, ch), d in by_key.items():
        if ch == 3 and d.get("devType") == 2048:
            panel_zone[no] = zones.get(d.get("zoneUid"), "")

    ha = HA(args.ha_url, args.ha_token, args.timeout)
    entities = ha.call("config/entity_registry/list")
    rows: list[dict[str, Any]] = []
    for e in entities:
        if e.get("platform") != "dnake_home":
            continue
        eid = e.get("entity_id", "")
        parsed = parse_entity(eid)
        if not parsed:
            continue
        no, ch, kind = parsed
        d = by_key.get((no, ch))
        bound = d is not None
        if bound:
            zone = zones.get(d.get("zoneUid"), "")
            dev_name = d.get("devName") or ""
            dev_type = d.get("devType")
            type_name = LABELS.get(int(dev_type), str(dev_type)) if dev_type else ""
            model = d.get("modelId") or ""
            # 按实际灯位修正区域
            area = zone
            if dev_name.startswith("厨房"):
                area = "厨房"
            elif dev_name.startswith("餐厅"):
                area = "餐厅"
            elif not area:
                area = panel_zone.get(no, "")
            if no == 64:
                area = "厨房"
            # 建议名称
            if kind == "light":
                if no == 64 and dev_name == "橱柜灯带":
                    friendly = dev_name
                elif dev_name.startswith(area) or dev_name.startswith(("餐厅", "厨房", "客厅")):
                    friendly = dev_name
                else:
                    friendly = f"{area}{dev_name}" if area else dev_name
            elif kind == "ac":
                friendly = "中弘空调网关" if (no == 57 and ch == 1) else f"{area}空调"
            elif kind == "floor":
                friendly = f"{area}地暖"
            elif kind == "fresh":
                friendly = f"{area}新风"
            else:
                friendly = dev_name
        else:
            area = panel_zone.get(no, "")
            dev_name = ""
            type_name = "空调面板" if kind == "panel_ac" else "新风面板"
            model = "HA-COMBINEDEV-HVACLCD-MG21D"
            friendly = ""
        rows.append({
            "area": area,
            "dev_name": dev_name,
            "type": type_name,
            "dev_no": no,
            "dev_ch": ch,
            "entity_id": eid,
            "model_id": model,
            "bound": "true" if bound else "false",
            "friendly_name": friendly,
        })

    rows.sort(key=lambda r: (r["area"], r["type"], r["dev_no"], r["dev_ch"]))
    fields = ["area", "dev_name", "type", "dev_no", "dev_ch", "entity_id", "model_id", "bound", "friendly_name"]
    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    total = len(rows)
    bound = sum(1 for r in rows if r["bound"] == "true")
    print(f"wrote {args.out}: {total} entities ({bound} bound, {total - bound} unbound)")
    print("areas:", ", ".join(sorted({r["area"] for r in rows if r["area"]})))


if __name__ == "__main__":
    main()
