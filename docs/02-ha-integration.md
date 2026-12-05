# 02 · Home Assistant 侧：接入、重配置、清理与命名

> 目标：让 `dnake_home` 集成稳定连到网关，并让 41 个实体拥有可读的名称和区域。

## 1. 集成安装

`dnake_home` 是自定义集成（custom component），常见安装方式：

```text
config/
└── custom_components/
    └── dnake_home/
        ├── __init__.py
        ├── manifest.json
        ├── light.py
        ├── climate.py
        ├── fan.py
        ├── core/
        └── ...
```

- HACS 安装：添加自定义仓库 → 搜索 `dnake_home` → 下载 → 重启 HA。
- 手动安装：把 `custom_components/dnake_home` 整个目录复制到 HA 配置目录，重启。

重启后在「设置 → 设备与服务 → 添加集成」搜索 `Dnake`。

## 2. 配置条目

配置流程只要求填网关 IP（不同版本可能还有用户名/密码字段）：

```text
网关 IP: 192.168.2.18
```

保存后，集成会：

1. 请求 `GET /smart/iot.info` 确认网关身份。
2. 请求 `POST /route.cgi?api=request` 拉取设备 profile。
3. 为每台设备的每个通道创建实体。
4. 之后大约每 10 秒轮询一次状态。

如果日志出现：

```text
query iot info fail
HTTPConnectionPool(host='192.168.2.16', port=80): Max retries exceeded ...
```

说明配置里的 IP 不是当前网关地址。先确认网关 IP，再改配置。

## 3. 重配置（不删条目）

### 3.1 UI

「设置 → 设备与服务 → Dnake → 配置 → 重新配置」→ 填新 IP → 提交。

### 3.2 REST（适合脚本/远程）

先拿一个有效的 HA access token（见第 6 节），然后：

```bash
# 1) 启动 reconfigure flow
curl -s -X POST "$HA_URL/api/config/config_entries/flow" \
  -H "Authorization: Bearer $HA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"handler":"dnake_home","entry_id":"<ENTRY_ID>"}'

# 返回示例：
# {"flow_id":"<FLOW_ID>","type":"form","step_id":"reconfigure","data_schema":[...]}
```

```bash
# 2) 提交新 IP
curl -s -X POST "$HA_URL/api/config/config_entries/flow/<FLOW_ID>" \
  -H "Authorization: Bearer $HA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"gateway_ip":"192.168.2.18"}'

# 成功返回：
# {"type":"abort","reason":"reconfigure_successful"}
```

重配置成功后，条目标题会变成「狄耐克网关 192.168.2.18」，`state=loaded`。

## 4. 为什么会有 53 个实体，而不是 41 个

现场统计：

| 来源 | 数量 |
|---|---|
| `device.info` 里已绑定的设备 | 41（27 灯光 + 7 空调 + 6 地暖 + 1 新风） |
| HA 注册的 `dnake_home` 实体 | 53 |
| 差值 | 12 |

这 12 个是 6 块三联面板（devNo 74/79/81/86/87/88）的：

- `-1` 空调通道 → `climate.kong_diao_mian_ban_<devNo>_1`
- `-2` 新风通道 → `fan.xin_feng_mian_ban_<devNo>_2`

它们在 `device.info` 里没有记录，说明 App 没绑定这些通道；HA 集成仍然按 profile 建了实体。它们不是“网关掉线”，也不建议硬起名字——除非你确认这些通道真的接了设备。

## 5. 清理旧条目与僵尸实体

### 5.1 识别

- `config_entries/get` 里状态为 `setup_error` 的旧条目。
- 实体 `last_reported` 停在很久以前、且 `unique_id` 的 `devNo` 不在当前 `device.info` 里。
- 例：旧网关留下 devNo 23–55 的 55 个实体，当前网关只有 1/3/4/5/57–88。

### 5.2 删除 55 个僵尸实体（WS）

```python
# 伪代码
for entity_id in stale_entity_ids:
    ws.call({
        "type": "config/entity_registry/remove",
        "entity_id": entity_id
    })
```

现场 55 个全部成功。删除前先备份实体/设备注册表。

### 5.3 删除旧配置条目（REST）

