# 发布：只剩两步手动操作

本地已全部完成并验证过：`git init` → 32 个文件已提交（commit `42b6b28`）→ 已打 tag `v0.1.0`
→ 分支已改名 `main` → 远程已指向 `ssh://git@ssh.github.com:443/Oneone12345/prefdyn-lab.git`。

**卡点只有一个：这台机器上的 SSH 密钥没有被 GitHub 授权**，且 `prefdyn-lab` 仓库还不存在。
推一次确认过：`git@ssh.github.com: Permission denied (publickey)`。

> 注：22 端口被网络拒绝，HTTPS 因 schannel 吊销检查失败，所以改用 **SSH over 443**（已验证能到 GitHub）。

---

## 第 1 步：把公钥加到 GitHub（约 40 秒）

打开 <https://github.com/settings/keys> → **New SSH key** → Title 随便填（如 `workbuddy-win`）
→ Key 粘贴下面这一整行（这是**公钥**，公开无风险）→ **Add SSH key**。

```
ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQCjukI5zFjJbzfGuXJO7js3dVaPuFDru+mmIl+NtEbcWOGJvqfuVI4OwwJqXhOVXHff8FT3JTf2uujnp/EXnFijgoa4K+FRAC3XrrJkalOI4tVQF4p6WF02wWrP8dFvhGcuI3COLiykacZunGCKZo+l1cMF9H+Sn3e1VVO7SvTVe5W0Y1RsMqrWXT5an2Ksw3V5R+KbBCILOcwCyGzV20ginEBTOud02H4Tt+qGvk/YZTzacUhqe5gxmprnzBaSyDVqV351dJ8uy4w2tnH3XL8ojXQX+IldBGMy0sJagIZ0P7fezmyFiEIbt31FXbcqHsA5Ap1IuoeDYSZI8KqvD3d4nJViubumyL8849fXX0eaL6bGHeAZgpCXZ+8ewuo1pwTJPgdcKZiOjydlEd/hmy3YY9jCToRz9T6tPyUcI8WXcNvqm9e4zhiKl9MPfy0so19p5t11Rl4x6J+U8oRA38b1gGoqBQXuyUSXTZtHvWqHF4okUTzYpzJRF9+St6fg1Pk= 282313199@qq.com
```

**如果这一步报 "Key is already in use"**，说明这把钥匙已经加在别的账号上了。
那就换一条路：直接给我一个 token（见文末）。

## 第 2 步：建一个空仓库（约 20 秒）

打开 <https://github.com/new>：

- Repository name：`prefdyn-lab`
- 可见性：Public
- **不要勾** Add a README / .gitignore / license（勾了会和本地冲突，得多一步 rebase）

然后 **Create repository**。

## 第 3 步：推（一条命令）

```bash
cd "C:/Users/28231/Desktop/AI/prefdyn-lab"
git push -u origin main && git push origin v0.1.0
```

或者直接跟我说一句"加好了"，我来推并验证。

---

## 推完之后必须看三件事

1. **CI 是否绿**：<https://github.com/Oneone12345/prefdyn-lab/actions>
   应该看到 `reproduce` 在两个 Python 版本上跑通，包含"零第三方依赖"和"SVG 自包含"两条断言。
2. **图是否真的画出来了**：点开 `reports/t5_gradient.svg`。
   这是发布前修掉的那个静默故障——如果显示空白，说明修复没生效，立刻回滚重查。
3. **CITATION 徽章**：仓库首页右侧应显示 citation 信息而不是报错。

## 可选：打 DOI（5 分钟，免费）

推完之后：Zenodo → Settings → GitHub → 打开 `prefdyn-lab` 开关。
以后每次打 tag 会自动归档并签发 DOI，把徽章贴回 README。**没有 DOI 别人在论文里引不了你。**

---

## 另一条路：让我全自动（需要你给一个 token）

如果你不想点这两步，可以创建一个 **fine-grained PAT**：

- <https://github.com/settings/tokens?type=beta>
- Repository access：All repositories
- Permissions：**Administration: Read and write** + **Contents: Read and write**
- 有效期设 7 天即可

把 token 放进环境变量（**不要贴在对话里**）：

```bash
export GITHUB_TOKEN=github_pat_xxx
```

然后跟我说一声，我用 API 建仓、推送、打 tag 全部做完。
代价是你交出了一把 7 天有效的写权限钥匙；收益是省两步点击。
**我更推荐上面两步走**——尤其是这个仓库要长期公开，少一把外流的钥匙更省心。
