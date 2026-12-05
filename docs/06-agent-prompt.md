# 给其他 Agent 使用的提示词

这份文档是给 **其他 AI Agent / 自动化助手** 直接复制使用的。它把本仓库的流程压缩成一份可执行的任务说明：狄耐克网关接入 Home Assistant、路由器设置静态 IP（品牌无关）、探测设备名称并写回 HA。

> 使用前提：你有权访问目标网关、路由器和 Home Assistant；只在自己家的局域网内操作。

## 怎么用

1. 打开下面的 **「可复制提示词」** 代码块，整段复制。
2. 把 `<...>` 占位符替换成你的环境；**不要把密码、token 直接粘进聊天**，用环境变量或密钥管理工具传给 Agent。
3. 把本仓库链接一起发给 Agent，让它先读 `docs/01`～`docs/05` 再执行。
4. 建议先让 Agent 只做「阶段 0～1」的只读探测，确认网关/路由器/HA 都找对了，再允许它改静态 IP 和 HA 命名。
5. 要求 Agent 在每次修改后给出：改了什么、怎么验证、失败怎么回滚。

## 推荐发送方式

把下面这段和提示词一起发给 Agent：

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

## 可复制提示词

```text
# 角色
你是智能家居/网络运维 agent。目标：把狄耐克（Dnake）网关接入 Home Assistant，为网关设置 DHCP 静态保留，探测设备/房间名称并写回 HA。要求品牌无关、可验证、可回滚。

# 先读
先阅读仓库 https://github.com/FamerSun/dnake-home-assistant 的 README 与 docs/01～docs/05；本提示词是执行清单，细节以仓库文档为准。

# 输入（缺失先问，不要猜）
- 网关 LAN IP：<GATEWAY_IP>（未知则扫描/ARP/路由器租约发现）
- 网关 Web 管理员：<GATEWAY_USER>/<GATEWAY_PASSWORD>
- 路由器管理地址：<ROUTER_IP>，账号：<ROUTER_USER>/<ROUTER_PASSWORD>，品牌/型号：<ROUTER_MODEL>
- HA：<HA_URL>，长期令牌：<HA_TOKEN>
- 目标网段：<LAN_CIDR>

# 铁律
1. 只改必要的 DHCP 保留/HA 命名；不动 WAN、NAT、防火墙、Wi-Fi、固件。
2. 不打印/提交密码、token、MAC 全量、云端 ID；输出一律打码。
3. 改前备份：HA entity/device registry、路由器配置导出（若支持）、记录原 IP/租约。
4. 一次只改一处，改完立即验证；失败回滚。
5. 不删除 HA 设备（dnake 集成不支持 device removal）；不重命名 entity_id，只改 friendly name/area。
6. 需要重启路由器/网关、恢复出厂、改 DHCP 池时先问用户。

# 阶段 0 环境确认
- 确认执行机与网关、路由器同网段；ping、curl、arp -a、端口 80/443/5666。
- 确认 HA 版本、dnake_home 配置条目状态；拿 HA token（长期令牌或 refresh）。
- 记录网关当前 IP/MAC、路由器 DHCP 池范围、网关是静态还是动态。

# 阶段 1 发现网关
- 扫描 LAN（nmap/arp-scan 或 ping sweep），找 HTTP 80 返回 `Server: mini_httpd` 或 401 `Smart Home And Intercom System` 的主机。
- `GET http://<GW>/smart/iot.info`（Basic）→ 200 则是 Dnake 网关；记录 `devIotName/gwIotName`（不要外泄）。
- 若 404/超时，换端口/确认供电/网线；确认前不要改网关网络配置。

# 阶段 2 静态 IP（品牌无关）
目标：让网关每次拿到同一 IP，且不与其他设备冲突。
1. 登录路由器管理页，识别品牌/型号（title/JS/logo）。
2. 在 UI 找以下任一功能：
   - 中文：DHCP 静态地址分配 / 地址保留 / 静态租约 / IP-MAC 绑定 / 设备绑定
   - 英文：DHCP Reservation / Address Reservation / Static Lease / Bind IP to MAC
3. 新建保留：MAC=<GW_MAC>，IP=<GATEWAY_IP>，名称=Dnake-Gateway；确保 IP 在 LAN 网段、且不在 DHCP 动态池内（或路由器允许保留池内地址）。
4. 保存后验证：租约表显示保留；网关重启/续租后仍为同一 IP；ping + `curl /smart/iot.info` 200；其他设备网络正常。
5. 若路由器没有保留功能：
   - 优先在网关 Web 里设静态 IP（若支持），并记录网关内 DNS/网关地址；
   - 或缩小 DHCP 池、排除该 IP（需用户确认）；
   - 最后才建议用户手动在路由器绑定；不要伪造成功。
