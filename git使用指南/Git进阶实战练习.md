# 🎯 Git 进阶实战练习

通过实际动手练习，快速掌握Git进阶操作！

---

## 📝 练习前准备

### 创建练习仓库

```bash
# 创建练习目录
mkdir git-practice
cd git-practice

# 初始化仓库
git init

# 配置用户信息（如果还没配置）
git config user.name "Your Name"
git config user.email "your.email@example.com"

# 创建初始文件
echo "# Git Practice" > README.md
git add README.md
git commit -m "Initial commit"
```

---

## 练习1：分支切换与文件恢复 (Checkout/Switch)

### 目标
- 掌握分支切换
- 学会恢复文件
- 理解分离HEAD状态

### 步骤

```bash
# 1. 创建并切换到新分支
git switch -c feature-branch
# 或
git checkout -b feature-branch

# 2. 创建新文件
echo "Feature content" > feature.txt
git add feature.txt
git commit -m "Add feature file"

# 3. 修改文件
echo "Modified content" >> feature.txt
git status  # 查看状态

# 4. 恢复文件修改（放弃更改）
git restore feature.txt
# 或
git checkout -- feature.txt

# 5. 查看文件内容
cat feature.txt  # 应该恢复到"Feature content"

# 6. 切换回main分支
git switch main

# 7. 查看feature.txt
ls feature.txt  # 应该不存在，因为它只在feature-branch

# 8. 从其他分支恢复文件
git restore --source=feature-branch -- feature.txt
cat feature.txt  # 现在main分支也有了

# 9. 体验分离HEAD
git checkout HEAD~1  # 回到上一个提交
git status  # 看到"detached HEAD"警告

# 10. 从分离HEAD返回
git switch main
```

### ✅ 检查点

- [ ] 能够创建并切换分支
- [ ] 理解如何恢复文件
- [ ] 知道什么是分离HEAD状态

---

## 练习2：交互式变基 (Interactive Rebase)

### 目标
- 整理提交历史
- 合并、重排、修改提交
- 掌握交互式rebase

### 步骤

```bash
# 1. 创建新分支
git switch -c rebase-practice

# 2. 创建多个提交
echo "Line 1" > test.txt
git add test.txt
git commit -m "Add line 1"

echo "Line 2" >> test.txt
git add test.txt
git commit -m "Add line 2"

echo "Line 3" >> test.txt
git add test.txt
git commit -m "Add line 3"

echo "Line 4" >> test.txt
git add test.txt
git commit -m "Add line 4"

echo "Typo fixed" >> test.txt
git add test.txt
git commit -m "Fix typo"

# 3. 查看提交历史
git log --oneline

# 4. 交互式变基（整理最近5个提交）
git rebase -i HEAD~5

# 5. 在编辑器中练习不同操作：
#    - 将最后一个提交(fix typo)合并到前一个(pick -> squash)
#    - 修改某个提交信息(pick -> reword)
#    - 重新排序提交（调整行的顺序）

# 示例编辑：
# pick abc1234 Add line 1
# reword def5678 Add line 2    <- 修改提交信息
# pick ghi9012 Add line 3
# pick jkl3456 Add line 4
# squash mno7890 Fix typo      <- 合并到上一个

# 6. 保存退出，查看结果
git log --oneline

# 7. 查看文件内容
cat test.txt  # 内容应该保持不变，只是提交历史变了
```

### ✅ 检查点

- [ ] 成功合并了提交
- [ ] 修改了提交信息
- [ ] 理解交互式rebase的作用

---

## 练习3：变基与合并对比 (Rebase vs Merge)

### 目标
- 理解merge和rebase的区别
- 掌握何时使用哪个

### 步骤

```bash
# 准备工作：回到main分支
git switch main

# === Part A: Merge方式 ===

# 1. 创建merge-demo分支
git switch -c merge-demo

# 2. 在main上做一些提交
git switch main
echo "Main line 1" > main.txt
git add main.txt
git commit -m "Main: add line 1"

echo "Main line 2" >> main.txt
git add main.txt
git commit -m "Main: add line 2"

# 3. 在merge-demo上做提交
git switch merge-demo
echo "Feature line 1" > feature.txt
git add feature.txt
git commit -m "Feature: add line 1"

echo "Feature line 2" >> feature.txt
git add feature.txt
git commit -m "Feature: add line 2"

# 4. 使用merge合并main的更新
git merge main

# 5. 查看历史（注意合并提交）
git log --oneline --graph --all

# === Part B: Rebase方式 ===

# 6. 回到main，创建rebase-demo分支
git switch main
git switch -c rebase-demo

# 7. 在main上再做提交
git switch main
echo "Main line 3" >> main.txt
git add main.txt
git commit -m "Main: add line 3"

# 8. 在rebase-demo上做提交
git switch rebase-demo
echo "Another feature" > another.txt
git add another.txt
git commit -m "Feature: another feature"

# 9. 使用rebase同步main的更新
git rebase main

# 10. 查看历史（注意线性历史）
git log --oneline --graph --all

# 11. 对比两种方式
# merge-demo: 有合并提交，历史分叉
# rebase-demo: 线性历史，没有合并提交
```

