# 迁移发行签名私钥

此流程迁移现有 Ed25519 私钥，不生成新发行身份，不更换证书。GitHub
Actions 只构建测试 IPA；下载后在可信签名环境生成发行文件完整性签名。
这与 Apple 应用签名无关。

固定证书 DER SHA-256 指纹保持为：

```text
7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac
```

## 1. 在原 Windows 用户账户中导出

必须仍能登录最初加密 `private-key.dpapi` 的 Windows 账户。只复制该文件
到另一系统不能完成解密；不要运行 `init`，它会创建不同的密钥身份。

从可信来源取得当前测试分支的脚本与公钥。在项目目录的 PowerShell 运行
下列命令，将两个私钥路径替换为实际位置；路径必须位于 Git 仓库之外。
如果仓库已有 Python 虚拟环境，可直接使用其中的 Python。

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Scripts\requirements-release.txt
.\.venv\Scripts\python.exe Scripts\release-integrity.py export-key --key-dir 'D:\PawsterSecrets\original' --key-file 'D:\PawsterSecrets\transfer\private-key.pk8.pem' --certificate ReleaseSigning\Pawster-release-signing-cert.pem --fingerprint 7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac
```

`--key-dir` 指向包含原 `private-key.dpapi` 的目录。工具先核对原私钥与
固定证书，再要求输入两次新的强口令（至少 16 个字符）。口令不回显，
不通过命令参数、环境变量或聊天传递。建议使用密码管理器生成并保管。
输出仅为加密 PKCS#8 PEM；不会把明文私钥写到磁盘，也不会覆盖已有导出。
原 DPAPI 文件保留。Windows 输出目录需使用账户专用 NTFS 权限。

## 2. 传输到当前云环境

通过当前云环境的 SSH/SCP 连接传输加密文件，不上传到聊天、GitHub、
Artifacts 或 Release。连接参数和可信 SSH 主机指纹需要在当前环境核对，
不能复用旧环境信息。`codex tcp-tunnel` 必须在自己的电脑上可用。

PowerShell 命令模板如下，`ENVIRONMENT_ID` 和源路径需要替换：

```powershell
scp -o 'ProxyCommand=codex tcp-tunnel --environment-id %n' 'D:\PawsterSecrets\transfer\private-key.pk8.pem' 'agent@ENVIRONMENT_ID:/workspace/.pawster-signing/private-key.pk8.pem'
ssh -t -o 'ProxyCommand=codex tcp-tunnel --environment-id %n' agent@ENVIRONMENT_ID
```

首次连接时比较已核对的 SSH 主机指纹。不要关闭主机密钥校验。云端仅保存
加密文件；口令仍由你在自己的 SSH 终端中输入。不要将含个人私钥的环境
发布为可复用或共享快照。

## 3. 在云端核对迁移结果

登录云端终端后运行：

```sh
chmod 700 /workspace/.pawster-signing
chmod 600 /workspace/.pawster-signing/private-key.pk8.pem
cd /workspace/Pawster
. /workspace/.pawster-env/activate.sh
python Scripts/release-integrity.py check-key --key-file /workspace/.pawster-signing/private-key.pk8.pem --certificate ReleaseSigning/Pawster-release-signing-cert.pem --fingerprint 7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac
```

输入导出口令，预期得到 `Encrypted private key matches the existing trusted
release certificate.`。只有该检查成功，才能确认真实私钥迁移可用。
已完成的合成测试不能代替这一步。签名工具拒绝明文 PEM、错误口令、
不匹配证书，以及仓库或发行目录内的私钥文件。

## 4. 为 Actions 测试包签名

下载准确测试提交对应的 IPA，核对包内版本、test 通道、提交号及构建记录。
把已核对的 IPA 和要覆盖的公共附件放到新的单层目录，例如
`/workspace/.pawster-signing/staging/BUILD_ID`。私钥文件必须在此目录之外。
不得把测试 IPA 改名成正式版。

```sh
python Scripts/release-integrity.py sign --key-file /workspace/.pawster-signing/private-key.pk8.pem --folder /workspace/.pawster-signing/staging/BUILD_ID --certificate ReleaseSigning/Pawster-release-signing-cert.pem --fingerprint 7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac
python Scripts/release-integrity.py verify --folder /workspace/.pawster-signing/staging/BUILD_ID --certificate ReleaseSigning/Pawster-release-signing-cert.pem --fingerprint 7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac
```

签名阶段在终端私密询问口令；验签只使用公共证书。得到 IPA 的 `.sig`、
`SHA256SUMS` 和 `SHA256SUMS.sig` 并验签成功后，才可称该包已完成发行
完整性签名。保留原私钥备份，直到新环境验签成功；本流程不自动创建
Release、推送标签、删除旧密钥或授权设备操作。