6. 品牌提示（仅参考，勿硬编码）：
   - 中兴 ZXHN：高级配置 → 地址管理 → 静态地址绑定；`Localnet_LanMgrIpv4_DHCPStaticRule_lua.lua`；直接 POST 可能 SessionTimeout，优先浏览器 UI。
   - TP-Link：DHCP → 地址保留；华为：DHCP → 静态IP绑定；H3C：DHCP → 静态表；华硕：LAN → DHCP → 手动分配；小米：设备 → 静态IP。
7. 兼容性要求：不要假设所有品牌都有 API；UI 自动化失败就输出逐步手动操作，并让用户确认结果。

# 阶段 3 HA 接入/重配置
- 安装/确认 `dnake_home` 集成；条目 `gateway_ip` 指向当前网关 IP。
- 若条目 setup_error：REST `POST /api/config/config_entries/flow`，`handler=dnake_home`，`entry_id=<ENTRY_ID>`；`POST .../flow/<FLOW_ID>` body `{"gateway_ip":"<GATEWAY_IP>"}`；期望 `reconfigure_successful`。
- 清理旧条目/重复条目前先问用户；不要删设备。
- 验证：条目 loaded；实体数 53（41 已绑定 + 12 未绑定）；`/api/states` 全部 available；灯光/空调/地暖/新风可读。

# 阶段 4 名称探测与写回
- 数据源：`GET /smart/extra/device.info` + `/smart/extra/zone.info`（Basic）。
  - device.info：41 条，含 `devName`、`devType`、`gatewayDeviceInfo.devNo/devCh`、`zoneUid`。
  - zone.info：zoneUid → 房间名（客厅/主卧/次卧/书房/玄关次卧/餐厅/卫生间）。
  - 不要用 `smart_virdev.conf`（`modelfile.get` 常返回 FAILED:-3）。
- 映射：按 `(devNo,devCh)` 对齐 HA 实体；实体 ID 规则：
  - 灯光 `light.deng_guang_<no>_<ch>`
  - 57 空调 `climate.kong_diao_57_<ch>`
  - 地暖 `climate.di_nuan_<no>_3`
  - 新风 `fan.xin_feng_70_1`
  - 三联面板 `climate.kong_diao_mian_ban_<no>_1`、`fan.xin_feng_mian_ban_<no>_2`、`climate.di_nuan_<no>_3`
- 命名：`<房间><devName>`，如「主卧主灯」「餐厅筒灯」；devName 已含房间时避免重复。
- 写回：WS `config/area_registry/create` 建区域；`config/entity_registry/update` 改 `name` 和 `area_id`；不要改 entity_id。
- 12 个未绑定通道（74/79/81/86/87/88 的 -1/-2）没有 device.info 记录：标记 bound=false，可按同面板地暖房间推断，但不要伪装成已确认设备。
- 验收：41 个已绑定实体名称/区域正确；12 个未绑定有说明；`/api/states` 无 unavailable。

# 输出
1. 变更清单（网关 IP/MAC、静态保留、HA 条目、区域/实体）。
2. 验证结果（ping/HTTP、租约、HA 状态、名称样例）。
3. 失败与回滚步骤。
4. 脱敏后的 mapping CSV（不提交真实 MAC/密码）。

# 禁止
- 不把密码/token 写进仓库或日志。
- 不在未确认时改 DHCP 池、重启路由器、恢复出厂。
- 不删除 HA 设备/配置条目；不覆盖其他品牌既有保留。
```

## Agent 执行顺序建议

```text
只读探测（阶段 0～1）
  → 给出「网关 IP、MAC、路由器型号、DHCP 池、HA 条目」确认清单
  → 用户确认
  → 静态保留（阶段 2）→ 验证租约/重启后 IP
  → HA reconfigure（阶段 3）→ 验证 53 实体
  → 名称/区域写回（阶段 4，先 dry-run）→ 验证 41 个名称
  → 输出变更清单 + 回滚步骤
```

## 验收清单

- [ ] 网关 MAC 与静态保留 IP 在路由器租约表中可见。
- [ ] 网关重启/续租后 IP 不变，`/smart/iot.info` 仍返回 200。
- [ ] 其他设备的网络、Wi-Fi、WAN 访问不受影响。
- [ ] HA `dnake_home` 条目 `loaded`，53 个实体无 `unavailable`。
- [ ] 41 个已绑定实体有「房间 + 灯名」；12 个未绑定通道有说明。
- [ ] 没有修改 `entity_id`，自动化/仪表盘不受影响。
- [ ] 所有输出中的密码、token、MAC 已打码。

## 安全提醒

- 网关 Web 使用 HTTP Basic 明文认证，只建议在局域网内使用，不要暴露到公网。
- 不要对路由器做端口映射/DDNS 把网关管理页开放到外网。
- 不要把填充了真实凭据的提示词提交到仓库或贴到公开聊天。
