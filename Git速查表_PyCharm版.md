# 🚀 Git 速查表 - PyCharm/IDEA 版

适用于日常开发的高频Git操作，包含命令行和IDE操作两种方式。

---

## 📌 日常必备操作

### 1. 分支管理

| 操作 | 命令行 | PyCharm快捷键 |
|------|--------|--------------|
| 查看当前分支 | `git branch` | 右下角分支名 |
| 切换分支 | `git switch dev`<br>`git checkout dev` | `Ctrl+Shift+A` → "Branches"<br>右下角点分支 → Checkout |
| 创建并切换分支 | `git switch -c feature-xxx`<br>`git checkout -b feature-xxx` | 右下角 → New Branch |
| 删除本地分支 | `git branch -d feature-xxx` | 右下角 → 选分支 → Delete |
| 删除远程分支 | `git push origin --delete feature-xxx` | 右下角 → Remote → Delete |

```bash
# 最常用的分支操作
git switch -c feature-login     # 开发新功能
git switch main                 # 切回主分支
git branch -d feature-login     # 删除已合并的分支
```

---

### 2. 提交代码

| 操作 | 命令行 | PyCharm快捷键 |
|------|--------|--------------|
| 查看状态 | `git status` | `Ctrl+K` (Commit窗口) |
| 暂存文件 | `git add file.txt`<br>`git add .` | `Ctrl+K` → 勾选文件 |
| 提交 | `git commit -m "message"` | `Ctrl+K` → 输入信息 → Commit |
| 快速提交 | `git commit -am "message"` | `Ctrl+K` → Commit All |
| 修改最后一次提交 | `git commit --amend` | `Ctrl+K` → Commit → Amend |
| 推送 | `git push` | `Ctrl+Shift+K` |

```bash
# 标准提交流程
git add .
git commit -m "feat: 添加用户登录功能"
git push

# 快速修正上次提交
git commit --amend --no-edit    # 不修改提交信息
git push -f origin feature-xxx  # ⚠️ 只在自己的分支！
```

---

### 3. 拉取更新

| 操作 | 命令行 | PyCharm快捷键 |
|------|--------|--------------|
| 拉取 | `git pull` | `Ctrl+T` |
| 拉取（变基） | `git pull --rebase` | `Ctrl+T` → Rebase |
| 获取 | `git fetch` | `Ctrl+T` → Fetch |

```bash
# 推荐使用rebase保持线性历史
git pull --rebase origin main

# 设置默认使用rebase
git config pull.rebase true
```

---

## 🔄 变基操作（整理提交）

### 交互式变基 - 最实用的功能！

```bash
# 整理最近3个提交
git rebase -i HEAD~3

# 整理某个提交之后的所有提交
git rebase -i abc1234
```

**PyCharm操作：**
1. `Ctrl+Shift+A` → 搜索 "Rebase"
2. VCS → Git → Rebase
3. 或右键 Commit → Interactive Rebase from Here

**编辑界面操作：**
```bash
pick abc1234 添加登录功能
squash def5678 修复拼写       # 合并到上一个
pick ghi9012 添加测试
reword jkl3456 更新文档       # 修改提交信息
drop mno7890 临时调试代码     # 删除此提交

# 保存后：
# - squash: 会让你合并提交信息
# - reword: 会让你修改提交信息
```

**常用命令：**
- `pick` - 保留提交
- `squash` / `s` - 合并到上一个（保留信息）
- `fixup` / `f` - 合并到上一个（丢弃信息）
- `reword` / `r` - 修改提交信息
- `drop` / `d` - 删除提交

**冲突解决：**
```bash
# 如果rebase出现冲突
# 1. 在PyCharm中解决冲突（会自动弹窗）
# 2. 标记已解决
git add .
git rebase --continue

# 或者放弃
git rebase --abort
```

---

## 💾 储藏 (Stash) - 临时保存

**使用场景：** 需要紧急切换分支，但当前修改还没完成

```bash
# 储藏当前修改
git stash
git stash save "临时保存：登录功能开发中"

# 查看储藏列表
git stash list

# 恢复最近的储藏
git stash pop              # 应用并删除
git stash apply            # 只应用，不删除

# 恢复特定储藏
git stash pop stash@{1}

# 删除储藏
git stash drop
git stash clear            # 删除所有
```

**PyCharm操作：**
- `Ctrl+Shift+A` → "Stash Changes"
- VCS → Git → Uncommitted Changes → Stash Changes
- 恢复：Unstash Changes

**实战示例：**
```bash
# 正在开发功能，突然要修bug
git stash save "功能开发到一半"
git switch main
# 修复bug...
git switch feature-branch
git stash pop              # 继续开发
```

---

## 🎯 常见场景速查

### 场景1：开发新功能

```bash
# 1. 从最新main创建分支
git switch main
git pull
git switch -c feature-user-profile

# 2. 开发...
git add .
git commit -m "feat: 添加用户资料页面"

# 3. 保持同步（每天开始工作时）
git fetch origin
git rebase origin/main

# 4. 推送
git push origin feature-user-profile

# 5. 整理提交后推送（如果已经推送过）
git rebase -i HEAD~5       # 整理
git push -f origin feature-user-profile  # ⚠️ 强制推送
```

