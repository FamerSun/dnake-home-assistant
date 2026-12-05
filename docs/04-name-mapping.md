# 04 · 房间 / 灯具 / 开关映射

> 数据源：`/smart/extra/device.info` + `/smart/extra/zone.info`。
> 这套映射是网关前端自己用的，不是 HA 集成猜的。

## 1. 为什么不能从 `readDev` 拿名字

`POST /route.cgi?api=request` 的 `profile` 返回：

```json
{
  "devNo": 83,
  "devChNum": 3,
  "modelId": "HA-CBIOV2-MG21C",
  "chList": [
    {"devCh": 1, "devType": 256, "reports": ["state"]},
    {"devCh": 2, "devType": 256, "reports": ["state"]},
    {"devCh": 3, "devType": 256, "reports": ["state"]}
  ]
}
```

没有 `na`、`name`、`zone`。HA 集成里的：

```python
# core/assistant.py
"na": channel.get("na") or channel.get("name") or f"{self._LABELS.get(raw_type, '狄耐克')} {no}-{ch}"
```

所以在集成看来，83 号面板的三个通道只能叫「灯光 83-1 / 83-2 / 83-3」。

## 2. 名称与房间在哪里

`device.info`：

```json
{
  "devName": "衣帽间",
  "devType": 256,
  "gatewayDeviceInfo": {"devNo": 83, "devCh": 1},
  "zoneUid": "<ZONE_UUID>",
  "ieeeAddr": "AA:BB:CC:DD:EE:FF",
  "modelId": "HA-CBIOV2-MG21C"
}
```

`zone.info`：

```json
{"zoneName": "主卧", "zoneUid": "<ZONE_UUID>"}
```

关联：

```text
device.info.zoneUid == zone.info.zoneUid
```

于是 `83-1` 得到：

```text
房间 = 主卧
名称 = 衣帽间
类型 = 灯光
```

## 3. 现场 41 条完整映射

> `devNo-devCh` 就是 HA `unique_id` 里的两个数字。区域是网关 `zone.info` 给的房间；`devName` 是 App 里给设备起的名字。

| 房间 | devName | 类型 | devNo-devCh |
|---|---|---|---|
| 客厅 | 开关1 | 灯光 | 5-1 |
| 客厅 | 开关2 | 灯光 | 5-2 |
| 客厅 | 客餐磁吸 | 灯光 | 58-1 |
| 客厅 | 客餐灯带 | 灯光 | 58-2 |
| 客厅 | 客厅筒灯 | 灯光 | 59-1 |
| 客厅 | 餐厅筒灯 | 灯光 | 59-2 |
| 客厅 | 家政间灯 | 灯光 | 62-1 |
| 客厅 | 鞋帽间灯 | 灯光 | 65-1 |
| 客厅 | 中弘空调网关 | 空调 | 57-1 |
| 客厅 | 客厅 | 空调 | 57-6 |
| 客厅 | 新风 | 新风 | 70-1 |
| 客厅 | 地暖 | 地暖 | 87-3 |
| 餐厅 | 厨房筒灯 | 灯光 | 64-1 |
| 餐厅 | 厨房灯带 | 灯光 | 64-2 |
| 餐厅 | 橱柜灯带 | 灯光 | 64-3 |
| 餐厅 | 餐厅 | 空调 | 57-3 |
| 餐厅 | 地暖 | 地暖 | 88-3 |
| 主卧 | 衣帽间 | 灯光 | 83-1 |
| 主卧 | 主灯 | 灯光 | 83-2 |
| 主卧 | 灯带 | 灯光 | 83-3 |
| 主卧 | 洗漱灯 | 灯光 | 84-1 |
| 主卧 | 镜前灯 | 灯光 | 84-2 |
| 主卧 | 主卧 | 空调 | 57-2 |
| 主卧 | 地暖 | 地暖 | 86-3 |
| 次卧 | 主灯 | 灯光 | 80-1 |
| 次卧 | 灯带 | 灯光 | 80-2 |
| 次卧 | 次卧 | 空调 | 57-7 |
| 次卧 | 地暖 | 地暖 | 81-3 |
| 书房 | 主灯 | 灯光 | 77-1 |
| 书房 | 灯带 | 灯光 | 77-2 |
| 书房 | 书房 | 空调 | 57-4 |
| 书房 | 地暖 | 地暖 | 79-3 |
| 玄关次卧 | 廊灯 | 灯光 | 71-1 |
| 玄关次卧 | 主灯 | 灯光 | 71-2 |
| 玄关次卧 | 洗漱灯 | 灯光 | 73-1 |
| 玄关次卧 | 镜前灯 | 灯光 | 73-2 |
| 玄关次卧 | 玄关次卧 | 空调 | 57-5 |
| 玄关次卧 | 地暖 | 地暖 | 74-3 |
| 卫生间 | 洗漱灯 | 灯光 | 75-1 |
| 卫生间 | 镜前灯 | 灯光 | 75-2 |
| 卫生间 | 淋浴灯 | 灯光 | 76-1 |

