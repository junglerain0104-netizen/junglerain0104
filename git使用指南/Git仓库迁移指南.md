# 🔄 Git 仓库迁移指南

如何将别人的Git仓库完全复制到自己的仓库

---

## 🎯 方法选择

根据您的需求选择合适的方法：

| 需求 | 方法 | 说明 |
|------|------|------|
| 保留完整历史记录 | **方法1：完整镜像** | 包含所有分支、标签、提交历史 |
| 只要代码，不要历史 | **方法2：全新开始** | 只复制最新代码，作为新项目 |
| 持续同步上游更新 | **方法3：Fork + 同步** | 保持与原仓库的关联 |
| 在GitHub上操作 | **方法4：GitHub Fork** | 最简单的方式 |

---

## 方法1：完整镜像克隆（推荐，保留所有历史）

### 适用场景
- ✅ 需要保留完整的提交历史
- ✅ 需要所有分支和标签
- ✅ 完全接管项目，不需要同步原仓库

### 步骤

```bash
# ===== 第一步：镜像克隆原仓库 =====
# --mirror 会克隆所有分支、标签、refs
git clone --mirror https://github.com/original-owner/repo.git

# 进入仓库目录
cd repo.git

# ===== 第二步：创建自己的新仓库 =====
# 在 GitHub/GitLab/Gitee 上创建一个新的空仓库
# 例如：https://github.com/your-username/your-new-repo.git

# ===== 第三步：推送到新仓库 =====
# 设置新的远程仓库地址
git remote set-url origin https://github.com/your-username/your-new-repo.git

# 推送所有内容（包括所有分支和标签）
git push --mirror

# ===== 第四步：删除镜像仓库，克隆正常仓库 =====
cd ..
rm -rf repo.git  # 删除镜像仓库

# 克隆新仓库进行正常开发
git clone https://github.com/your-username/your-new-repo.git
cd your-new-repo

# 查看所有分支
git branch -a

# 查看所有标签
git tag
```

### ✅ 验证结果

```bash
# 检查是否完整迁移
git log --oneline --graph --all    # 查看提交历史
git branch -a                       # 查看所有分支
git tag                             # 查看所有标签
git remote -v                       # 确认远程地址是新仓库
```

---

## 方法2：全新开始（只要代码，不要历史）

### 适用场景
- ✅ 只需要最新代码
- ✅ 不需要历史记录
- ✅ 想作为全新项目启动

### 步骤

```bash
# ===== 第一步：克隆原仓库 =====
git clone https://github.com/original-owner/repo.git my-new-project
cd my-new-project

# ===== 第二步：删除 Git 历史 =====
# Windows
rm -rf .git
# 或
rmdir /s .git

# Linux/Mac
rm -rf .git

# ===== 第三步：初始化新仓库 =====
git init
git add .
git commit -m "Initial commit: 从原项目迁移"

# ===== 第四步：关联自己的远程仓库 =====
# 先在 GitHub 创建新的空仓库
git remote add origin https://github.com/your-username/your-new-repo.git

# 推送到新仓库
git branch -M main  # 确保主分支名为 main
git push -u origin main
```

### ✅ 优点和缺点

**优点：**
- 历史干净，从头开始
- 仓库体积更小
- 适合重新规划项目

**缺点：**
- 失去所有历史记录
- 失去原有的作者信息
- 不能追溯代码变更历史

---

## 方法3：Fork + 保持同步（持续关联）

### 适用场景
- ✅ 需要定期从原仓库获取更新
- ✅ 可能向原仓库贡献代码
- ✅ 在原项目基础上进行定制开发

### 步骤