**PyCharm操作：**
1. 右下角 → New Branch from 'main'
2. 开发后 `Ctrl+K` 提交
3. VCS → Git → Rebase
4. `Ctrl+Shift+K` 推送

---

### 场景2：紧急修复Bug

```bash
# 1. 储藏当前工作
git stash

# 2. 切换到main
git switch main
git pull

# 3. 创建hotfix分支
git switch -c hotfix-login-error

# 4. 修复并提交
git add .
git commit -m "fix: 修复登录错误"

# 5. 合并到main
git switch main
git merge hotfix-login-error

# 6. 推送并打标签
git push
git tag -a v1.0.1 -m "修复登录错误"
git push origin v1.0.1

# 7. 回到原分支继续工作
git switch feature-xxx
git stash pop
```

---

### 场景3：合并代码时有冲突

```bash
# 拉取时发生冲突
git pull
# CONFLICT (content): Merge conflict in file.txt

# PyCharm会自动弹窗显示冲突
# 选择：Accept Yours / Accept Theirs / Merge

# 或手动解决后
git add file.txt
git commit              # 如果是merge
git rebase --continue   # 如果是rebase
```

**PyCharm冲突解决：**
1. 冲突文件会标红
2. 右键 → Git → Resolve Conflicts
3. 三栏对比界面选择要保留的代码
4. Mark as Resolved

---

### 场景4：撤销操作

```bash
# 撤销工作区的修改（还没add）
git restore file.txt           # 单个文件
git restore .                  # 所有文件

# 取消暂存（已经add，还没commit）
git restore --staged file.txt
git reset HEAD file.txt

# 撤销最后一次提交（还没push）
git reset HEAD~1               # 保留修改
git reset --hard HEAD~1        # 完全删除

# 撤销已推送的提交（推荐）
git revert HEAD                # 创建新提交来撤销

# 修改最后一次提交
git commit --amend             # 修改信息或添加文件
```

**PyCharm操作：**
- 撤销修改：文件右键 → Git → Rollback
- 取消暂存：Commit窗口 → 取消勾选
- 撤销提交：Git Log → 右键提交 → Undo Commit

---

### 场景5：查看历史和差异

```bash
# 查看提交历史
git log --oneline              # 简洁模式
git log --oneline --graph --all  # 图形化

# 查看某个文件的历史
git log -- file.txt

# 查看修改内容
git diff                       # 工作区 vs 暂存区
git diff HEAD                  # 工作区 vs 最新提交
git diff main..feature         # 两个分支的差异

# 查看某次提交的内容
git show abc1234
```

**PyCharm操作：**
- 查看历史：`Alt+9` (Git窗口) 或 `Ctrl+Shift+A` → "Show History"
- 查看文件历史：文件右键 → Git → Show History
- 查看差异：文件右键 → Compare With...

---

## 🎨 实用技巧

### 1. 配置Git（提升体验）

```bash
# 设置默认分支名为main
git config --global init.defaultBranch main

# pull时默认使用rebase
git config --global pull.rebase true

# 自动着色
git config --global color.ui auto

# 设置默认编辑器
git config --global core.editor "vim"

# 显示中文文件名
git config --global core.quotepath false

# 保存凭据（避免重复输入密码）
git config --global credential.helper store
```

### 2. 实用别名

```bash
# 添加到 ~/.gitconfig 或使用命令设置
git config --global alias.st status
git config --global alias.co checkout
git config --global alias.sw switch
git config --global alias.br branch
git config --global alias.ci commit
git config --global alias.lg "log --oneline --graph --all"
git config --global alias.last "log -1 HEAD"
git config --global alias.unstage "restore --staged"

# 使用：
git st        # = git status
git lg        # = git log --oneline --graph --all
git unstage file.txt
```

### 3. .gitignore 常用配置

```bash
# Python项目
__pycache__/
*.py[cod]
*.so
.env
venv/
.idea/
*.log

# Node.js项目
node_modules/
npm-debug.log
.env

# Java项目
target/
*.class
*.jar
*.war

# IDE
.idea/
.vscode/
*.iml

# OS
.DS_Store
Thumbs.db
```

---

## ⚠️ 重要提醒

### 🚫 不要做的操作

```bash
# ❌ 不要在公共分支rebase
git checkout main
git rebase feature    # 错误！会改写历史

# ❌ 不要force push公共分支
git push -f origin main    # 危险！会影响其他人

# ❌ 不要commit敏感信息
# 密码、密钥、配置文件等，使用.gitignore排除

# ✅ 正确做法
# 在main上使用merge，只在自己的feature分支rebase
git checkout main
git merge feature

# 只在自己的分支force push
git push -f origin feature-my-work
```

### ⚡ 快捷操作

```bash
# 快速提交所有修改
git commit -am "fix: 修复bug"

# 快速切换到上一个分支
git switch -

# 临时保存所有修改（包括未追踪文件）
git stash -u

# 查看最近一次提交
git show

# 查看某个文件在某次提交的内容
git show abc1234:file.txt
```

