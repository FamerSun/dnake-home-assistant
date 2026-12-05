# 03 · 给狄耐克网关设置静态 IP（中兴 ZXHN E1630）

> 目的：让网关每次都拿到同一个 IP，HA 配置不会因为 DHCP 重新分配而失效。
> 现场路由器：中兴 ZXHN E1630，固件 `V1.0.0.4B1.1000`，管理地址 `http://192.168.2.1`。

## 1. 先拿到网关的 MAC

静态绑定需要 **MAC + IP** 一一对应。

### 方法 A：路由器在线设备列表

登录路由器 → 「设备管理 / 在线设备 / 客户端列表」→ 找主机名像 `dnake`、`Dnake` 或厂商 OUI 是狄耐克的设备。

### 方法 B：局域网 ARP / 扫描

在已连同一局域网的电脑上：

```bash
# 先 ping 一下，让 ARP 表里有记录
ping -c 2 192.168.2.18
arp -an | grep 192.168.2.18
```

或者用 `nmap` / `arp-scan` 扫 192.168.2.0/24，找到开放 80 端口、返回 `Server: mini_httpd` 的那台。

### 方法 C：网关自身

`GET /smart/iot.info` 只给云端 ID，不给 MAC；MAC 还是从路由器/ARP 拿。

记下：

```text
GATEWAY_IP  = 192.168.2.18
GATEWAY_MAC = AA:BB:CC:DD:EE:FF   # 替换成你的
```

## 2. 登录路由器后台

浏览器打开：

```text
http://192.168.2.1/
```

- 用户名：`admin`
- 密码：`<ROUTER_ADMIN_PASSWORD>`

> 这是路由器后台密码，不是狄耐克网关的 Basic 密码，两者不要混用。

登录后如果看到的是「基础配置」简版页面，需要先切到「高级配置」：

- 页面上通常有「高级配置 / 专家模式」入口；或
- 直接访问 `http://192.168.2.1/` 后，在控制台执行：

```javascript
fetch('/', {
  method: 'POST',
  headers: {'Content-Type': 'application/x-www-form-urlencoded'},
  body: 'IF_ModeSwitch=Advanced'
}).then(() => location.reload())
```

切换成功后，页面会变成完整的「高级配置」菜单（网络、安全、应用、管理 等）。

## 3. 添加静态地址绑定（推荐：浏览器 UI）

路径：

```text
高级配置
→ 网络
→ 地址管理（LAN 设置）
→ 静态地址绑定
→ 新建绑定规则
```

填写：

| 字段 | 值 |
|---|---|
| 名称 | `Dnake-Gateway`（建议英文/数字，部分固件对中文/长度有限制） |
| MAC 地址 | `AA:BB:CC:DD:EE:FF` |
| IP 地址 | `192.168.2.18` |

点「应用 / 保存」。成功后规则表里会出现一条：

```text
名称: Dnake-Gateway
MAC : AA:BB:CC:DD:EE:FF
IP  : 192.168.2.18
```

> **名称长度坑**：现场把名称填成 `Dnake-Gateway` 时，页面提示「输入的字符串长度超出限定范围」；改成 `Dnake` 就通过了。不同固件限制不同，先用短名称。

### 验证

1. 在规则表里确认 MAC/IP 没错。
2. 让网关重新连一次（拔电/重连 Wi-Fi/网线），确认它仍然拿到 `192.168.2.18`。
3. 从 HA 所在机器：

```bash
curl -u admin:'<GATEWAY_PASSWORD>' http://192.168.2.18/smart/iot.info
```

返回 200 即正常。

## 4. 地址怎么选

- 静态绑定地址最好在 **DHCP 池之外**，或者在路由器里把该地址从动态池排除，避免和别的设备冲突。
- 如果网关之前已经用别的 IP，先在 HA 里把配置改到新 IP，再重启网关，避免中间断联。
- 绑定的是 MAC，不是主机名；网关换网口/换 Wi-Fi 模块时 MAC 可能变，需要重新绑定。

## 5. 协议细节（给想自动化的人）

> 这一节是排障记录，不建议在生产路由器上直接照抄 POST。浏览器 UI 会帮你生成 token 和校验头。

