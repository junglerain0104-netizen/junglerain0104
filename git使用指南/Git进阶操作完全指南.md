# 🔧 Git 进阶操作完全指南

## 📚 目录

1. [Git基础回顾](#git基础回顾)
2. [签出 Checkout](#签出-checkout)
3. [变基 Rebase](#变基-rebase)
4. [合并 Merge vs Rebase](#合并-merge-vs-rebase)
5. [储藏 Stash](#储藏-stash)
6. [拣选 Cherry-pick](#拣选-cherry-pick)
7. [重置 Reset](#重置-reset)
8. [标签 Tag](#标签-tag)
9. [实战场景](#实战场景)
10. [最佳实践](#最佳实践)

---

## Git基础回顾

### Git的三个区域

```
工作区 (Working Directory)
    ↓ git add
暂存区 (Staging Area/Index)
    ↓ git commit
本地仓库 (Local Repository)
    ↓ git push
远程仓库 (Remote Repository)
```

### 基础命令速查

```bash
# 查看状态
git status

# 查看历史
git log
git log --oneline --graph --all

# 查看差异
git diff              # 工作区 vs 暂存区
git diff --cached     # 暂存区 vs 本地仓库
git diff HEAD         # 工作区 vs 本地仓库
```

---

## 签出 Checkout

### 💡 概念理解

**签出 (Checkout)** 是Git中最常用的命令之一，主要用于：
1. **切换分支**
2. **创建新分支**
3. **恢复文件**
4. **切换到特定提交**

### 📖 详细用法

#### 1. 切换分支

```bash
# 切换到已存在的分支
git checkout dev

# 相当于
# 1. 更新HEAD指向dev分支
# 2. 更新工作区文件为dev分支的内容
```

**可视化理解：**

```
切换前:
  main  ← HEAD
  dev

切换后:
  main
  dev   ← HEAD
```

#### 2. 创建并切换分支

```bash
# 方法1：两步走
git branch feature-login      # 创建分支
git checkout feature-login    # 切换分支

# 方法2：一步完成（推荐）
git checkout -b feature-login

# 方法3：新语法（Git 2.23+，推荐）
git switch -c feature-login
```

**应用场景：**
```bash
# 开发新功能
git checkout -b feature-user-profile

# 修复bug
git checkout -b hotfix-login-error

# 实验性功能
git checkout -b experiment-new-ui
```

#### 3. 从远程分支创建本地分支

```bash
# 拉取远程分支并创建本地分支
git checkout -b dev origin/dev

# 或者使用track（会自动关联）
git checkout --track origin/dev

# 新语法
git switch -c dev origin/dev
```

#### 4. 恢复文件（撤销修改）

```bash
# 恢复单个文件（放弃工作区的修改）
git checkout -- file.txt

# 恢复多个文件
git checkout -- file1.txt file2.txt

# 恢复整个目录
git checkout -- src/

# 恢复所有文件
git checkout -- .

# 新语法（更清晰，推荐）
git restore file.txt           # 恢复工作区
git restore --staged file.txt  # 取消暂存
```

**示例场景：**
```bash
# 情况1：不小心修改了文件，想恢复
vim index.html  # 修改了文件
git status      # 看到文件被修改
git checkout -- index.html  # 恢复原样

# 情况2：从其他分支恢复某个文件
git checkout dev -- config.js  # 从dev分支恢复config.js到当前分支
```

#### 5. 切换到特定提交（分离HEAD）

```bash
# 切换到某个提交
git checkout abc1234

# 切换到某个标签
git checkout v1.0.0

# 切换到相对位置
git checkout HEAD~1   # 上一个提交
git checkout HEAD~3   # 往前3个提交
git checkout HEAD^    # 上一个提交（等同于HEAD~1）
```

**分离HEAD状态：**

```
正常状态:
  commit1 ← commit2 ← commit3 ← main ← HEAD

分离HEAD:
  commit1 ← commit2 ← HEAD
                  ← commit3 ← main

⚠️ 警告：在分离HEAD状态下的提交可能会丢失！
```

**如何保存分离HEAD的工作：**
```bash
# 在分离HEAD状态做了修改和提交
git checkout abc1234
# ... 修改文件 ...
git commit -am "实验性修改"

# 创建分支保存这些修改
git checkout -b experiment-feature

# 或者回到原分支
git checkout main
```

### ⚠️ Checkout vs Switch vs Restore

Git 2.23引入了新命令，更清晰：

```bash
# 旧方式（checkout做所有事）
git checkout dev              # 切换分支
git checkout -b feature       # 创建并切换
git checkout -- file.txt      # 恢复文件

# 新方式（职责分离）
git switch dev                # 切换分支
git switch -c feature         # 创建并切换
git restore file.txt          # 恢复文件
```

**推荐：** 新项目使用 `switch` 和 `restore`，更清晰！

---

## 变基 Rebase

### 💡 概念理解

**变基 (Rebase)** 是将一系列提交"移动"或"复制"到新的基础提交上。

**核心思想：** 改写历史，使提交历史更加线性、整洁。

### 📖 为什么需要Rebase？

#### 场景1：保持线性历史

```bash
# 使用merge的情况
     A---B---C  feature
    /         \
D---E---F---G---M  main

# 使用rebase的情况
D---E---F---G  main
             \
              A'---B'---C'  feature

# 历史更清晰！
```

#### 场景2：整理提交

```bash
# 开发过程中的提交
添加登录功能
修复拼写错误
再次修复
添加测试
哎呀又忘了一个文件
临时提交

# rebase后
添加登录功能（包含测试）
```

### 📖 详细用法

#### 1. 基本变基

```bash
# 当前在feature分支
git checkout feature

# 变基到main分支
git rebase main

# 可视化过程：
# 之前:
#      A---B---C  feature
#     /
# D---E---F---G  main
#
# 之后:
# D---E---F---G  main
#              \
#               A'---B'---C'  feature
```

**详细步骤：**
```bash
# 1. 切换到要变基的分支
git checkout feature

# 2. 执行变基
git rebase main

# Git会：
# a. 找到feature和main的共同祖先（D）
# b. 提取feature上的所有提交（A、B、C）
# c. 将这些提交临时保存
# d. 将feature分支指向main的最新提交（G）
# e. 依次应用保存的提交（A'、B'、C'）
```

#### 2. 交互式变基（强大！）

```bash
# 整理最近的3个提交
git rebase -i HEAD~3

# 或者从某个提交开始
git rebase -i abc1234
```

**交互界面：**
```bash
pick abc1234 添加登录功能
pick def5678 修复拼写错误
pick ghi9012 添加测试

# Rebase命令:
#  p, pick   = 使用这个提交
#  r, reword = 使用这个提交，但修改提交信息
#  e, edit   = 使用这个提交，但停下来修改
#  s, squash = 使用这个提交，但合并到前一个提交
#  f, fixup  = 像squash，但丢弃提交信息
#  d, drop   = 删除这个提交
```

**常用操作示例：**

##### a) 合并提交 (Squash)

```bash
git rebase -i HEAD~3

# 修改为：
pick abc1234 添加登录功能
squash def5678 修复拼写错误
squash ghi9012 添加测试

# 结果：三个提交合并为一个
```

##### b) 修改提交信息 (Reword)

```bash
git rebase -i HEAD~3

# 修改为：
reword abc1234 添加登录功能

# Git会停下来让你修改提交信息
```

##### c) 删除提交 (Drop)

```bash
git rebase -i HEAD~3

# 修改为：
pick abc1234 添加登录功能
drop def5678 临时调试代码
pick ghi9012 添加测试

# 结果：中间的提交被删除
```

##### d) 重新排序提交

```bash
git rebase -i HEAD~3

# 直接调整行的顺序：
pick ghi9012 添加测试
pick abc1234 添加登录功能
pick def5678 修复bug

# 提交顺序会改变
```

##### e) 拆分提交 (Edit)

```bash
git rebase -i HEAD~3

# 修改为：
edit abc1234 添加登录功能

# Git会停在这个提交
git reset HEAD^          # 撤销这个提交，但保留修改
git add login.js         # 分别添加文件
git commit -m "添加登录逻辑"
git add login.css
git commit -m "添加登录样式"
git rebase --continue    # 继续
```

#### 3. 变基到远程分支

```bash
# 将本地提交变基到远程最新
git fetch origin
git rebase origin/main

# 或者一步完成
git pull --rebase origin main
```

#### 4. 解决冲突

```bash
# 执行rebase
git rebase main

# 如果遇到冲突
# CONFLICT (content): Merge conflict in file.txt

# 1. 查看冲突文件
git status

# 2. 编辑冲突文件
vim file.txt
# 手动解决冲突，删除<<<<<<, =======, >>>>>>>标记

# 3. 标记冲突已解决
git add file.txt

# 4. 继续rebase
git rebase --continue

# 如果有多个冲突，重复2-4步骤

# 如果想放弃rebase
git rebase --abort
```

**冲突示例：**
```bash
# file.txt 内容：
<<<<<<< HEAD (当前分支)
const name = "张三";
=======
const name = "李四";
>>>>>>> 要应用的提交

# 解决后：
const name = "张三"; // 或者"李四"，或者其他解决方案
```

### ⚠️ Rebase的注意事项

#### 黄金法则：不要变基已经推送的提交！

```bash
❌ 错误做法：
git push origin feature      # 推送到远程
git rebase main              # 变基（改写历史）
git push origin feature      # 会被拒绝！

# 如果强制推送：
git push -f origin feature   # 会破坏其他人的工作！

✅ 正确做法：
# 只对本地未推送的提交使用rebase
git rebase main
git push origin feature      # 第一次推送
```

**为什么？**
```
你的操作:
A---B---C  (已推送)
         \
          A'---B'---C'  (rebase后，本地)

同事的仓库:
A---B---C  (他的工作基于这个)
     \
      D  (他的新提交)

如果你强制推送，同事的D就没有基础了！
```

### 🎯 实战示例

#### 示例1：整理提交历史后推送

```bash
# 开发过程中的多次提交
git commit -m "添加登录功能"
git commit -m "修复拼写错误"
git commit -m "添加注释"
git commit -m "再次修复"

# 整理为一个提交
git rebase -i HEAD~4

# 在编辑器中：
pick abc1234 添加登录功能
fixup def5678 修复拼写错误
fixup ghi9012 添加注释
fixup jkl3456 再次修复

# 保存退出，现在只有一个整洁的提交
git log --oneline  # 查看结果

# 推送
git push origin feature-login
```

#### 示例2：保持feature分支最新

```bash
# 你在feature分支工作
git checkout feature-auth

# 同时main分支有了新提交
# 方法1：merge（会产生合并提交）
git merge main

# 方法2：rebase（保持线性历史，推荐）
git rebase main

# 如果有冲突，解决后继续
git add .
git rebase --continue
```

---

## 合并 Merge vs Rebase

### 💡 核心区别

#### Merge（合并）

```bash
git checkout main
git merge feature

# 结果：
     A---B---C  feature
    /         \
D---E---F---G---M  main (M是合并提交)

# 特点：
✅ 保留完整历史
✅ 不改写历史
✅ 安全，适合公共分支
❌ 历史可能很乱（特别是频繁合并）
❌ 会产生额外的合并提交
```

#### Rebase（变基）

```bash
git checkout feature
git rebase main

# 结果：
D---E---F---G  main
             \
              A'---B'---C'  feature

# 特点：
✅ 线性历史，清晰易读
✅ 没有额外的合并提交
❌ 改写了历史
❌ 不适合已推送的分支
❌ 可能需要解决多次冲突
```

### 📊 使用场景对比

| 场景 | 使用 Merge | 使用 Rebase |
|------|-----------|------------|
| 合并公共分支到main | ✅ | ❌ |
| 更新本地feature分支 | ⚠️ | ✅ |
| 整理提交历史 | ❌ | ✅ |
| 已推送到远程的分支 | ✅ | ❌ |
| 多人协作的分支 | ✅ | ❌ |
| 个人开发的分支 | ⚠️ | ✅ |

### 🎯 推荐工作流

```bash
# 1. 功能开发（个人分支）
git checkout -b feature-user-profile

# 2. 开发过程中保持更新（使用rebase）
git fetch origin
git rebase origin/main

# 3. 整理提交（使用interactive rebase）
git rebase -i HEAD~5

# 4. 合并到主分支（使用merge）
git checkout main
git merge feature-user-profile  # 或者用pull request

# 5. 删除功能分支
git branch -d feature-user-profile
```

---

## 储藏 Stash

### 💡 概念理解

**储藏 (Stash)** 是临时保存工作区和暂存区的修改，让你可以切换分支或处理其他任务。

**应用场景：**
- 需要紧急切换分支修bug
- 需要拉取远程更新
- 临时保存未完成的工作

### 📖 详细用法

#### 1. 基本储藏

```bash
# 储藏当前修改
git stash

# 或者带描述（推荐）
git stash save "临时保存登录功能开发"

# 新语法（Git 2.16+）
git stash push -m "临时保存登录功能开发"
```

#### 2. 查看储藏列表

```bash
# 列出所有储藏
git stash list

# 输出示例：
# stash@{0}: On feature: 临时保存登录功能开发
# stash@{1}: WIP on main: abc1234 修复bug
# stash@{2}: On dev: 实验性功能
```

#### 3. 应用储藏

```bash
# 应用最近的储藏（不删除储藏）
git stash apply

# 应用特定储藏
git stash apply stash@{1}

# 应用并删除储藏（推荐）
git stash pop

# 应用特定储藏并删除
git stash pop stash@{1}
```

#### 4. 查看储藏内容

```bash
# 查看最近储藏的修改
git stash show

# 查看详细差异
git stash show -p

# 查看特定储藏
git stash show stash@{1} -p
```

#### 5. 删除储藏

```bash
# 删除最近的储藏
git stash drop

# 删除特定储藏
git stash drop stash@{1}

# 清空所有储藏
git stash clear
```

#### 6. 高级用法

```bash
# 只储藏未暂存的修改
git stash push --keep-index

# 储藏包括未追踪的文件
git stash push -u
git stash push --include-untracked

# 储藏包括忽略的文件
git stash push -a
git stash push --all

# 储藏特定文件
git stash push -m "只储藏配置" config.js
```

#### 7. 从储藏创建分支

```bash
# 从储藏创建新分支（解决冲突的好方法）
git stash branch feature-temp stash@{0}

# Git会：
# 1. 创建新分支
# 2. 检出储藏时所在的提交
# 3. 应用储藏
# 4. 删除储藏（如果应用成功）
```

### 🎯 实战场景

#### 场景1：紧急切换分支

```bash
# 正在feature分支开发
git checkout feature-login
vim login.js  # 修改中...

# 突然需要切换到main修复紧急bug
git stash save "登录功能开发到一半"
git checkout main

# 修复bug
vim hotfix.js
git commit -am "修复紧急bug"

# 回到feature分支继续开发
git checkout feature-login
git stash pop  # 恢复之前的工作
```

#### 场景2：拉取远程更新

```bash
# 本地有修改，但需要拉取更新
git stash
git pull origin main
git stash pop

# 如果有冲突
# 解决冲突后
git add .
git stash drop  # 删除已应用的储藏
```

#### 场景3：在错误的分支工作

```bash
# 哎呀，在main分支修改了，应该在feature分支
git stash
git checkout feature-login
git stash pop

# 现在修改在正确的分支了
```

---

## 拣选 Cherry-pick

### 💡 概念理解

**拣选 (Cherry-pick)** 是将其他分支的某个或某些提交"复制"到当前分支。

**应用场景：**
- 只需要某个分支的特定提交
- 将bug修复应用到多个分支
- 将某个功能提交到其他分支

### 📖 详细用法

#### 1. 基本拣选

```bash
# 拣选单个提交
git cherry-pick abc1234

# 可视化：
# feature分支:
# A---B---C---D  feature
#         ^
#         |
# main分支:
# E---F---G---C'  main (C'是C的副本)
```

#### 2. 拣选多个提交

```bash
# 拣选多个提交
git cherry-pick abc1234 def5678 ghi9012

# 拣选一个范围（不包含起始提交）
git cherry-pick abc1234..def5678

# 拣选一个范围（包含起始提交）
git cherry-pick abc1234^..def5678
```

#### 3. 拣选时编辑

```bash
# 拣选但不提交（手动修改后再提交）
git cherry-pick -n abc1234
git cherry-pick --no-commit abc1234

# 修改后
git commit -m "修改后的提交信息"
```

#### 4. 解决冲突

```bash
# 执行拣选
git cherry-pick abc1234

# 如果冲突
# CONFLICT (content): Merge conflict in file.txt

# 1. 解决冲突
vim file.txt

# 2. 标记已解决
git add file.txt

# 3. 继续拣选
git cherry-pick --continue

# 如果放弃拣选
git cherry-pick --abort
```

### 🎯 实战场景

#### 场景1：将bug修复应用到多个分支

```bash
# 在dev分支修复了bug
git checkout dev
git commit -m "修复登录bug" # abc1234

# 需要应用到main分支
git checkout main
git cherry-pick abc1234

# 需要应用到release分支
git checkout release-1.0
git cherry-pick abc1234
```

#### 场景2：从feature分支拣选特定功能

```bash
# feature分支有多个提交
# A: 添加功能A
# B: 添加功能B
# C: 添加功能C

# 只需要功能B
git checkout main
git cherry-pick <B的commit-hash>
```

---

## 重置 Reset

### 💡 概念理解

**重置 (Reset)** 是移动HEAD指针，可以撤销提交、取消暂存等。

**三种模式：**
1. **--soft**：只移动HEAD，保留暂存区和工作区
2. **--mixed**（默认）：移动HEAD，重置暂存区，保留工作区
3. **--hard**：移动HEAD，重置暂存区和工作区

### 📖 详细用法

#### 1. 三种模式对比

```bash
# 假设有以下提交历史
A---B---C---D  (HEAD)

# Soft Reset
git reset --soft HEAD~2
# 结果：
A---B  (HEAD)
# D、C的修改在暂存区

# Mixed Reset（默认）
git reset HEAD~2
git reset --mixed HEAD~2
# 结果：
A---B  (HEAD)
# D、C的修改在工作区（未暂存）

# Hard Reset
git reset --hard HEAD~2
# 结果：
A---B  (HEAD)
# D、C的修改完全丢失！⚠️
```

#### 2. 常用操作

```bash
# 撤销最后一次提交（但保留修改）
git reset HEAD~1

# 撤销最后一次提交（包括修改）
git reset --hard HEAD~1

# 撤销暂存（取消git add）
git reset HEAD file.txt
# 或使用新语法
git restore --staged file.txt

# 回到某个提交
git reset --hard abc1234

# 回到远程分支状态
git reset --hard origin/main
```

#### 3. 取消暂存

```bash
# 取消单个文件的暂存
git reset HEAD file.txt

# 取消所有文件的暂存
git reset HEAD

# 新语法（推荐）
git restore --staged file.txt
git restore --staged .
```

### 🎯 实战场景

#### 场景1：撤销上一次提交

```bash
# 提交后发现有错误
git commit -m "添加功能"
# 哎呀，有个文件忘了加进去

# 撤销提交，保留修改
git reset HEAD~1

# 添加遗漏的文件
git add forgotten-file.txt

# 重新提交
git commit -m "添加功能（完整版）"
```

#### 场景2：合并多个提交

```bash
# 有3个提交想合并
git reset --soft HEAD~3

# 现在所有修改都在暂存区
git commit -m "合并后的提交"
```

#### 场景3：完全放弃本地修改

```bash
# 本地改乱了，想重新开始
git reset --hard HEAD

# 或者回到远程状态
git fetch origin
git reset --hard origin/main
```

### ⚠️ Reset vs Revert

```bash
# Reset：改写历史（本地使用）
git reset --hard HEAD~1
# 提交完全消失

# Revert：新建提交来撤销（推荐用于已推送的提交）
git revert HEAD
# 创建新提交，撤销HEAD的修改
```

**使用场景：**
- **Reset**：只对本地未推送的提交使用
- **Revert**：对已推送的提交使用

---

## 标签 Tag

### 💡 概念理解

**标签 (Tag)** 是Git仓库中某个特定提交的标记，通常用于标记发布版本。

**两种类型：**
1. **轻量标签**：只是一个指向提交的指针
2. **附注标签**：包含标签信息、日期、作者等（推荐）

### 📖 详细用法

#### 1. 创建标签

```bash
# 轻量标签
git tag v1.0.0

# 附注标签（推荐）
git tag -a v1.0.0 -m "发布版本 1.0.0"

# 为特定提交打标签
git tag -a v0.9.0 abc1234 -m "发布版本 0.9.0"
```

#### 2. 查看标签

```bash
# 列出所有标签
git tag

# 列出特定模式的标签
git tag -l "v1.*"

# 查看标签详情
git show v1.0.0
```

#### 3. 推送标签

```bash
# 推送单个标签
git push origin v1.0.0

# 推送所有标签
git push origin --tags

# 推送所有标签（包括轻量标签）
git push origin --follow-tags
```

#### 4. 删除标签

```bash
# 删除本地标签
git tag -d v1.0.0

# 删除远程标签
git push origin :refs/tags/v1.0.0
# 或
git push origin --delete v1.0.0
```

#### 5. 检出标签

```bash
# 检出标签（会进入分离HEAD状态）
git checkout v1.0.0

# 从标签创建分支
git checkout -b hotfix-1.0 v1.0.0
```

### 🎯 实战场景

#### 场景1：发布版本

```bash
# 准备发布v1.0.0
git checkout main
git pull origin main

# 确认所有测试通过

# 打标签
git tag -a v1.0.0 -m "发布版本 1.0.0
新功能:
- 用户登录
- 数据导出
- 性能优化

Bug修复:
- 修复登录问题
- 修复数据显示错误
"

# 推送标签
git push origin v1.0.0

# 推送到GitHub Releases
git push origin --tags
```

#### 场景2：回滚到某个版本

```bash
# 查看历史版本
git tag

# 从某个版本创建hotfix分支
git checkout -b hotfix-1.0.1 v1.0.0

# 修复bug
vim fix.js
git commit -am "修复紧急bug"

# 打新标签
git tag -a v1.0.1 -m "修复紧急bug"
git push origin v1.0.1
```

---

## 实战场景

### 场景1：完整的Feature开发流程

```bash
# 1. 创建功能分支
git checkout -b feature-user-auth

# 2. 开发过程
vim login.js
git add login.js
git commit -m "添加登录逻辑"

vim login.css
git add login.css
git commit -m "添加登录样式"

vim auth.js
git add auth.js
git commit -m "添加认证逻辑"

# 3. 保持与main同步
git fetch origin
git rebase origin/main

# 4. 整理提交历史
git rebase -i HEAD~3
# 将3个提交合并为1个

# 5. 推送到远程
git push origin feature-user-auth

# 6. 创建Pull Request（在GitHub/GitLab）

# 7. PR合并后，删除本地分支
git checkout main
git pull origin main
git branch -d feature-user-auth
```

### 场景2：紧急Bug修复

```bash
# 1. 正在feature分支开发
git checkout feature-dashboard
# ... 正在修改 ...

# 2. 紧急bug需要修复
git stash save "仪表板开发中"

# 3. 创建hotfix分支
git checkout main
git checkout -b hotfix-login-error

# 4. 修复bug
vim login.js
git commit -am "修复登录错误"

# 5. 应用到main分支
git checkout main
git merge hotfix-login-error

# 6. 打标签
git tag -a v1.0.1 -m "修复登录错误"

# 7. 推送
git push origin main
git push origin v1.0.1

# 8. 应用到其他分支
git checkout dev
git cherry-pick <hotfix的commit-hash>

# 9. 回到feature继续开发
git checkout feature-dashboard
git stash pop

# 10. 同步main的修复
git rebase main
```

### 场景3：解决合并冲突

```bash
# 1. 尝试合并
git checkout main
git merge feature-branch

# 2. 发现冲突
# CONFLICT (content): Merge conflict in config.js

# 3. 查看冲突文件
git status
git diff

# 4. 编辑冲突文件
vim config.js

# 文件内容：
# <<<<<<< HEAD
# const apiUrl = "https://api-v1.example.com";
# =======
# const apiUrl = "https://api-v2.example.com";
# >>>>>>> feature-branch

# 解决为：
# const apiUrl = "https://api-v2.example.com";

# 5. 标记已解决
git add config.js

# 6. 完成合并
git commit

# 7. 推送
git push origin main
```

### 场景4：找回丢失的提交

```bash
# 不小心hard reset了
git reset --hard HEAD~3  # 误操作！

# 使用reflog找回
git reflog

# 输出：
# abc1234 HEAD@{0}: reset: moving to HEAD~3
# def5678 HEAD@{1}: commit: 重要的提交
# ...

# 恢复到误操作前
git reset --hard def5678

# 或者创建新分支保存
git checkout -b recovery def5678
```

---

## 最佳实践

### 1. 提交规范

```bash
# 好的提交信息
git commit -m "feat: 添加用户登录功能"
git commit -m "fix: 修复登录页面布局问题"
git commit -m "docs: 更新API文档"
git commit -m "refactor: 重构用户认证模块"

# 提交类型：
# feat: 新功能
# fix: 修复bug
# docs: 文档
# style: 格式（不影响代码运行）
# refactor: 重构
# test: 测试
# chore: 构建/工具
```

### 2. 分支命名规范

```bash
# 功能分支
feature/user-authentication
feature/data-export

# 修复分支
fix/login-error
bugfix/data-display

# 热修复分支
hotfix/critical-security-issue

# 发布分支
release/v1.0.0
release/v2.0.0-beta
```

### 3. 工作流建议

```bash
# 开发新功能
1. git checkout -b feature/xxx
2. 提交多次
3. git rebase -i HEAD~n  # 整理提交
4. git rebase main       # 保持同步
5. git push origin feature/xxx
6. 创建PR
7. 合并后删除分支

# 每天开始工作
1. git checkout main
2. git pull origin main
3. git checkout feature/xxx
4. git rebase main

# 每天结束工作
1. git add .
2. git commit
3. git push origin feature/xxx
```

### 4. 什么时候用什么命令

| 操作 | 命令 | 使用场景 |
|------|------|----------|
| 切换分支 | `git switch` / `git checkout` | 日常切换 |
| 撤销修改 | `git restore` / `git checkout --` | 放弃本地修改 |
| 整理提交 | `git rebase -i` | 推送前整理历史 |
| 保持更新 | `git rebase` | 功能分支同步main |
| 合并分支 | `git merge` | PR合并到main |
| 临时保存 | `git stash` | 紧急切换分支 |
| 选择性合并 | `git cherry-pick` | 特定提交应用到其他分支 |
| 撤销提交 | `git reset` (本地) / `git revert` (已推送) | 撤销错误 |

### 5. 避免的操作

```bash
❌ 不要在公共分支上rebase
git checkout main
git rebase feature  # 错误！

❌ 不要force push公共分支
git push -f origin main  # 危险！

❌ 不要在分离HEAD状态提交
git checkout abc1234
git commit  # 提交可能丢失

✅ 正确做法
# 使用merge合并到main
git checkout main
git merge feature

# 只在自己的分支force push
git push -f origin feature/my-work

# 从分离HEAD创建分支
git checkout -b new-feature
```

---

## 快速参考

### 常用命令速查

```bash
# 分支操作
git switch dev              # 切换分支
git switch -c feature       # 创建并切换
git branch -d feature       # 删除分支
git branch -D feature       # 强制删除

# 文件操作
git restore file.txt        # 恢复文件
git restore --staged file   # 取消暂存
git restore --source=dev file.txt  # 从其他分支恢复

# 变基
git rebase main             # 变基到main
git rebase -i HEAD~3        # 交互式变基
git rebase --continue       # 继续
git rebase --abort          # 放弃

# 储藏
git stash                   # 储藏
git stash pop               # 应用并删除
git stash list              # 列表
git stash apply stash@{0}   # 应用特定储藏

# 拣选
git cherry-pick abc1234     # 拣选提交
git cherry-pick abc..def    # 拣选范围

# 重置
git reset HEAD~1            # 撤销提交（保留修改）
git reset --hard HEAD~1     # 撤销提交（删除修改）
git reset --hard origin/main # 重置到远程

# 标签
git tag v1.0.0              # 创建标签
git push origin v1.0.0      # 推送标签
git push origin --tags      # 推送所有标签
```

---

## 总结

Git进阶操作的核心是**理解Git的工作原理**：

1. **签出(Checkout/Switch/Restore)** - 切换状态
2. **变基(Rebase)** - 改写历史，保持整洁
3. **储藏(Stash)** - 临时保存，灵活切换
4. **拣选(Cherry-pick)** - 精准移植
5. **重置(Reset)** - 时光倒流
6. **标签(Tag)** - 标记里程碑

**记住：**
- 未推送的提交：随意rebase、reset
- 已推送的提交：使用merge、revert
- 公共分支：小心操作
- 个人分支：自由发挥

**多实践，多试验，Git会成为你的利器！** 🚀

