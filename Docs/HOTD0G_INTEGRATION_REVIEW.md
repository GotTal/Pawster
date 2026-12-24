# hotd0g 集成评审与 iOS 27.4 beta 1 兼容性

## 结论

本测试分支没有把 hotd0g 的跨应用沙盒逃逸实现移植进 Pawster，也没有把 iOS 27.4 beta 1 标记为壁纸注入支持。Pawster 的文件访问边界是 `AccessBroker` + `EnginePolicy` + `ContainerInspector`，而 WQFiles 的 hotd0g 路径依赖系统私有 XPC 服务和伪造 FileProvider bookmark，二者不是同一类可替换的文件访问后端。

## 对照结果

- Pawster 当前 `worse_query` / `bad_query` 通过 `ScopedAccess.withAccess` 提供目录级授权，注入服务依赖可回读的 PosterBoard 容器检查、事务日志、目标摘要校验和撤回。
- WQFiles 的 hotd0g 实现通过 `siriactionsd` 的 VoiceShortcuts XPC bookmark 解析路径取得 sandbox extension，并在 iOS 18/27 依赖 FileProvider carrier；该能力用于通用文件浏览，不等价于 PosterBoard 目录的身份确认或注入事务。
- WQFiles README 及 release notes 报告 iOS 27.4 beta 1（`24D5036h`，修订版 `24D5036l`）可能仍可使用 hotd0g，但这不是 Pawster 已验证的壁纸引擎兼容性证据。

参考：

- [WQFiles README](https://github.com/kolbicz/WQFiles)
- [WQFiles hotd0g 源码](https://github.com/kolbicz/WQFiles/blob/main/WQHotdog.m)
- [hotd0g upstream](https://github.com/lostfnm/hotd0g)
- [WQFiles 0.9.73 release notes](https://github.com/kolbicz/WQFiles/blob/main/RELEASE_NOTES_0.9.73.md)

## 本分支的可交付变更

- `EnginePolicy` 继续拒绝所有 iOS 27.4 beta 1 build，避免把“通用文件访问漏洞仍可用”误报成“Pawster 壁纸注入可用”。
- `Tests/PolicyTests.swift` 增加 `24D5036h`、`24D5036l`、空 build 以及大小写变体的拒绝测试。
- `Docs/COMPATIBILITY.md` 增加 27.4 beta 1 的明确矩阵行和验证边界。

## 后续若要实现合规的新访问后端

应先定义独立的 `ScopedAccess` provider 接口和真实设备测试替身，再由经过审查的、可维护的系统 API/授权机制实现；必须同时满足：

1. 只允许目标 PosterBoard 容器根及受管 Collections descriptor 路径；
2. 保留 `ContainerInspector` 身份校验、计划过期、源/目标摘要校验和事务日志；
3. 在 27.4 每个目标 build 上分别验证只读路径、写入、注册刷新、撤回和 NeoSpring；
4. 未完成实机验证前不扩大 `EnginePolicy` 的支持范围。

当前 Windows 工作树没有 `xcodebuild`、`xcodegen` 或 `swift`，因此不能在本机生成测试 IPA；真实配对、自动小窗、成功后关闭、路径查询和壁纸可见性仍需 macOS/Xcode 与 iPhone 实机验收。