```bash
# ===== 第一步：Fork 原仓库 =====
# 在 GitHub/GitLab 上点击 "Fork" 按钮
# 这会在你的账号下创建副本

# ===== 第二步：克隆你的 Fork =====
git clone https://github.com/your-username/repo.git
cd repo

# ===== 第三步：添加上游仓库 =====
git remote add upstream https://github.com/original-owner/repo.git

# 查看远程仓库
git remote -v
# 输出：
# origin    https://github.com/your-username/repo.git (fetch)
# origin    https://github.com/your-username/repo.git (push)
# upstream  https://github.com/original-owner/repo.git (fetch)
# upstream  https://github.com/original-owner/repo.git (push)

# ===== 第四步：同步上游更新 =====
# 获取上游更新
git fetch upstream

# 合并到本地主分支
git checkout main
git merge upstream/main

# 或使用 rebase（保持线性历史）
git rebase upstream/main

# 推送到自己的仓库
git push origin main
```

### 📋 日常同步流程

```bash
# 定期同步上游仓库的更新
git fetch upstream
git checkout main
git merge upstream/main
git push origin main

# 如果在功能分支
git checkout feature-branch
git rebase main  # 或 git merge main
```

---

## 方法4：GitHub/GitLab 平台操作

### GitHub Fork（最简单）

```bash
# ===== 在 GitHub 网页上操作 =====
1. 打开原仓库页面
2. 点击右上角 "Fork" 按钮
3. 选择你的账号
4. 等待 Fork 完成

# ===== 克隆到本地 =====
git clone https://github.com/your-username/repo.git

# ===== 如果不需要保持同步，可以断开关联 =====
# 删除 upstream 远程（如果有）
git remote remove upstream

# 现在这个仓库完全是你的了
```

### GitLab Import Project

```bash
# ===== 在 GitLab 网页上操作 =====
1. 点击 "New Project"
2. 选择 "Import Project"
3. 选择 "Repository by URL"
4. 输入原仓库的 Git URL
5. 设置新项目名称
6. 点击 "Create Project"

# GitLab 会自动克隆所有内容到新项目
```

---

## 🎯 您当前的情况：维护别人的仓库

### 推荐方案：方法1（完整镜像）

```bash
# 1. 创建工作目录
mkdir repo-migration
cd repo-migration

# 2. 镜像克隆原仓库
git clone --mirror <原仓库地址> old-repo-mirror.git
cd old-repo-mirror.git

# 3. 在 GitHub/GitLab/Gitee 创建新的空仓库
#    假设新仓库地址为：https://github.com/your-username/new-repo.git

# 4. 修改远程地址并推送
git remote set-url origin https://github.com/your-username/new-repo.git
git push --mirror

# 5. 返回上级目录，删除镜像，克隆正常仓库
cd ..
rm -rf old-repo-mirror.git

# 6. 克隆新仓库进行开发
git clone https://github.com/your-username/new-repo.git
cd new-repo

# 7. 验证
git log --oneline -10          # 查看历史
git branch -a                  # 查看所有分支
git tag                        # 查看所有标签

# 8. 开始维护
git checkout -b feature-xxx    # 创建新分支开发
```

---

## 🔧 PyCharm/IDEA 中操作

### 方法1：使用 Git 命令（推荐）

在 PyCharm 的 Terminal 中执行上述命令

### 方法2：使用 IDE 功能

```
1. VCS → Get from Version Control
2. 输入原仓库地址，克隆到本地

3. 修改远程仓库地址：
   Git → Manage Remotes
   选择 origin → 点击编辑图标
   修改 URL 为新仓库地址

4. 推送所有分支：
   右下角分支 → 选择每个分支 → Push
   
   或使用命令：
   git push --all origin
   git push --tags origin
```

---

## ⚠️ 常见问题

### Q1: 推送时提示权限错误

```bash
# 确保新仓库是你有写入权限的
# 检查远程地址
git remote -v

# 如果需要修改
git remote set-url origin <新地址>
```

### Q2: 推送时提示非空仓库

```bash
# 如果新仓库不是空的，需要先拉取
git pull origin main --allow-unrelated-histories

# 或强制推送（会覆盖远程内容）⚠️
git push -f origin main
```

### Q3: 需要修改所有提交的作者信息