### 5.1 登录流程

```text
1) GET /
   → 响应里取：
     - Cookie: SID=...
     - hidden input: <input id="_sessionTOKEN" value="<PAGE_TOKEN>">

2) GET /function_module/login_module/login_page/logintoken_lua.lua
   → <ajax_response_xml_root>&lt;LOGIN_TOKEN&gt;</ajax_response_xml_root>
     这个数字是 <LOGIN_TOKEN>

3) POST /
   Content-Type: application/x-www-form-urlencoded
   body:
     Username=admin
     Password=sha256(<ROUTER_ADMIN_PASSWORD> + <LOGIN_TOKEN>)
     action=login
     _sessionTOKEN=<PAGE_TOKEN>
   → 302 Location: /
   → 换发新的 SID Cookie
```

注意：密码是 `sha256(明文密码 + 登录 token)` 的十六进制，不是明文，也不是 `sha256(密码)`。

### 5.2 切高级模式

```http
POST /
Content-Type: application/x-www-form-urlencoded

IF_ModeSwitch=Advanced
```

不需要登录 token，返回 200 和完整高级页面。

### 5.3 静态绑定页面

```text
GET /getpage.lua?pid=1002&nextpage=Localnet_LanMgrIpv4_t.lp
```

页面里包含：

- `Localnet_LanMgrIpv4_DHCPBasicCfg_lua.lua`（DHCP 基础配置）
- `Localnet_LanMgrIpv4_DHCPStaticRule_lua.lua`（静态绑定规则）
- 底部 `_sessionTmpToken = "\x.."`（十六进制，需要解码）

读规则：

```http
GET /common_page/Localnet_LanMgrIpv4_DHCPStaticRule_lua.lua?_sessionTOKEN=<SESSION_TMP_TOKEN>
```

返回：

```xml
<ajax_response_xml_root>
  <OBJ_DHCPBIND_ID>
    <Instance>
      <_InstID>DEV.V4DHCP.Server.Pool1.Bind1</_InstID>
      <Name>Dnake</Name>
      <MACAddr>AA:BB:CC:DD:EE:FF</MACAddr>
      <IPAddr>192.168.2.18</IPAddr>
    </Instance>
  </OBJ_DHCPBIND_ID>
</ajax_response_xml_root>
```

### 5.4 为什么直接 POST 会失败

规则页的提交由前端 `dataPost` 完成，它会：

1. 收集表单字段（`_InstID:DHCPStaticRule`、`Name`、`MACAddr`、`IPAddr`、`sub_MACAddr0..5`、`sub_IPAddr0..3`）；
2. 追加当前页面的 `_sessionTOKEN`；
3. 计算 `Check = sha256(PostDataTmp)` 并放进请求头。

如果只拿登录后的 SID 直接 POST，常见结果是：

```text
HTTP 200
响应体是 404 页面
<IF_ERRORSTR>SessionTimeout</IF_ERRORSTR>
```

不是密码错，是页面级 token/校验头没对上。**最稳的做法是走浏览器 UI**，或者用浏览器自动化（Playwright/Selenium）让页面自己提交。

### 5.5 登录页提示「页面过期，请刷新后重试」

现场遇到过：页面脚本里硬编码的 `_sessionTOKEN` 与隐藏 input 的 `_sessionTOKEN` 不一致，点登录就报「页面过期」。

处理：

- 刷新页面，让隐藏 input 和脚本重新生成；
- 或者用隐藏 input 的 token 手动提交登录表单；
- 不要复用几分钟前的登录页。

## 6. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 登录后仍是简版页面 | 没切高级模式 | `IF_ModeSwitch=Advanced` 或页面入口切换 |
| 规则提交后提示成功但列表没有 | 请求体缺 token/Check，实际 SessionTimeout | 用浏览器 UI 提交 |
| 绑定后网关还是旧 IP | 绑定没生效/网关没重连/DHCP 池冲突 | 重启网关；检查规则 MAC；把 IP 移出动态池 |
| 绑定名称报长度错误 | 固件限制 | 用短英文名，如 `Dnake` |
| 管理页打不开 | 电脑不在 192.168.2.0/24，或路由器换了管理地址 | 先确认默认网关和网段 |
