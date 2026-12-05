# 狄耐克（Dnake）网关 × Home Assistant 实战（阅湖之星）

> 关键词：Dnake、狄耐克、Home Assistant、阅湖之星、智能家居、网关、静态 IP、实体命名

这是一次真实环境下的完整记录：把一台 **狄耐克（Dnake）智能家居网关**重新接回 **Home Assistant**，给它设置**静态 IP**，并从网关前端数据里还原出「房间 → 灯具/开关 → HA 实体」的对应关系。

仓库里的 IP、MAC、账号、密码、令牌、云端设备标识等**全部已脱敏**，只保留可复现的协议、路径和代码结构。

## 这套流程解决什么问题

- HA 里的 `dnake_home` 集成突然全部 `unavailable`，日志显示网关连接超时。
- 网关换了 IP（或者路由器重新分配了 IP），旧配置还指向旧地址。
- 旧网关留下的几十个僵尸实体、旧配置条目一直在报错。
- 网关换了新 IP 后，HA 能连上，但 53 个实体全是「灯光 5-1」这种默认名，不知道哪个开关对应哪盏灯。
- 想给网关做 DHCP 静态保留，但中兴路由器的「静态地址绑定」页面怎么提交都不对。

## 架构

```text
                         LAN 192.168.2.0/24
┌────────────────┐   HTTP Basic   ┌──────────────────────┐
│ 狄耐克网关      │ <────────────> │ Home Assistant       │
│ 192.168.2.18   │  /smart/*      │ dnake_home 集成       │
│ mini_httpd     │  /route.cgi    │ 53 个实体             │
└───────┬────────┘                └──────────────────────┘
        │ /smart/extra/device.info
        │ /smart/extra/zone.info
        ▼
┌────────────────────────────────────────────────────────┐
│ scripts/export_entity_map.py  →  entity_map.csv         │
│ scripts/apply_entity_names.py →  HA entity_registry     │
└────────────────────────────────────────────────────────┘
        ▲
        │ DHCP 静态保留（MAC ↔ IP）
┌───────┴────────┐
│ 中兴 ZXHN E1630 │ 192.168.2.1
│ 高级配置 → 地址管理 → 静态地址绑定
└────────────────┘
```

## 关键结论（先看这几条）

1. **新版狄耐克网关的设备名/房间不在 `smart_virdev.conf`**。`modelfile.get` 读这个文件会返回 `FAILED with:-3`，容易误判成“网关没有名称”。
2. 真正的数据源是前端静态目录：
   - `GET /smart/extra/device.info`：41 条设备，含 `devName`、`devType`、`gatewayDeviceInfo.devNo/devCh`、`zoneUid`。
   - `GET /smart/extra/zone.info`：7 个房间（客厅、餐厅、主卧、次卧、书房、玄关次卧、卫生间）。
   - 两者用 `zoneUid` 关联，就能得到完整的「房间-设备-通道」表。
3. HA 里多出来的 12 个实体，是 6 块三联面板的「空调 / 新风」通道；`device.info` 里没有记录，说明 App 没绑定，不是网关掉线。
4. 静态 IP 不要直接在路由器 Lua 接口上 POST。直连会返回 `SessionTimeout`，因为缺少页面生成的 `_sessionTmpToken` 和 `Check` 头；走浏览器 UI 的「静态地址绑定」最稳。
5. 网关 Web 前端本身可能渲染不出来（`main-left/main-right` 为空、部分 HTML 404），但 `/smart/` 数据文件是好的，不影响读取。
6. 集成给实体的默认名来自 `assistant.py` 的回退逻辑：`灯光 5-1`、`空调面板 74-1`；名称写回 HA 后，`entity_id` 不变，自动化不受影响。
7. 本流程只适用于**局域网内、自己有权限的设备**。网关使用 HTTP Basic 明文认证，不要暴露到公网。

## 快速开始

```bash
# 1. 只读探测网关（不会改任何配置）
export DNAKE_GATEWAY=http://192.168.2.18
export DNAKE_USER=admin
export DNAKE_PASSWORD='<GATEWAY_PASSWORD>'
python3 scripts/dnake_probe.py

# 2. 导出「房间-设备-HA 实体」映射
export HA_URL=http://192.168.2.10:8123
export HA_TOKEN='<HA_LONG_LIVED_TOKEN>'
python3 scripts/export_entity_map.py --out entity_map.csv

# 3. 先 dry-run 看计划，确认没问题再去掉 --dry-run 写回 HA
python3 scripts/apply_entity_names.py --dry-run
python3 scripts/apply_entity_names.py
```

依赖：

```bash
python3 -m pip install requests websocket-client
```

