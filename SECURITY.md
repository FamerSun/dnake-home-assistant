# 安全说明

这是一个**局域网内**的现场排障记录，不是面向公网的服务。

## 不要做的事

- 不要把狄耐克网关的 HTTP 端口（默认 80）映射到公网。网关使用 HTTP Basic 明文认证。
- 不要把 `.env`、`entity_map.csv`、HA 长期令牌、路由器配置备份提交到仓库。
- 不要在 issue / PR 里粘贴真实 MAC、云端 `devIotName`/`gwIotName`、宽带账号、户号、密码或令牌。

## 已做的脱敏

- 账号/密码/令牌/宽带账号统一使用 `<...>` 占位符。
- MAC 统一为 `AA:BB:CC:DD:EE:FF`。
- 云端设备标识统一为 `<DEV_IOT_NAME>` / `<GW_IOT_NAME>`。
- 公网 IP / Tailscale 地址统一为 `<TAILSCALE_IP>`。

## 报告问题

如果发现仓库里意外包含敏感信息，请通过 GitHub Security Advisory 私下报告，不要开公开 issue。
