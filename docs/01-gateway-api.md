# 01 · 狄耐克网关 HTTP API

> 适用：狄耐克（Dnake）智能家居网关，固件表现为 `mini_httpd/1.19` + `/smart/` 静态数据目录 + `/route.cgi` JSON 接口。
> 不同型号/固件版本字段可能不同，先只读探测再改配置。

## 0. 连接方式

- 地址：`http://<GATEWAY_IP>/`（默认 80 端口，局域网内 HTTP）
- 认证：HTTP Basic
  - 用户名：`admin`
  - 密码：`<GATEWAY_PASSWORD>`（安装/调试时设置，不是路由器密码）
- 先确认能通：

```bash
curl -u admin:'<GATEWAY_PASSWORD>' http://192.168.2.18/smart/iot.info
```

返回 401 时看响应头：

```text
WWW-Authenticate: Basic realm="Smart Home And Intercom System"
Server: mini_httpd/1.19 19dec2003
```

说明用户名/密码不对，或者这不是网关（可能是室内机/其他设备）。

## 1. `/smart/iot.info` — 网关身份

```http
GET /smart/iot.info
Authorization: Basic ...
```

返回 JSON（字段已脱敏）：

```json
{
  "devIotName": "<DEV_IOT_NAME>",
  "gwIotName": "<GW_IOT_NAME>",
  "gwIotProductKey": "<PRODUCT_KEY>",
  "sdkVersion": "Z-GT-S01_V3.0.10_20260611",
  "coorVersion": "MG21-D_V3.2.2_Feb_14_2023",
  "iotUrl": "iot-xxxx.mqtt.iothub.aliyuncs.com:1883",
  "accountList": [
    {"account": "<ACCOUNT>", "isAdmin": true}
  ]
}
```

用途：

- 确认这是狄耐克网关，以及固件/协调器版本。
- `devIotName` / `gwIotName` / `accountList` 属于云端身份信息，**不要公开**。
- 它不提供设备名称、房间、MAC；这些要看后面的接口。

## 2. `/route.cgi?api=request` — 设备 profile 与状态

这是网关的通用 JSON RPC 入口。请求体是一个信封：

```json
{
  "fromDev": "<DEV_IOT_NAME>",
  "toDev": "<GW_IOT_NAME>",
  "data": {
    "action": "readDev",
    "fields": "profile",
    "scope": "all",
    "index": 0,
    "uuid": "<UUID4>"
  }
}
```

两个容易踩的点：

- `fromDev` / `toDev` **不能写 0**，必须用 `/smart/iot.info` 返回的 `devIotName` / `gwIotName`；写 0 会得到 `FAILED with:-1`。
- `uuid` 每次请求都要新生成（UUID4），不要复用全零。

分页：`index` 从 0 开始，响应里有 `pageNo` / `totalPage`，一直读到 `pageNo >= totalPage`。成功响应形如：

```json
{"result": "ok", "pageNo": 1, "totalPage": 2, "devList": [...]}
```

完整可运行实现见 `scripts/dnake_probe.py` 的 `read_all()`。

`fields` 的实测行为：

| fields | 返回 |
|---|---|
| `profile` | 设备列表 + 每台设备的 `chList`（通道、类型、能力） |
| `state` | 各通道的实时状态（开关、亮度、温度等） |
| `all` | 只返回 state，不返回 profile（容易被误认为“没有名称”） |
| `name` / `devName` / `zone` | 被忽略，仍返回 state |

`profile` 里的单台设备大致长这样：

```json
{
  "devNo": 58,
  "devChNum": 2,
  "mfrName": "DNAKE",
  "ieeeAddr": "AA:BB:CC:DD:EE:FF",
  "modelId": "HA-CBIOV2-MG21C",
  "hwVer": "V1.0",
  "swVer": "V1.0",
  "busType": "zigbee",
  "chList": [
    {"devCh": 1, "devType": 256, "reports": ["state"], "configs": []},
    {"devCh": 2, "devType": 256, "reports": ["state"], "configs": []}
  ]
}
```

**重点：`chList` 里没有 `na` / `name`。** 集成代码里的 `device.get("na")` 永远拿不到，只能回退到「灯光 5-1」这种默认名。设备名要从 `/smart/extra/device.info` 取。

### 读状态的请求体

```json
{"fromDev":0,"toDev":0,"data":{"action":"readDev","fields":"state","scope":"all","index":0,"uuid":"00000000000000000000000000000000"}}
```

返回里按 `devNo` / `devCh` 给每个通道的状态。不同 `devType` 的字段不同，例如：

- 灯光 256：`state`（0/1）、部分有 `brightness`
- 空调 1536：`powerOn`、`airMode`、`temp`、`windSpeed`
- 地暖 2048：`powerOn`、`temp`、`tempIndoor`、`runningState`
- 新风 1792：`powerOn`、`windSpeed`、`freshMode`、`concnPM2Dot5`、`concnCO2`

## 3. `/smart/extra/device.info` — 设备名 + 房间（核心）

```http
GET /smart/extra/device.info
```

返回数组，每条是一台**已绑定**设备：

```json
{
  "devName": "客厅筒灯",
  "devType": 256,
  "devUid": "<UUID>",
  "gatewayDeviceInfo": {
    "devNo": 59,
    "devCh": 1,
    "groupNo": 0,
    "productId": "",
    "swVer": "V3.4.1_Oct_20_2025"
  },
  "ieeeAddr": "AA:BB:CC:DD:EE:FF",
  "modelId": "HA-CBIOV2-MG21C",
  "zoneUid": "<ZONE_UUID>",
  "reports": ["state"]
}
```

