# On-demand pairing guide / 按引擎显示配对引导

The 0.3.2 Beta 3 change uses the selected engine's existing `requiresPairing`
property. It does not change engine compatibility, pairing protocols, consent
requirements or wallpaper operations.

- A preferred engine that does not require pairing skips automatic setup. The
  app stays on the current tab; local setup remains available from the manual
  guide entry.
- Selecting an engine that requires pairing offers the pairing guide when
  consent-aware credential inspection has not reported ready credentials.
  Selecting an engine is an explicit opportunity to resume a postponed guide.
- Choosing Later suppresses passive automatic reopening. Tab updates, foreground
  events and idle-state changes do not override that choice. Manual guide entry
  or another explicit selection of a pairing engine can resume saved progress.
- Ready credentials suppress the automatic guide. This local readiness check
  does not establish that a remote service or pairing trust handshake succeeds.
- Policy presentation, operation errors, background state and active operations
  delay automatic presentation. The guide itself never grants consent or starts
  pairing automatically.

Local setup completion now uses `setup.localCompleted`. Pairing completion and
postponement use `setup.pairingCompleted` and `setup.pairingDeferred`. The saved
network step and developer-mode acknowledgement are retained. The older shared
`setup.completed` and `setup.deferred` values are left intact, but cannot establish
which guide was completed or postponed. Existing installations with ready
credentials therefore skip the automatic guide; incomplete installations may be
offered it once after upgrading and can choose Later using the new pairing flag.

## Verification

Eight state-flow tests cover skipping local-first setup, switching to a pairing
engine, local completion/postponement, ready credentials, legacy shared flags,
explicit resumption and dismissal without recording a Later choice. Existing
VPN, developer acknowledgement and consent boundaries remain under test.
Swift execution and IPA packaging require the native GitHub Actions runner.

On a supported device, check a fresh local-first launch, manual local setup,
switching to a pairing engine with and without ready credentials, Later followed
by foreground/tab updates, and explicit engine reselection. These UI checks and
actual pairing remain device acceptance work; compilation and simulator tests
do not establish their real-device outcome.

## 中文说明

首选引擎不需要配对时，不再自动打开新手引导或切换到连接页；仍可从手动入口
查看本地引擎的配置步骤。之后选择需要配对的引擎、且凭据尚未就绪时，才自动
打开配对引导。已有就绪凭据时跳过自动引导，不代替真实连接或信任握手验证。

本地配置的完成与“稍后”不再影响配对引导。配对引导选择“稍后”后，切换标签、
返回前台或操作结束不会马上重复弹出；手动打开引导，或再次明确选择需要配对
的引擎时，可以继续此前步骤。旧版共用的完成／稍后标记保持原值，但不再用来
判断配对引导是否已完成；升级后尚未就绪的用户可能会收到一次引导提示。

自动引导会等待协议页面、操作错误或正在进行的操作结束，并只在前台显示。
本次只调整引导状态和触发时机，配对授权、连接协议、兼容性规则和壁纸操作均
沿用原有实现。测试包与正式包共用应用标识，安装会相互覆盖。