```bash
# 修改所有提交的作者（慎用！）
git filter-branch --env-filter '
if [ "$GIT_COMMITTER_EMAIL" = "old@email.com" ]
then
    export GIT_COMMITTER_NAME="New Name"
    export GIT_COMMITTER_EMAIL="new@email.com"
fi
if [ "$GIT_AUTHOR_EMAIL" = "old@email.com" ]
then
    export GIT_AUTHOR_NAME="New Name"
    export GIT_AUTHOR_EMAIL="new@email.com"
fi
' --tag-name-filter cat -- --branches --tags

# 强制推送
git push --force --all origin
git push --force --tags origin
```

### Q4: 只需要某些分支

```bash
# 克隆后只推送需要的分支
git clone <原仓库>
cd repo

# 修改远程地址
git remote set-url origin <新仓库>

# 只推送特定分支
git push origin main
git push origin develop
git push origin feature-xxx
```

### Q5: 仓库太大，克隆很慢

```bash
# 浅克隆（只获取最近的提交）
git clone --depth 1 <原仓库>

# 如果需要完整历史，再获取
git fetch --unshallow
```

---

## 📋 完整操作清单

### ✅ 迁移前检查

- [ ] 确认原仓库地址
- [ ] 确认需要保留的分支
- [ ] 确认需要保留的标签
- [ ] 在 GitHub/GitLab 创建新的空仓库
- [ ] 复制新仓库地址

### ✅ 迁移操作

- [ ] 镜像克隆原仓库
- [ ] 修改远程地址
- [ ] 推送所有内容
- [ ] 验证分支和标签
- [ ] 克隆新仓库进行开发

### ✅ 迁移后清理

- [ ] 删除本地镜像仓库
- [ ] 更新文档中的仓库地址
- [ ] 通知团队成员新仓库地址
- [ ] 更新 CI/CD 配置
- [ ] 更新项目相关链接

---

## 🎓 最佳实践

### 1. 保留 README 说明

```bash
# 在 README.md 中说明项目来源
echo "
## 项目说明

本项目迁移自：[原项目地址](https://github.com/original-owner/repo)

迁移日期：$(date +%Y-%m-%d)

感谢原作者的贡献！
" >> README.md

git add README.md
git commit -m "docs: 添加项目来源说明"
git push
```

### 2. 创建迁移标签

```bash
# 标记迁移时间点
git tag -a migration-start -m "迁移至新仓库：$(date +%Y-%m-%d)"
git push origin migration-start
```

### 3. 备份原仓库

```bash
# 在迁移前备份原仓库
git clone --mirror <原仓库> backup-$(date +%Y%m%d).git
# 保存到安全的地方
```

---

## 💡 快速参考

### 保留历史的完整迁移

```bash
git clone --mirror <原仓库> temp.git
cd temp.git
git remote set-url origin <新仓库>
git push --mirror
cd .. && rm -rf temp.git
git clone <新仓库>
```

### 不保留历史的迁移

```bash
git clone <原仓库> new-project
cd new-project
rm -rf .git
git init
git add .
git commit -m "Initial commit"
git remote add origin <新仓库>
git push -u origin main
```

### Fork 后断开关联

```bash
# Fork 后
git clone <你的 Fork>
cd repo
git remote remove upstream  # 删除上游关联
# 现在完全是你的仓库了
```

---

## 🆘 出错了怎么办？

### 推送失败

```bash
# 检查权限和地址
git remote -v

# 强制推送（确认无误后）
git push -f origin main
```

### 丢失了某些分支

```bash
# 查看原仓库的分支
git ls-remote <原仓库>

# 手动推送缺失的分支
git checkout -b missing-branch origin/missing-branch
git push origin missing-branch
```

### 想重新来过

```bash
# 删除新仓库的所有内容（在 GitHub 设置中）
# 或者创建一个全新的仓库
# 重新执行迁移步骤
```

---

**选择适合您情况的方法，祝迁移顺利！** 🚀

**提示：** 如果不确定，先用一个测试仓库练习一遍！