## 4. 12 个未绑定通道

这 12 个实体在 HA 里有，但 `device.info` 没有：

| 面板 devNo | 空调通道 | 新风通道 | 推断房间（按同面板地暖） |
|---|---|---|---|
| 74 | `climate.kong_diao_mian_ban_74_1` | `fan.xin_feng_mian_ban_74_2` | 玄关次卧 |
| 79 | `climate.kong_diao_mian_ban_79_1` | `fan.xin_feng_mian_ban_79_2` | 书房 |
| 81 | `climate.kong_diao_mian_ban_81_1` | `fan.xin_feng_mian_ban_81_2` | 次卧 |
| 86 | `climate.kong_diao_mian_ban_86_1` | `fan.xin_feng_mian_ban_86_2` | 主卧 |
| 87 | `climate.kong_diao_mian_ban_87_1` | `fan.xin_feng_mian_ban_87_2` | 客厅 |
| 88 | `climate.kong_diao_mian_ban_88_1` | `fan.xin_feng_mian_ban_88_2` | 餐厅 |

建议：

- 如果这些通道确实没接设备：留在 HA 里会显示为可用但无意义，可以在 UI 里禁用/隐藏，或删掉对应实体（注意别误删同面板的 `-3` 地暖）。
- 如果确实接了：先在同一块面板的 App 里绑定，让它出现在 `device.info`，再重命名；不要凭空起名。

## 5. zone 和 devName 不一致怎么办

现场有两处：

- `59-2` 的 `devName` 是「餐厅筒灯」，但 `zoneUid` 属客厅。
- `64-1/2/3` 的 `devName` 是「厨房…」，但 `zoneUid` 属餐厅。

解释：

- `zone` 是**面板/设备安装位置**；
- `devName` 是**灯位/被控设备的名字**。

写 HA 区域时按实际灯位：

- `59-2` → 餐厅
- `64-1/2/3` → 厨房
- 其余按 `zone`

## 6. CSV 格式

`scripts/export_entity_map.py` 输出：

```csv
area,dev_name,type,dev_no,dev_ch,entity_id,model_id,bound,friendly_name
客厅,客厅筒灯,灯光,59,1,light.deng_guang_59_1,HA-CBIOV2-MG21C,true,客厅筒灯
餐厅,餐厅筒灯,灯光,59,2,light.deng_guang_59_2,HA-CBIOV2-MG21C,true,餐厅筒灯
主卧,,空调,74,1,climate.kong_diao_mian_ban_74_1,HA-COMBINEDEV-HVACLCD-MG21D,false,
```

列说明：

| 列 | 说明 |
|---|---|
| `area` | 最终 HA 区域（已按灯位修正） |
| `dev_name` | 网关 `device.info` 里的名字；未绑定为空 |
| `type` | 灯光/空调/新风/地暖 |
| `dev_no` / `dev_ch` | 网关设备号/通道 |
| `entity_id` | HA 实体 ID |
| `model_id` | 型号 |
| `bound` | 是否在 `device.info` 里有记录 |
| `friendly_name` | 建议写入 HA 的名称；未绑定为空 |

## 7. 命名规则

| 类型 | 规则 | 示例 |
|---|---|---|
| 灯光 | 房间 + devName；devName 已带房间则不重复 | 主卧主灯、客厅筒灯、餐厅筒灯 |
| 空调 | 房间 + 空调 | 主卧空调、客厅空调 |
| 地暖 | 房间 + 地暖 | 玄关次卧地暖 |
| 新风 | 房间 + 新风 | 客厅新风 |

例外：

- `57-1` 的 devName 是「中弘空调网关」，保留原名；
- `62-1` / `65-1` 是客厅 zone 下的家政间/鞋帽间灯，命名为「客厅家政间灯」「客厅鞋帽间灯」；
- `83-1` 是主卧 zone 下的衣帽间，命名为「主卧衣帽间」。

## 8. 一键导出 + 写回

```bash
export DNAKE_GATEWAY=http://192.168.2.18
export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
export HA_URL=http://192.168.2.10:8123
export HA_TOKEN='<HA_TOKEN>'

python3 scripts/export_entity_map.py --out entity_map.csv
python3 scripts/apply_entity_names.py --dry-run   # 看计划
python3 scripts/apply_entity_names.py             # 写入
```

写入后：

- `entity_id` 不变；
- 自动化里引用的 `entity_id` 不受影响；
- 语音助手/手机 App 会显示新名字；
- 区域会出现在「按区域」视图里。
