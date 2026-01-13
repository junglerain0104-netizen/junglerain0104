# 🗺️ 天地图底图更换完成！

## ✨ 更新内容

已将两个交互式可视化页面的底图从**高德地图（GCJ-02）**更换为**天地图（WGS84）**，解决管线与地图偏移的问题！

### 修改的文件

1. **交互式可视化页面**
   - 📄 `可视化页面交互/interactive_visualization.html`
   - 🔧 底图：高德地图 → 天地图
   - ✅ 坐标系：GCJ-02 → WGS84

2. **管线管理工具页面**
   - 📄 `可视化页面交互2.0/pipeline_manager.html`
   - 🔧 底图：OpenStreetMap → 天地图
   - ✅ 坐标系：WGS84 → WGS84

---

## 🎯 解决的问题

### 之前的问题
- ❌ 高德地图使用GCJ-02坐标系（火星坐标）
- ❌ 管线数据使用WGS84坐标系（GPS坐标）
- ❌ 两者不匹配，产生**50-500米偏移**
- ❌ 管线与道路无法对齐

### 现在的效果
- ✅ 天地图使用WGS84坐标系
- ✅ 与管线数据完美匹配
- ✅ **无偏移，完美对齐**
- ✅ 清晰的中文标注

---

## 🚀 立即使用

### 选项1：使用示例密钥（快速测试）

已经为您配置好了示例密钥，可以**直接使用**：

```bash
# 启动交互式可视化
cd 风险评估-风险评估单元划分/可视化页面交互
python interactive_server.py
# 访问：http://localhost:5000

# 或启动管线管理工具
cd 风险评估-风险评估单元划分/可视化页面交互2.0
python pipeline_manager_server.py
# 访问：http://localhost:5001
```

⚠️ **注意**：示例密钥为共享密钥，配额有限，建议申请自己的密钥。

---

### 选项2：配置自己的密钥（推荐⭐）

#### 一键配置

```bash
cd 风险评估-风险评估单元划分

# 步骤1：测试当前配置
python 测试天地图配置.py

# 步骤2：配置新密钥（如需要）
python 配置天地图密钥.py

# 步骤3：再次测试
python 测试天地图配置.py
```

#### 申请天地图密钥

1. 访问：https://console.tianditu.gov.cn/
2. 注册账号并登录
3. 创建应用（选择"浏览器端"）
4. 复制生成的密钥
5. 运行 `python 配置天地图密钥.py` 并输入密钥

📖 详细步骤：查看《天地图密钥申请指南.md》

---

## 📚 文档说明

为了帮助您更好地使用天地图，我创建了以下文档：

| 文档 | 说明 |
|------|------|
| 📖 **天地图底图使用说明.md** | ⭐ 快速入门，推荐首先阅读 |
| 📖 **天地图密钥申请指南.md** | 详细的密钥申请步骤和配置方法 |
| 📖 **底图配置指南.md** | 底图配置参考，包括多种底图选项 |
| 🛠️ **配置天地图密钥.py** | 自动配置工具，批量替换密钥 |
| 🧪 **测试天地图配置.py** | 测试工具，验证密钥和配置 |
| 🛠️ **坐标转换工具.py** | WGS84 ↔ GCJ-02 坐标转换（如需要） |

---

## 🎨 天地图功能特性

### 当前使用的底图

**矢量地图 + 中文标注**

```
┌─────────────────────────────┐
│                             │
│   ╔═══╗    清晰的道路轮廓    │
│   ║   ║                     │
│   ╚═══╝    白色底图         │
│                             │
│   "曲靖市"  中文地名标注      │
│                             │
└─────────────────────────────┘
```

**特点**：
- ✅ 道路、建筑物清晰
- ✅ 中文地名、街道名称
- ✅ 适合显示管线

---

### 可选的其他样式

#### 卫星影像
- 真实的卫星照片
- 适合查看地形地貌
- 修改代码：`T=vec_w` → `T=img_w`

#### 地形图
- 显示地形起伏
- 适合山区管线
- 修改代码：`T=vec_w` → `T=ter_w`

📖 详细配置：查看《天地图密钥申请指南.md》

---

## 🔍 测试验证

### 测试清单

运行测试工具：

```bash
python 测试天地图配置.py
```

应该看到：

```
✅ 天地图服务正常，可以访问
✅ interactive_visualization.html - 密钥：4c9f3459...f84cf13
✅ pipeline_manager.html - 密钥：4c9f3459...f84cf13
✅ 密钥有效
✅ 所有测试通过！天地图配置正常
```

---

### 手动测试

1. **启动服务器**
   ```bash
   python interactive_server.py
   # 或
   python pipeline_manager_server.py
   ```

2. **访问页面**
   - http://localhost:5000（交互式可视化）
   - http://localhost:5001（管线管理工具）

3. **检查效果**
   - ✅ 地图正常加载
   - ✅ 有清晰的中文标注
   - ✅ 管线与道路完美对齐
   - ✅ 无偏移

---

## 🐛 常见问题