```bash
curl -s -X DELETE "$HA_URL/api/config/config_entries/entry/<ENTRY_ID>" \
  -H "Authorization: Bearer $HA_TOKEN"
```

删除后 HA 会 reload；确认只剩主条目。

### 5.4 设备删不掉是正常的

如果你尝试 `config/device_registry/remove` 删除该条目下的孤儿设备，会得到：

```json
{
  "code": "home_assistant_error",
  "message": "Config entry does not support device removal"
}
```

原因：`dnake_home` 没有实现 `async_remove_config_entry_device`。HA 不允许删除一个“仍被配置条目管理”的设备。

可选处理：

1. **保留**：孤儿设备不影响使用，只是设备列表里多几行。
2. **停 HA 改存储**：备份 `.storage/core.device_registry`，停 HA，手工删掉对应 device 条目，再启动。风险高，不建议新手操作。
3. **给集成加实现**：在 `__init__.py` 里实现 `async_remove_config_entry_device`，返回 `True`，然后就能从 UI 删除。改代码前先确认版本兼容。

## 6. HA token：两种拿法

### 6.1 长期令牌（推荐给脚本）

HA 网页 → 左下角用户 → 「长期访问令牌」→ 创建。脚本里用：

```bash
export HA_URL=http://192.168.2.10:8123
export HA_TOKEN='<HA_LONG_LIVED_TOKEN>'
```

### 6.2 refresh token 换 access token

如果你只有 OAuth 的 refresh token（例如从浏览器会话里拿到的），可以换 30 分钟的 access token：

```bash
curl -s -X POST "$HA_URL/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "grant_type=refresh_token" \
  --data-urlencode "refresh_token=$HA_REFRESH_TOKEN" \
  --data-urlencode "client_id=$HA_URL/"
```

返回：

```json
{"access_token":"<ACCESS_TOKEN>","expires_in":1800,"refresh_token":"<REFRESH_TOKEN>"}
```

注意：refresh token 轮换后要保存新的，否则下一次会失效。

## 7. 把名称/区域写回 HA

### 7.1 数据结构

`config/entity_registry/list` 返回每个实体：

```json
{
  "entity_id": "light.deng_guang_83_2",
  "unique_id": "dnake_light_83_2",
  "platform": "dnake_home",
  "device_id": "<DEVICE_ID>",
  "name": null,
  "original_name": "灯光 83-2",
  "area_id": null
}
```

- `original_name` 是集成给的名字。
- `name` 是用户覆盖名；写 `name` 不会改 `entity_id`。
- `area_id` 是实体区域；也可以设在设备上，但多通道面板共用设备，实体级更精确。

### 7.2 更新实体

```json
{
  "type": "config/entity_registry/update",
  "entity_id": "light.deng_guang_83_2",
  "name": "主卧主灯",
  "area_id": "zhu_wo"
}
```

### 7.3 创建区域

```json
{"type":"config/area_registry/create","name":"玄关次卧"}
```

返回 `{"area_id":"xuan_guan_ci_wo"}`。已有区域直接复用。

### 7.4 命名规则（本仓库采用）

| 类型 | 规则 | 示例 |
|---|---|---|
| 灯光 | `房间 + devName`，devName 已带房间则不重复 | `主卧主灯`、`客厅筒灯`、`餐厅筒灯` |
| 空调 | `房间 + 空调` | `主卧空调`、`客厅空调` |
| 地暖 | `房间 + 地暖` | `玄关次卧地暖` |
| 新风 | `房间 + 新风` | `客厅新风` |

区域按**实际灯位**分配，而不是面板位置：

- `59-2` 名字是「餐厅筒灯」，归餐厅；
- `64-1/2/3` 名字是「厨房…」，归厨房；
- 其余按 `zone.info`。

现场 41 个全部更新成功，`entity_id` 不变，自动化/脚本不受影响。

## 8. 验证清单

```text
[ ] config entry state = loaded
[ ] GET /smart/iot.info = 200
[ ] dnake 实体数 = device.info 条数 + 未绑定通道数
[ ] 41 个已绑定实体 name 非空、area_id 非空
[ ] 0 个 unavailable
[ ] 旧 config entry 已删除
[ ] 网关 MAC/IP 已做 DHCP 静态保留
```