### ✅ 检查点

- [ ] 看到merge产生的合并提交
- [ ] 看到rebase产生的线性历史
- [ ] 理解两者的区别和使用场景

---

## 练习4：储藏 (Stash)

### 目标
- 掌握临时保存修改
- 学会在分支间切换工作

### 步骤

```bash
# 1. 切换到一个分支
git switch main

# 2. 开始修改文件
echo "Work in progress" > wip.txt
echo "Modifying main" >> main.txt

# 3. 查看状态
git status  # 看到未提交的修改

# 4. 需要紧急切换分支，储藏当前修改
git stash save "临时保存main分支的工作"

# 5. 查看状态
git status  # 应该是干净的

# 6. 查看储藏列表
git stash list

# 7. 切换到其他分支处理紧急任务
git switch feature-branch
echo "Urgent fix" > urgent.txt
git add urgent.txt
git commit -m "Urgent fix"

# 8. 回到main分支
git switch main

# 9. 恢复储藏的工作
git stash pop  # 应用并删除储藏

# 10. 查看状态
git status  # 看到之前的修改回来了
cat wip.txt

# 11. 练习部分储藏
echo "New change" > new.txt
git add new.txt
echo "Another change" > another.txt

# 12. 只储藏未暂存的修改
git stash push --keep-index -m "只储藏未暂存的"

# 13. 查看状态
git status  # new.txt应该还在暂存区
git stash list
```

### ✅ 检查点

- [ ] 成功储藏和恢复修改
- [ ] 理解储藏的使用场景
- [ ] 掌握stash的常用命令

---

## 练习5：拣选 (Cherry-pick)

### 目标
- 学会选择性地应用提交
- 理解cherry-pick的使用场景

### 步骤

```bash
# 1. 创建两个分支
git switch main
git switch -c branch-a
git switch main
git switch -c branch-b

# 2. 在branch-a上做几个提交
git switch branch-a

echo "Feature A1" > feature-a1.txt
git add feature-a1.txt
git commit -m "Add feature A1"

echo "Feature A2" > feature-a2.txt
git add feature-a2.txt
git commit -m "Add feature A2"

echo "Bug fix" > bugfix.txt
git add bugfix.txt
git commit -m "Fix critical bug"  # 记住这个提交的hash

echo "Feature A3" > feature-a3.txt
git add feature-a3.txt
git commit -m "Add feature A3"

# 3. 查看提交历史，复制"Fix critical bug"的hash
git log --oneline  # 假设hash是 abc1234

# 4. 切换到branch-b
git switch branch-b

# 5. 只拣选bug修复的提交
git cherry-pick abc1234  # 替换为实际的hash

# 6. 查看结果
git log --oneline  # 应该看到bug fix提交
ls  # 应该有bugfix.txt，但没有feature-a*.txt

# 7. 拣选多个提交
git log --oneline branch-a  # 查看可用的提交
git cherry-pick <hash1> <hash2>  # 拣选多个

# 8. 切换到main，拣选一个范围
git switch main
git cherry-pick abc1234..def5678  # 拣选一个范围
```

### ✅ 检查点

- [ ] 成功拣选单个提交
- [ ] 成功拣选多个提交
- [ ] 理解cherry-pick的应用场景

---

## 练习6：重置 (Reset)

### 目标
- 掌握三种reset模式
- 学会撤销提交和修改

### 步骤