### Q1: 地图显示空白？

**检查步骤**：

1. 按 **F12** 打开浏览器控制台
2. 查看是否有错误信息
3. 运行测试工具：
   ```bash
   python 测试天地图配置.py
   ```

**可能原因**：
- 密钥无效或配置错误
- 网络连接问题
- 防火墙限制

---

### Q2: 管线还是有偏移？

**可能原因**：数据本身是GCJ-02坐标系

**解决方法**：

```python
import geopandas as gpd

# 检查数据坐标系
gdf = gpd.read_file("您的数据.shp")
print(f"坐标系：{gdf.crs}")

# 转换为WGS84（如需要）
if gdf.crs.to_epsg() != 4326:
    gdf = gdf.to_crs("EPSG:4326")
    gdf.to_file("输出_WGS84.shp")
```

---

### Q3: 控制台显示"403 Forbidden"？

**原因**：
- 密钥无效
- 超出配额
- 应用类型配置错误

**解决**：
1. 登录 https://console.tianditu.gov.cn/
2. 检查密钥状态和配额
3. 确认应用类型为"浏览器端"
4. 如需要，重新创建应用

---

### Q4: 想换回其他底图？

#### OpenStreetMap（免费）
```javascript
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '© OpenStreetMap contributors'
}).addTo(map);
```

#### CartoDB浅色底图（免费）
```javascript
L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
    attribution: '© OpenStreetMap © CartoDB'
}).addTo(map);
```

---

## 📊 配置对比

### 天地图配置（当前✅）

```javascript
// 天地图矢量底图
L.tileLayer(`http://t{s}.tianditu.gov.cn/DataServer?T=vec_w&x={x}&y={y}&l={z}&tk=${tdtKey}`, {
    subdomains: ['0', '1', '2', '3', '4', '5', '6', '7'],
    attribution: '© 天地图 GS(2023)336号'
}).addTo(map);

// 中文标注
L.tileLayer(`http://t{s}.tianditu.gov.cn/DataServer?T=cva_w&x={x}&y={y}&l={z}&tk=${tdtKey}`, {
    subdomains: ['0', '1', '2', '3', '4', '5', '6', '7']
}).addTo(map);
```

**优点**：
- ✅ WGS84坐标系，无偏移
- ✅ 中文标注清晰
- ✅ 国内服务，速度快
- ✅ 免费使用（10万次/天）

---

### 高德地图配置（之前）

```javascript
// 高德地图
L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}', {
    subdomains: ['1', '2', '3', '4'],
    attribution: '© 高德地图'
}).addTo(map);
```

**问题**：
- ❌ GCJ-02坐标系，有偏移
- ❌ 与WGS84数据不匹配
- ❌ 管线偏移50-500米

---

## 💡 使用建议

### 日常使用
- ✅ 使用**示例密钥**进行快速测试
- ✅ 申请**自己的密钥**保证长期稳定
- ✅ 定期运行测试工具检查配置

### 生产环境
- ⭐ **必须**使用自己的密钥
- ⭐ 配置密钥时注意安全（不要提交到Git）
- ⭐ 定期检查配额使用情况

### 最佳实践
- 📝 将密钥配置分离到单独的配置文件
- 🔒 配置文件加入 `.gitignore`
- 📊 定期备份修改记录

---

## 🎯 快速命令参考

```bash
# 测试当前配置
python 测试天地图配置.py

# 配置新密钥
python 配置天地图密钥.py

# 启动交互式可视化
cd 可视化页面交互
python interactive_server.py

# 启动管线管理工具
cd 可视化页面交互2.0
python pipeline_manager_server.py

# 坐标转换（如需要）
cd 可视化页面交互2.0
python 坐标转换工具.py
```

---

## 📞 需要帮助？

### 文档资源
1. 📖 《天地图底图使用说明.md》- 快速入门
2. 📖 《天地图密钥申请指南.md》- 详细配置
3. 📖 《底图配置指南.md》- 高级配置

### 工具
1. 🧪 `测试天地图配置.py` - 验证配置
2. 🛠️ `配置天地图密钥.py` - 自动配置

### 技术支持
- 天地图官方：https://console.tianditu.gov.cn/
- API文档：https://lbs.tianditu.gov.cn/server/MapService.html
- 客服邮箱：ditu@sbsm.gov.cn

---

## ✅ 总结

### 完成的工作
- ✅ 更换两个页面的底图为天地图
- ✅ 配置示例密钥（可直接使用）
- ✅ 创建自动配置工具
- ✅ 编写详细使用文档
- ✅ 提供测试验证工具

### 获得的好处
- ✅ **无偏移**：管线与道路完美对齐
- ✅ **中文标注**：清晰的地名和道路名称
- ✅ **稳定服务**：国家官方地图服务
- ✅ **免费使用**：10万次/天配额充足

### 立即开始
```bash
# 1. 测试配置
python 测试天地图配置.py

# 2. 启动服务器
python interactive_server.py

# 3. 访问页面
# http://localhost:5000
```

**祝您使用愉快！🎉**