字段说明：

| 字段 | 含义 |
|---|---|
| `devName` | 用户在 App/前端里给设备起的名字，如「主卧主灯」「厨房筒灯」 |
| `devType` | 256 灯光、1536 空调、1792 新风、2048 地暖 |
| `gatewayDeviceInfo.devNo/devCh` | 与 HA 实体 `unique_id` 的 `devNo/devCh` 对应 |
| `ieeeAddr` | Zigbee IEEE，可用于跨版本识别同一设备 |
| `modelId` | 型号，如 `HA-CBIOV2-MG21C`、`HA-COMBINEDEV-HVACLCD-MG21D` |
| `zoneUid` | 房间 ID，去 `zone.info` 查名字 |

实测量级：某套三室两厅 + 6 块三联面板的现场是 **41 条** = 27 灯光 + 7 空调 + 6 地暖 + 1 新风。

> 没有出现在 `device.info` 里的通道，通常是 App 未绑定的空通道。HA 集成可能会把它们也建出来，但没有名字。

## 4. `/smart/extra/zone.info` — 房间表

```http
GET /smart/extra/zone.info
```

返回数组：

```json
[
  {"zoneName": "客厅", "zoneUid": "<ZONE_UUID>", "floorUid": "<FLOOR_UUID>"},
  {"zoneName": "主卧", "zoneUid": "<ZONE_UUID>", "floorUid": "<FLOOR_UUID>"}
]
```

现场 7 个房间：客厅、餐厅、主卧、次卧、书房、玄关次卧、卫生间。`floor.info` 里可能只有一个「默认楼层」。

关联方式：

```text
device.info[i].zoneUid  ==  zone.info[j].zoneUid
→ device.info[i].devName + zone.info[j].zoneName
```

## 5. `/smart/dbus_devices.conf` — 总线设备原始配置

```http
GET /smart/dbus_devices.conf
```

返回 JSON，包含 30 多台底层 dbus 设备：

```json
{
  "id": 58,
  "uid": "<UUID>",
  "ieeeAddr": "AA:BB:CC:DD:EE:FF",
  "modelId": "HA-CBIOV2-MG21C",
  "devType": 256,
  "eps": [
    {"ep": 1, "devid": 256, "reports": ["state"]},
    {"ep": 2, "devid": 256, "reports": ["state"]}
  ]
}
```

用于排障：看某台设备到底有几个 endpoint、每个 endpoint 的 `devid` 是什么。它**没有**用户起的名字。

## 6. `/smart/objects/<devNo>.json` — 单设备状态快照

```http
GET /smart/objects/00000_00058.json
```

返回该设备每个 `ep` 的 `reports`（状态）和 `configs`（配置）：

```json
{
  "eps": [
    {"ep": 1, "reports": {"state": 0}},
    {"ep": 2, "reports": {"state": 0}}
  ]
}
```

适合在集成异常时对比“网关自己认为的状态”和 HA 显示的状态。

## 7. `/route.cgi?api=modelfile.get` — 旧版名称文件（别被它骗了）

网上一些旧教程会让你读：

```json
{"filename":"smart_virdev.conf"}
{"filename":"smart_zone.conf"}
```

```bash
curl -u admin:'<GATEWAY_PASSWORD>' \
  -H 'Content-Type: application/json' \
  -d '{"filename":"smart_virdev.conf"}' \
  http://192.168.2.18/route.cgi?api=modelfile.get
```

在新固件上会返回：

```json
{"result":0,"text":"FAILED with:-3"}
```

`-3` 的意思是文件不存在/不可读，不代表网关没有名称。名称已经迁移到 `/smart/extra/device.info` 和 `zone.info`。

> 如果传 form 或 query 参数，还可能看到 `FAILED with:-1`；空 body 是 `-2`。这些都不是“名称丢失”。

## 8. 其他可访问的静态文件

`/smart/` 是 mini_httpd 的目录列表，可能暴露：

| 路径 | 内容 |
|---|---|
| `/smart/extra/device.info` | 设备名 + 房间关联（核心） |
| `/smart/extra/zone.info` | 房间表 |
| `/smart/extra/floor.info` | 楼层表 |
| `/smart/extra/scene.info` | 场景表 |
| `/smart/dbus_devices.conf` | 底层设备配置 |
| `/smart/objects/` | 每台设备的状态/配置 JSON |
| `/smart/routeRecord.conf` | 路由/联动记录 |
| `/smart/log/` | 运行日志 |

这些文件是前端直接加载的，所以即使 Vue 页面渲染失败，也能用 `curl` 读到。

## 9. 已知坑

- **HTTP 头解析警告**：网关返回的 `Cache-Control` 后面常带一行 `TaskScheduler SetBackgroundHandling fd = ...`，`urllib3` 会报 `Failed to parse headers`。功能不受影响，可在集成里忽略该 warning。
- **10 秒轮询**：官方集成大约每 10 秒 `readDev` 一次；频繁手动请求可能触发路由器/网关限流。
- **HTTP 明文**：Basic 认证没有 TLS，密码在局域网内是明文。不要把 80 端口映射到公网。
- **账号密码不是路由器密码**：网关 Basic 密码和路由器后台密码是两套，别混用。