```bash
# 1. 创建测试分支
git switch main
git switch -c reset-practice

# 2. 创建几个提交
echo "Commit 1" > file1.txt
git add file1.txt
git commit -m "Commit 1"

echo "Commit 2" > file2.txt
git add file2.txt
git commit -m "Commit 2"

echo "Commit 3" > file3.txt
git add file3.txt
git commit -m "Commit 3"

# 3. 查看历史
git log --oneline

# === Part A: Soft Reset ===

# 4. Soft reset（保留所有修改在暂存区）
git reset --soft HEAD~2

# 5. 查看状态
git status  # file2.txt和file3.txt应该在暂存区
ls  # 所有文件都还在

# 6. 恢复提交
git commit -m "Combined commit 2 and 3"

# === Part B: Mixed Reset (默认) ===

# 7. 再创建一些提交
echo "Commit 4" > file4.txt
git add file4.txt
git commit -m "Commit 4"

echo "Commit 5" > file5.txt
git add file5.txt
git commit -m "Commit 5"

# 8. Mixed reset（保留修改在工作区）
git reset HEAD~2

# 9. 查看状态
git status  # file4.txt和file5.txt应该在工作区（未暂存）
ls  # 所有文件都还在

# === Part C: Hard Reset ===

# 10. 创建临时提交
echo "Temporary" > temp.txt
git add temp.txt
git commit -m "Temporary commit"

# 11. Hard reset（完全删除修改）⚠️
git reset --hard HEAD~1

# 12. 查看状态
git status  # 应该是干净的
ls temp.txt  # 文件应该不存在了

# === Part D: 取消暂存 ===

# 13. 修改文件并暂存
echo "Change" >> file1.txt
git add file1.txt

# 14. 取消暂存
git reset HEAD file1.txt
# 或新语法
git restore --staged file1.txt

# 15. 查看状态
git status  # 修改在工作区，但未暂存
```

### ✅ 检查点

- [ ] 理解soft、mixed、hard三种模式
- [ ] 知道何时使用哪种reset
- [ ] 掌握取消暂存的方法

---

## 练习7：标签 (Tag)

### 目标
- 学会创建和管理标签
- 理解标签的使用场景

### 步骤

```bash
# 1. 切换到main分支
git switch main

# 2. 创建轻量标签
git tag v0.1.0

# 3. 创建附注标签（推荐）
git tag -a v0.2.0 -m "Release version 0.2.0
Features:
- Feature A
- Feature B

Bug Fixes:
- Fix issue #123"

# 4. 查看所有标签
git tag

# 5. 查看标签详情
git show v0.2.0

# 6. 为历史提交打标签
git log --oneline  # 找到某个提交的hash
git tag -a v0.1.5 abc1234 -m "Hotfix release"

# 7. 列出匹配的标签
git tag -l "v0.1.*"

# 8. 检出标签（会进入分离HEAD状态）
git checkout v0.2.0
git status  # 看到"detached HEAD"

# 9. 从标签创建分支
git switch -c hotfix-0.2 v0.2.0

# 10. 删除标签
git tag -d v0.1.0

# 11. 如果有远程仓库，推送标签
# git push origin v0.2.0        # 推送单个标签
# git push origin --tags        # 推送所有标签
# git push origin :refs/tags/v0.1.0  # 删除远程标签
```

### ✅ 检查点

- [ ] 创建了轻量标签和附注标签
- [ ] 能够查看和管理标签
- [ ] 理解标签在版本管理中的作用

---

## 练习8：综合场景 - 完整的功能开发流程

### 目标
- 综合运用所学的Git技能
- 模拟真实的开发场景

### 场景描述
你需要开发一个用户登录功能，同时主分支有其他更新，还遇到了紧急bug需要修复。

### 步骤