## 给其他 Agent 使用（Agent Prompt）

仓库提供了一份可直接复制给其他 AI Agent 的提示词：[docs/06-agent-prompt.md](docs/06-agent-prompt.md)。它覆盖：发现狄耐克网关、品牌无关的 DHCP 静态保留、HA 重配置、`device.info`/`zone.info` 名称探测与写回。

使用方式：

1. 打开 [docs/06-agent-prompt.md](docs/06-agent-prompt.md)，复制「可复制提示词」代码块。
2. 把 `<GATEWAY_IP>`、`<ROUTER_IP>`、`<HA_URL>` 等占位符替换成实际环境；密码、token 用环境变量或密钥管理工具传入，不要贴在聊天里。
3. 把仓库链接和提示词一起发给 Agent，让它先读 `docs/01`～`docs/05`，再做只读探测。
4. 建议分两步授权：先只读确认网关/路由器/HA 找对了，再允许改静态 IP、配置条目和实体名称。

推荐发送模板：

```text
请先阅读 https://github.com/FamerSun/dnake-home-assistant 的 README 和 docs/01～docs/05，
然后严格按 docs/06-agent-prompt.md 的步骤执行。

我的环境：
- 网关 LAN IP：<GATEWAY_IP>
- 路由器：<ROUTER_IP>，品牌/型号：<ROUTER_MODEL>
- HA：<HA_URL>
- 凭据已放在环境变量 DNAKE_PASSWORD / ROUTER_PASSWORD / HA_TOKEN 中，不要回显。

要求：
1. 先做只读探测和变更计划，给我确认后再改静态 IP、HA 配置条目和实体名称。
2. 不要改 WAN、NAT、防火墙、Wi-Fi、固件，不要重启路由器或恢复出厂。
3. 输出变更清单、验证结果、回滚步骤；敏感信息打码。
```

> 提示词里的中兴 E1630 只是示例，其他品牌（TP-Link、华为、H3C、华硕、小米等）按「DHCP 地址保留」通用流程处理；Agent 不应硬编码某个品牌的接口。

## 文档索引

| 文档 | 内容 |
|---|---|
| [docs/01-gateway-api.md](docs/01-gateway-api.md) | 网关 HTTP API：`iot.info`、`readDev`、`device.info`、`zone.info`、`dbus_devices.conf` |
| [docs/02-ha-integration.md](docs/02-ha-integration.md) | HA 侧：重配置、清理旧条目、实体注册表、命名/区域写回 |
| [docs/03-static-ip.md](docs/03-static-ip.md) | 中兴 ZXHN E1630 静态地址绑定（UI + 协议细节） |
| [docs/04-name-mapping.md](docs/04-name-mapping.md) | 房间/灯具/开关映射的完整推导与 CSV 格式 |
| [docs/05-troubleshooting.md](docs/05-troubleshooting.md) | 常见报错：超时、404、SessionTimeout、僵尸实体、设备删不掉 |
| [docs/06-agent-prompt.md](docs/06-agent-prompt.md) | 给其他 Agent 的可复制提示词：网关发现、静态 IP、HA 接入、名称写回 |

## 脚本

| 脚本 | 作用 | 是否会改设备 |
|---|---|---|
| `scripts/dnake_probe.py` | 读取网关信息、设备 profile、状态 | 只读 |
| `scripts/export_entity_map.py` | 拉取网关名称表 + HA 实体注册表，导出 CSV | 只读 |
| `scripts/apply_entity_names.py` | 按网关 `device.info` + HA 注册表写回实体名/区域 | 会改 HA 注册表（先 `--dry-run`） |

## 脱敏说明

仓库中出现的以下内容均为占位符或示例值：

- `<GATEWAY_PASSWORD>`、`<ROUTER_ADMIN_PASSWORD>`、`<HA_TOKEN>`
- `AA:BB:CC:DD:EE:FF`
- `<DEV_IOT_NAME>`、`<GW_IOT_NAME>`、`<BROADBAND_ACCOUNT>`
- `<TAILSCALE_IP>`、`<ENTRY_ID>`、`<FLOW_ID>`
- 示例 IP `192.168.2.18` 仅用于说明，请替换成你自己的网关地址。

**不要**把 `.env`、`entity_map.csv`（含真实 MAC/设备标识）、HA 令牌、路由器备份提交到仓库。`.gitignore` 已默认忽略这些文件。

## 免责声明

本项目是个人排障记录，不是狄耐克、中兴或 Home Assistant 官方文档。修改路由器 DHCP、删除 HA 实体/配置条目之前请先备份；因照搬导致的网络中断、设备失联或数据丢失，作者不承担责任。

## License

MIT
