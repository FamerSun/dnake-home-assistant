# 05 · 常见问题与报错

> 按“现象 → 原因 → 处理”整理。日志里的 IP、MAC 请替换成你自己的。

## 1. HA 全部实体 unavailable，日志连接超时

```text
get error: path=/smart/iot.info,err=HTTPConnectionPool(host='192.168.2.16', port=80):
Max retries exceeded with url: /smart/iot.info
(Caused by ConnectTimeoutError(..., 'Connection to 192.168.2.16 timed out. (connect timeout=3)'))
query iot info fail
```

**原因**：配置里的网关 IP 不是当前地址，或者网关离线。

**处理**：

```bash
ping -c 3 <GATEWAY_IP>
curl -u admin:'<GATEWAY_PASSWORD>' http://<GATEWAY_IP>/smart/iot.info
```

- 通 → 在 HA 里「重新配置」填新 IP。
- 不通 → 查网关供电/网线/Wi-Fi，路由器里看是否在线，必要时扫网段找它。

## 2. 404 `http://192.168.2.13:5666/smart/iot.info`

```text
404 Client Error: Not Found for url: http://192.168.2.13:5666/smart/iot.info
```

**原因**：把 NAS 的 fnOS 端口（5666）当成了网关地址。`5666` 是 NAS 管理页，不是狄耐克网关。

**处理**：把配置改成网关真实的 80 端口地址，例如 `192.168.2.18`。

## 3. `modelfile.get` 返回 `FAILED with:-3`

```json
{"result":0,"text":"FAILED with:-3"}
```

**原因**：`smart_virdev.conf` / `smart_zone.conf` 是旧版文件，新固件没有或不再用。

**处理**：不要在这个接口上找名称，改读：

```text
/smart/extra/device.info
/smart/extra/zone.info
```

## 4. 网关名称读不到 / 全是“灯光 5-1”

**原因**：

- 只调了 `readDev` 的 `profile`，它没有 `na/name`；
- 没有读 `device.info`；
- 或者设备确实没在 App 里绑定。

**处理**：

```bash
curl -u admin:'<GATEWAY_PASSWORD>' http://<GATEWAY_IP>/smart/extra/device.info
curl -u admin:'<GATEWAY_PASSWORD>' http://<GATEWAY_IP>/smart/extra/zone.info
```

用 `zoneUid` 关联，再按 `devNo/devCh` 对齐 HA 实体。参考 [04-name-mapping.md](04-name-mapping.md)。

## 5. 静态绑定 POST 返回 `SessionTimeout`

```xml
<IF_ERRORSTR>SessionTimeout</IF_ERRORSTR>
```

**原因**：只带登录 SID 直接 POST 规则接口，缺少页面级 `_sessionTmpToken` 和 `Check` 头。

**处理**：

1. 用浏览器 UI：「高级配置 → 网络 → 地址管理 → 静态地址绑定 → 新建」。
2. 或让浏览器自动化提交，让页面自己算 `Check`。
3. 不要反复硬试，路由器可能限流/踢会话。

## 6. 登录页提示「页面过期，请刷新后重试」

**原因**：页面脚本里的 `_sessionTOKEN` 和隐藏 input 的 token 不一致（常见于页面放了很久、或多次后退）。

**处理**：

- 刷新登录页，重新取隐藏 token；
- 用隐藏 input 的 token 手动提交；
- 清掉旧 SID Cookie 再登录。

## 7. `RemoteDisconnected: Remote end closed connection without response`

**原因**：短时间请求太多、会话被踢，或页面名不存在时路由器直接断连。

**处理**：

- 重新登录拿新 SID；
- 放慢请求（每次间隔 1–2 秒）；
- 先确认页面名正确，再批量抓。

## 8. 55 个旧实体一直 unavailable

**原因**：旧网关留下的实体，`devNo` 23–55 不在当前网关的 `device.info` 里。

**处理**：

1. 备份实体/设备注册表。
2. 用 WS `config/entity_registry/remove` 逐个删除。
3. 旧配置条目用 REST `DELETE /api/config/config_entries/entry/<ENTRY_ID>` 删除。
4. 重载集成，确认只剩当前设备。

参考 [02-ha-integration.md](02-ha-integration.md)。

## 9. 设备删不掉：`Config entry does not support device removal`

```json
{"code":"home_assistant_error","message":"Config entry does not support device removal"}
```

**原因**：`dnake_home` 没有实现 `async_remove_config_entry_device`，HA 不允许删除仍被条目管理的设备。

**处理**：

- 保留（不影响使用）；
- 或停 HA 改 `.storage/core.device_registry`（先备份，风险高）；
- 或给集成补 `async_remove_config_entry_device`。

## 10. `Failed to parse headers ... TaskScheduler SetBackgroundHandling`

```text
Failed to parse headers (url=http://192.168.2.18:80/smart/iot.info):
['TaskScheduler SetBackgroundHandling fd = 3, maxFileDescNum_ = 4\nCache-Control: ...']
```

**原因**：网关返回的 HTTP 头里混入了一行调试文本，`urllib3` 解析失败。功能通常不受影响。

**处理**：

- 忽略该 warning；
- 或在集成里用 `warnings.filterwarnings` / 自定义 `HTTPAdapter` 抑制；
- 升级网关固件（如果厂商修复）。

## 11. HA token 刷新失败

```json
{"error":"unsupported_grant_type"}
```

**原因**：`grant_type` 拼错、`client_id` 不对，或 refresh token 已被轮换。

**处理**：

```bash
curl -s -X POST "$HA_URL/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "grant_type=refresh_token" \
  --data-urlencode "refresh_token=$HA_REFRESH_TOKEN" \
  --data-urlencode "client_id=$HA_URL/"
```

- `client_id` 必须是 `$HA_URL/`（末尾斜杠）；
- 保存返回里的新 `refresh_token`；
- 实在不行，用长期访问令牌。

## 12. 静态绑定后 IP 还是变

| 检查项 | 说明 |
|---|---|
| MAC 是否写对 | 绑定的是 MAC，不是主机名；换网口/模块 MAC 可能变 |
| IP 是否在 DHCP 池内 | 和动态分配冲突时会抢地址，最好移出池 |
| 网关是否重连 | 改完要重启网关/重连 Wi-Fi |
| 是否绑到了旧 MAC | 有些设备有 Wi-Fi 和有线两个 MAC |
| 路由器是否双频合一 | 2.4G/5G MAC 可能不同 |

## 13. 网关 Web UI 打不开/空白

现场：

- `main-left` / `main-right` 为空；
- `/html/dev_overview.html`、`/html/prompt_overview.html`、`/html/house_devview.html` 404；
- 但 `/smart/iot.info`、`/smart/extra/device.info` 正常。

**结论**：前端壳坏了，不影响数据接口。用 `curl` / 脚本直接读 `/smart/` 下的文件即可；需要改配置时再用路由器/网关 App。

## 14. 安全提醒

- 网关和路由器都只用 HTTP，Basic 密码在局域网内明文传输。
- 不要把 80/8080 端口映射到公网；远程访问用 VPN/Tailscale/ZeroTier。
- 不要把 `device.info`、`iot.info`、HA 令牌、路由器备份提交到公开仓库。
- 发 issue/截图前先打码：MAC、序列号、云端 ID、账号、户号、公网 IP。