```bash
# ===== 第一阶段：开始功能开发 =====

# 1. 从最新的main创建功能分支
git switch main
git pull  # 如果有远程仓库
git switch -c feature-user-login

# 2. 开发登录功能（多次提交）
echo "function login() {}" > login.js
git add login.js
git commit -m "Add login function"

echo ".login-form {}" > login.css
git add login.css
git commit -m "Add login styles"

echo "<form>Login</form>" > login.html
git add login.html
git commit -m "Add login HTML"

echo "// TODO: add validation" >> login.js
git add login.js
git commit -m "Add TODO for validation"

# ===== 第二阶段：主分支有更新 =====

# 3. 模拟main分支的更新
git switch main
echo "New feature in main" > main-feature.txt
git add main-feature.txt
git commit -m "Add main feature"

# ===== 第三阶段：遇到紧急bug =====

# 4. 回到功能分支，正在开发中
git switch feature-user-login
echo "More login code" >> login.js
# 还没提交，工作到一半

# 5. 突然需要修复紧急bug，储藏当前工作
git stash save "Login feature in progress"

# 6. 创建hotfix分支
git switch main
git switch -c hotfix-critical-bug

# 7. 修复bug
echo "Bug fixed" > bugfix.txt
git add bugfix.txt
git commit -m "Fix critical security bug"

# 8. 合并hotfix到main
git switch main
git merge hotfix-critical-bug

# 9. 打标签
git tag -a v1.0.1 -m "Hotfix: critical security bug"

# ===== 第四阶段：继续功能开发 =====

# 10. 回到功能分支
git switch feature-user-login

# 11. 恢复储藏的工作
git stash pop

# 12. 同步main的更新（使用rebase保持线性）
git rebase main

# 13. 如果有冲突，解决后继续
# git add <resolved-files>
# git rebase --continue

# ===== 第五阶段：整理提交历史 =====

# 14. 查看提交历史
git log --oneline

# 15. 整理提交（合并TODO相关的提交）
git rebase -i HEAD~4

# 在编辑器中：
# pick abc1234 Add login function
# pick def5678 Add login styles
# pick ghi9012 Add login HTML
# squash jkl3456 Add TODO for validation  <- 合并到上一个

# ===== 第六阶段：完成功能 =====

# 16. 最终测试，添加测试文件
echo "test('login works', ...)" > login.test.js
git add login.test.js
git commit -m "Add login tests"

# 17. 最后一次同步main
git rebase main

# 18. 合并到main（在实际项目中，这里会创建PR）
git switch main
git merge feature-user-login

# 19. 删除功能分支
git branch -d feature-user-login

# 20. 打标签
git tag -a v1.1.0 -m "Feature: User login"

# 21. 查看最终历史
git log --oneline --graph --all
```

### ✅ 检查点

- [ ] 完整走完了功能开发流程
- [ ] 正确处理了紧急bug
- [ ] 使用stash临时保存了工作
- [ ] 使用rebase保持了线性历史
- [ ] 整理了提交历史
- [ ] 正确使用了标签

---

## 练习9：冲突解决实战

### 目标
- 学会处理合并冲突
- 理解冲突产生的原因

### 步骤

```bash
# 1. 创建冲突场景
git switch main
echo "Original content" > conflict.txt
git add conflict.txt
git commit -m "Add conflict.txt"

# 2. 创建两个分支，各自修改同一文件
git switch -c branch-a
echo "Change from branch A" > conflict.txt
git add conflict.txt
git commit -m "Branch A: modify conflict.txt"

git switch main
git switch -c branch-b
echo "Change from branch B" > conflict.txt
git add conflict.txt
git commit -m "Branch B: modify conflict.txt"

# 3. 尝试合并branch-a到main
git switch main
git merge branch-a  # 成功

# 4. 尝试合并branch-b（会产生冲突）
git merge branch-b

# 5. 查看冲突
git status
cat conflict.txt

# 应该看到：
# <<<<<<< HEAD
# Change from branch A
# =======
# Change from branch B
# >>>>>>> branch-b

# 6. 解决冲突（三种方式）

# 方式1：手动编辑
vim conflict.txt
# 编辑为：Change from both branches
# 删除冲突标记

# 方式2：使用merge工具
# git mergetool

# 方式3：选择一方
# git checkout --ours conflict.txt    # 选择当前分支
# git checkout --theirs conflict.txt  # 选择要合并的分支

# 7. 标记冲突已解决
git add conflict.txt

# 8. 完成合并
git commit

# 9. 查看历史
git log --oneline --graph

# 10. 练习rebase冲突
git switch -c branch-c
echo "Another change" > conflict.txt
git add conflict.txt
git commit -m "Branch C: another change"

git switch main
echo "Main change" > conflict.txt
git add conflict.txt
git commit -m "Main: change conflict.txt"

# 11. Rebase会产生冲突
git switch branch-c
git rebase main  # 冲突！

# 12. 解决rebase冲突
vim conflict.txt  # 手动解决
git add conflict.txt
git rebase --continue

# 如果想放弃：
# git rebase --abort
```

### ✅ 检查点

- [ ] 理解冲突产生的原因
- [ ] 能够解决merge冲突
- [ ] 能够解决rebase冲突
- [ ] 知道何时使用--ours和--theirs

---

## 练习10：找回丢失的提交 (Reflog)

### 目标
- 学会使用reflog
- 能够恢复误删的提交

### 步骤

