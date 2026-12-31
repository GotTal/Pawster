# hotd0g 集成评审与 iOS 27.4 beta 1 兼容性

## 结论

本测试分支已把 hotd0g 作为隔离的 `InjectionEngine.hotdog` 后端接入 `AccessBroker`，并仅对 iOS 27.4 beta 1 的两个已知 build（`24D5036h`、`24D5036l`）开放。该后端仍是实验性实现，未将兼容性扩大到其它系统版本或相近 build。

## 对照结果

- Pawster 的 `worse_query` / `bad_query` / `hotd0g` 统一通过 `ScopedAccess.withAccess` 提供目录级授权，注入服务仍依赖 PosterBoard 容器身份检查、事务日志、目标摘要校验和撤回。
- 选择 `hotd0g` 时跳过配对、配对授权提示和回环 VPN，使用 HotCards 的结构化特征在本机定位 PosterBoard 数据容器：先查 `Library/Application Support/PRBPosterExtensionDataStore`，再查 PosterBoard 偏好/缓存，最后尝试可读的容器元数据；仅 File Provider carrier 书签可能需要在 iOS 27 上手动选择。
- hotd0g 原生 shim 通过 VoiceShortcuts XPC bookmark 解析取得 sandbox extension，并使用 PhotosFileProvider traversal 访问 mobile 容器路径；iOS 27 可能需要通过 Files 选择一个 File Provider carrier bookmark。
- 27.4 beta 1 只认 `24D5036h` 与 `24D5036l`，未知 build 继续拒绝，避免从邻近版本推断支持。

参考：

- [WQFiles README](https://github.com/kolbicz/WQFiles)
- [WQFiles hotd0g 源码](https://github.com/kolbicz/WQFiles/blob/main/WQHotdog.m)
- [hotd0g upstream](https://github.com/lostfnm/hotd0g)
- [WQFiles 0.9.73 release notes](https://github.com/kolbicz/WQFiles/blob/main/RELEASE_NOTES_0.9.73.md)

## 本分支的可交付变更

- `EnginePolicy` 仅对 `24D5036h` 和 `24D5036l` 返回 `.hotdog`，其它 27.4 build 继续拒绝。
- `AccessBroker` 负责 hotd0g handle 的获取与释放，避免把 native sandbox extension 生命周期泄漏到注入事务之外。
- 新增 carrier bookmark 设置入口：只保存不透明 File Provider bookmark，不读取所选载体内容。
- `Tests/PolicyTests.swift` 覆盖两个精确 build、空 build、大小写变体和未知后续 build。

## 验证边界

1. 只允许目标 PosterBoard 容器根及受管 Collections descriptor 路径进入 Pawster 的注入计划。
2. 保留 `ContainerInspector` 身份校验、计划过期、源/目标摘要校验和事务日志。
3. 27.4 两个 build 仍需分别验证只读路径、写入、注册刷新、撤回和 NeoSpring。
4. 未完成实机验证前不扩大 `EnginePolicy` 的支持范围。

当前 Windows 工作树没有 `xcodebuild`、`xcodegen` 或 `swift`，因此不能在本机生成测试 IPA；真实配对、自动小窗、成功后关闭、路径查询和壁纸可见性仍需 macOS/Xcode 与 iPhone 实机验收。