---

## 🎯 提交信息规范

使用 Conventional Commits 规范：

```bash
# 格式：<type>: <description>

# 类型：
feat:     新功能
fix:      修复bug
docs:     文档修改
style:    格式调整（不影响代码）
refactor: 重构
test:     测试
chore:    构建/工具改动

# 示例：
git commit -m "feat: 添加用户登录功能"
git commit -m "fix: 修复登录页面布局问题"
git commit -m "docs: 更新API文档"
git commit -m "refactor: 重构用户认证模块"
```

---

## 🔧 PyCharm/IDEA 特色功能

### 1. 本地历史（Local History）
即使没有commit，IDE也会保存修改历史

**操作：** 文件右键 → Local History → Show History

### 2. Shelve Changes（类似Stash）
PyCharm特有的功能，比stash更灵活

**操作：** 
- Shelve: `Ctrl+Shift+A` → "Shelve Changes"
- Unshelve: 右侧 Shelf 标签 → Unshelve

### 3. Cherry-pick（拣选提交）
从其他分支选择性地应用某个提交

**操作：**
- Git Log → 找到要拣选的提交
- 右键 → Cherry-Pick

```bash
# 命令行操作
git cherry-pick abc1234
```

### 4. 比较分支
**操作：** 右下角分支 → 选分支 → Compare with Current

### 5. Annotate（查看每行的提交者）
**操作：** 文件右键 → Git → Annotate with Git Blame

---

## 📋 快捷键汇总

| 功能 | PyCharm/IDEA快捷键 |
|------|-------------------|
| Commit | `Ctrl+K` |
| Push | `Ctrl+Shift+K` |
| Update (Pull) | `Ctrl+T` |
| Git窗口 | `Alt+9` |
| Branches | 右下角点分支名 |
| Rollback | `Ctrl+Alt+Z` |
| Show History | 文件右键 → Git → Show History |
| Compare with... | 文件右键 → Compare With |
| Local History | 文件右键 → Local History |

---

## 🆘 救命命令

### 提交错了怎么办？

```bash
# 情况1：刚提交，还没push，想修改
git commit --amend

# 情况2：已经push了，想撤销
git revert HEAD
git push

# 情况3：提交到错误的分支
git reset --soft HEAD~1  # 撤销提交，保留修改
git stash
git switch correct-branch
git stash pop
git commit
```

### 删除了重要文件怎么办？

```bash
# 还没commit
git restore file.txt

# 已经commit
git log -- file.txt      # 找到删除前的commit
git checkout abc1234 -- file.txt

# PyCharm: Local History可以恢复！
```

### 找回误删的提交

```bash
git reflog                    # 查看所有操作
git reset --hard abc1234      # 恢复到指定提交
```

---

## 💡 最佳实践

### 日常工作流

```bash
# 早上开始工作
git switch main
git pull
git switch feature-xxx
git rebase main

# 开发过程
# ... 编码 ...
git add .
git commit -m "feat: xxx"

# 晚上结束工作
git push origin feature-xxx

# 功能完成，准备合并
git rebase -i HEAD~n    # 整理提交
git rebase main         # 最后一次同步
git push -f origin feature-xxx  # 如果整理了提交
# 创建PR/MR
```

### 分支命名

```bash
feature/user-login      # 新功能
fix/login-error         # 修复bug
hotfix/security-patch   # 紧急修复
refactor/auth-module    # 重构
```

### 何时用Rebase，何时用Merge？

```bash
# ✅ 使用Rebase：
- 更新自己的feature分支
- 整理提交历史
- 保持线性历史

# ✅ 使用Merge：
- 合并feature到main
- 公共分支的更新
- 多人协作的分支
```

---

## 🎓 记住这些就够了

### 最常用的10个命令

```bash
1. git switch -c feature-xxx   # 创建并切换分支
2. git add .                    # 暂存所有修改
3. git commit -m "message"      # 提交
4. git push                     # 推送
5. git pull --rebase            # 拉取并变基
6. git stash / git stash pop    # 储藏/恢复
7. git rebase -i HEAD~n         # 整理提交
8. git switch -                 # 切换到上一个分支
9. git status                   # 查看状态
10. git log --oneline --graph   # 查看历史
```

### 一句话总结

- **Checkout/Switch**: 切换分支和文件
- **Rebase**: 变基 = 改写历史 = 整理提交
- **Stash**: 储藏 = 临时保存修改
- **Cherry-pick**: 拣选 = 复制某个提交
- **Reset**: 重置 = 撤销提交
- **Merge**: 合并 = 把两个分支合到一起

---

**记住：PyCharm的Git功能非常强大，大部分操作都可以通过界面完成！**

**但理解底层命令能让你更灵活地应对各种情况。** 💪

**遇到问题时：**
1. 不要慌
2. `git status` 看状态
3. `git reflog` 能救命
4. PyCharm的 Local History 能救命
5. 实在不行：复制代码，重新clone 😅