```bash
# 1. 创建一些提交
git switch main
echo "Important work 1" > important1.txt
git add important1.txt
git commit -m "Important commit 1"

echo "Important work 2" > important2.txt
git add important2.txt
git commit -m "Important commit 2"

echo "Important work 3" > important3.txt
git add important3.txt
git commit -m "Important commit 3"

# 2. 查看当前历史
git log --oneline

# 3. 误操作：hard reset（模拟删除提交）
git reset --hard HEAD~3

# 4. 查看历史（提交都没了！）
git log --oneline

# 5. 使用reflog查看所有操作历史
git reflog

# 应该看到：
# abc1234 HEAD@{0}: reset: moving to HEAD~3
# def5678 HEAD@{1}: commit: Important commit 3
# ghi9012 HEAD@{2}: commit: Important commit 2
# jkl3456 HEAD@{3}: commit: Important commit 1

# 6. 找回丢失的提交
git reset --hard HEAD@{1}
# 或
git reset --hard def5678  # 使用commit hash

# 7. 验证恢复
git log --oneline  # 提交都回来了！
ls  # 文件也都在

# 8. 另一种恢复方式：创建新分支
git reset --hard HEAD~3  # 再次"删除"
git reflog  # 找到要恢复的提交
git branch recovery-branch def5678  # 创建分支指向那个提交
git switch recovery-branch
git log --oneline  # 提交在新分支上

# 9. 查看分支被删除的历史
git branch -d recovery-branch
git reflog  # 能看到分支删除的记录
```

### ✅ 检查点

- [ ] 理解reflog的作用
- [ ] 能够使用reflog恢复提交
- [ ] 知道Git不轻易丢失数据

---

## 🎓 总结与自测

### 你应该掌握的技能

完成所有练习后，检查你是否能够：

#### 基础操作
- [ ] 熟练切换分支 (switch/checkout)
- [ ] 创建和删除分支
- [ ] 恢复文件修改

#### 变基操作
- [ ] 使用基本rebase
- [ ] 使用交互式rebase整理提交
- [ ] 合并、重排、修改提交
- [ ] 解决rebase冲突

#### 高级技巧
- [ ] 使用stash临时保存工作
- [ ] 使用cherry-pick选择性应用提交
- [ ] 理解reset的三种模式
- [ ] 创建和管理标签
- [ ] 使用reflog恢复误删的提交

#### 工作流
- [ ] 完成完整的功能开发流程
- [ ] 处理紧急bug修复
- [ ] 解决合并冲突
- [ ] 整理提交历史

### 下一步学习

如果你已经掌握了这些内容，可以继续学习：

1. **Git工作流**
   - Git Flow
   - GitHub Flow
   - GitLab Flow

2. **团队协作**
   - Pull Request/Merge Request
   - Code Review
   - CI/CD集成

3. **高级技巧**
   - Git Hooks
   - Submodules
   - Git Worktree
   - 二分查找 (git bisect)

4. **最佳实践**
   - 提交规范 (Conventional Commits)
   - 分支管理策略
   - 代码审查流程

### 练习项目建议

创建一个实际项目来应用这些技能：

```bash
# 1. 创建一个Web项目
mkdir my-web-project
cd my-web-project
git init

# 2. 初始化项目结构
mkdir src css js
echo "<!DOCTYPE html>" > index.html
echo "/* styles */" > css/style.css
echo "// app code" > js/app.js

git add .
git commit -m "Initial project structure"

# 3. 使用分支开发不同功能
git switch -c feature-navbar
git switch -c feature-footer
git switch -c feature-content

# 4. 在每个分支上开发
# 5. 使用rebase保持同步
# 6. 整理提交历史
# 7. 合并到main
# 8. 打版本标签
```

### 命令速查卡

```bash
# 分支
git switch <branch>          # 切换
git switch -c <branch>       # 创建并切换
git branch -d <branch>       # 删除

# 恢复
git restore <file>           # 恢复工作区
git restore --staged <file>  # 取消暂存

# 变基
git rebase <branch>          # 变基
git rebase -i HEAD~n         # 交互式变基
git rebase --continue        # 继续
git rebase --abort           # 放弃

# 储藏
git stash                    # 储藏
git stash pop                # 应用并删除
git stash list               # 列表

# 拣选
git cherry-pick <commit>     # 拣选提交

# 重置
git reset <commit>           # 默认mixed
git reset --soft <commit>    # 只移动HEAD
git reset --hard <commit>    # 完全重置

# 标签
git tag <tagname>            # 创建标签
git tag -a <tag> -m "msg"    # 附注标签

# 恢复
git reflog                   # 查看历史
```

---

## 🎉 恭喜！

你已经完成了Git进阶操作的实战练习！

继续实践这些技能，它们会成为你日常开发的利器。

记住：**实践是最好的老师！** 💪

有问题随时回顾 `Git进阶操作完全指南.md` 📚

