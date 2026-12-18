# Connection diagnostics / 连接阶段诊断

The 0.3.2 Beta 2 changes add passive diagnostics to path queries. Existing
compatibility policy, candidate order, protocol messages, retries and timeout
budgets are retained. This is an investigation build, not a confirmed fix for
the reported timeout.

Enable diagnostics in Settings before reproducing the issue; retain 300 or
1000 lines to keep the candidate history. Logging remains off by default, stays
in memory and uses the existing consent and retention limits. There is no
automatic upload. Export and inspect the text before sharing it.

Each query records its app/system version and observed local Wi-Fi/route state,
peer/interface IPv4 addresses and fallback setting. These observations do not
prove that the remote service is reachable or that pairing trust is valid.
The new native diagnostic channel carries numbers only: operation and attempt
IDs, a private IPv4 address, transport, stage, result and elapsed milliseconds.
It cannot carry arbitrary errors, PINs, certificates, private keys, pairing
contents or service payloads. Existing operation error messages are unchanged.

Stages distinguish TCP, RSD discovery, tunnel-service TCP, RemoteXPC,
pair verification, tunnel completion and legacy Lockdown connection/session.
Each candidate keeps its own result, including cached-route attempts. A phase
is successful when control reaches the following phase or the attempt returns
success. An error, timeout or cancellation labels the pending phase accordingly;
it does not imply that a later phase ran. Query completion also includes later
path processing, so it is distinct from a connection attempt's result.

Records are buffered (at most 256 per query) and appended when the synchronous
query returns. Log timestamps therefore describe delivery; `elapsed_ms` describes
the individual phase or total attempt/query duration. Existing app retention
limits may discard older lines.

Example (illustrative, not device evidence):

```text
Connection #42 attempt=2 peer=10.7.0.3 transport=RemoteXPC stage=RemoteXPC result=timedOut elapsed_ms=2490
```

## Automated checks before native CI

Linux validation passed: 18 Rust tests (including three diagnostic state tests),
26 Python tests, archive extraction/hash smoke check, localization checks and
repository checks. Three new Swift tests cover the numeric callback, invalid
fields and bounded buffering; execution requires the native Actions runner.

## 实机复核

当前报告中 LocalDevVPN 已连接、Device IP 为 `10.7.0.1/32`，且开发者模式和
本地网络权限已开启、配对文件由 Pawster 本机生成。这些信息仍不能确定超时根因。
新增诊断保持现有地址、协议与超时策略，分别保留每个候选地址和连接阶段的结果。

安装 Beta 2 后，在设置中开启诊断并选择保留 300 或 1000 条，仅重现一次路径查询
后导出日志。新增诊断不会主动上传；分享前仍应检查既有错误与事务摘要。
无需先删除配对文件、修改 VPN 地址或清空壁纸。若查询超时，重点检查对应尝试中
最后一个 `started` 阶段和其 `timedOut`／`cancelled` 结果；绿色 VPN 徽章与本地
配对文件就绪均不等同于服务连接或信任握手已成功。

自动化验证只覆盖诊断状态与隐私边界、编译和打包，不代表真实设备连接、路径查询
或壁纸操作已验收。发行完整性签名也不替代安装工具所需的 Apple 重签。
