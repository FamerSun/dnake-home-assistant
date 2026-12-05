# 脚本说明

三个脚本都只依赖 `requests` 和 `websocket-client`：

```bash
python3 -m pip install -r requirements.txt
```

## 1. `dnake_probe.py`（只读）

读取网关身份、`device.info`、`zone.info`、`readDev` 的 profile/state。

```bash
export DNAKE_GATEWAY=http://192.168.2.18
export DNAKE_USER=admin
export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
python3 scripts/dnake_probe.py
```

可选：

```bash
python3 scripts/dnake_probe.py --out /tmp/dnake_raw.json
```

`--out` 会保存完整 MAC / 云端 ID，**不要**提交到仓库。

预期输出大致是：

```text
gateway      : g_***xxxx
device.info  : 41 entries, 41 with gatewayDeviceInfo
zone.info    : 7 zones: 客厅, 主卧, 次卧, 书房, 玄关次卧, 餐厅, 卫生间
profiles     : 32 devices, 70 channels
states       : 71 items
missing state: 0 channels
```

## 2. `export_entity_map.py`（只读）

把网关名称表和 HA 实体注册表 join 成 CSV。HA 需要长期访问令牌（Profile → Security → Long-lived access tokens）。

```bash
export DNAKE_GATEWAY=http://192.168.2.18
export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
export HA_URL=http://192.168.2.10:8123
export HA_TOKEN='<HA_LONG_LIVED_TOKEN>'
python3 scripts/export_entity_map.py --out entity_map.csv
```

CSV 列：

| 列 | 含义 |
|---|---|
| `area` | 建议区域（按实际灯位修正过厨房/餐厅） |
| `dev_name` | 网关 `device.info` 的 `devName` |
| `dev_no` / `dev_ch` | 网关设备号 / 通道 |
| `entity_id` | HA 实体 |
| `model_id` | 网关型号 |
| `bound` | 是否在 App 里绑定（`false` = 12 个未绑定通道） |
| `friendly_name` | 建议实体名 |

`entity_map.csv` 已在 `.gitignore` 里，不要提交。

## 3. `apply_entity_names.py`（会改 HA）

按网关 `device.info` 计算名称/区域，写回 HA 的实体注册表；不会改 `entity_id`。

```bash
export DNAKE_GATEWAY=http://192.168.2.18
export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
export HA_URL=http://192.168.2.10:8123
export HA_TOKEN='<HA_LONG_LIVED_TOKEN>'

python3 scripts/apply_entity_names.py --dry-run   # 先看计划
python3 scripts/apply_entity_names.py             # 再写入
```

行为：

- 只处理能在 `device.info` 里找到的 41 个设备；
- 12 个三联面板未绑定的空调/新风通道保持原样；
- 区域不存在时自动 `config/area_registry/create`；
- 可重复执行（幂等）。

## 安全提醒

- 不要把网关 80 端口映射到公网；网关是 HTTP Basic 明文。
- 不要把 `.env`、`entity_map.csv`、`*_tokens.json` 提交到 git。
- 运行 `apply_entity_names.py` 前先备份 HA（至少导出实体注册表）。
