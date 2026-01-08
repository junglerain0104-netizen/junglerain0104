# 🗺️ 地理空间数据格式转换工具 - GUI版本

## 📋 功能特点

### ✨ 核心功能
- **多格式支持**：支持 CSV、Excel、GeoJSON、JSON、Shapefile、GeoPackage、KML、Parquet、GML 等主流格式
- **格式互转**：任意格式之间自由转换
- **智能检测**：自动识别文件格式并验证
- **坐标转换**：支持多种坐标系转换（CGCS2000、WGS84、Web Mercator等）
- **地图预览**：基于天地图的可视化预览功能
- **实时日志**：转换过程实时反馈
- **友好界面**：简洁直观的图形界面

### 📊 支持的文件格式

#### 表格格式（需要WKT几何列）
- **CSV** (*.csv) - 逗号分隔值文件
- **Excel** (*.xlsx, *.xls) - Excel工作簿

#### 地理空间格式（原生支持几何）
- **GeoJSON** (*.geojson, *.json) - 地理JSON格式
- **Shapefile** (*.shp) - ESRI Shapefile
- **GeoPackage** (*.gpkg) - OGC GeoPackage
- **KML** (*.kml) - Keyhole标记语言
- **Parquet** (*.parquet) - 列式存储格式
- **GML** (*.gml) - 地理标记语言
- **SpatiaLite** (*.sqlite, *.db) - SQLite空间数据库

---

## 🚀 快速开始

### 1. 安装依赖

#### 方法一：使用 Anaconda（推荐，特别是Windows用户）

```bash
# 创建新环境
conda create -n geodata python=3.9
conda activate geodata

# 安装依赖
conda install -c conda-forge geopandas folium openpyxl pyarrow
```

#### 方法二：使用 pip

```bash
# 安装依赖
pip install -r requirements_gui.txt
```

**注意事项**：
- Windows用户安装`geopandas`可能遇到问题，强烈建议使用Anaconda
- 如果需要支持更多格式（如KML、GML），需要安装GDAL
- GDAL在Windows上安装较复杂，可从 [这里](https://www.lfd.uci.edu/~gohlke/pythonlibs/) 下载预编译包

### 2. 配置天地图API密钥（可选）

如果需要使用地图预览功能，需要申请天地图API密钥：

1. 访问 [天地图开放平台](https://console.tianditu.gov.cn/)
2. 注册账号并申请密钥（免费）
3. 在 `convert_geodata_gui.py` 中搜索 `你的天地图密钥`，替换为你的密钥

```python
# 示例（在代码第240行左右）
tiles='http://t{s}.tianditu.gov.cn/DataServer?T=img_w&x={x}&y={y}&l={z}&tk=你的密钥',
```

### 3. 运行程序

```bash
python convert_geodata_gui.py
```

---

## 📖 使用教程

### 基本使用流程

#### 步骤 1：选择输入文件
1. 点击 **"浏览..."** 按钮
2. 选择要转换的源文件
3. 程序会自动识别文件格式

**提示**：
- 如果是CSV或Excel文件，需要有WKT格式的几何列
- 默认几何列名为 `wkt_geom`，可以在界面中修改

#### 步骤 2：设置输出文件
1. 点击 **"另存为..."** 按钮
2. 选择保存位置和文件名
3. 从下拉菜单选择目标格式
4. 选择输出坐标系（可选）

**支持的坐标系**：
- `EPSG:4490` - CGCS2000（中国大地坐标系2000）
- `EPSG:4326` - WGS84（GPS常用坐标系）
- `EPSG:3857` - Web Mercator（网络地图常用）
- 保持原坐标系

#### 步骤 3：开始转换
1. 点击 **"🔄 开始转换"** 按钮
2. 观察进度条和转换日志
3. 转换完成后会弹出提示框

#### 步骤 4：地图预览（可选）
1. 点击 **"🗺️ 地图预览"** 按钮
2. 程序会在浏览器中打开天地图预览
3. 可以对比转换前后的数据（输入数据为蓝色，输出数据为红色）

---

## 🎯 典型应用场景

### 场景 1：Shapefile 转 GeoJSON

**适用于**：将传统GIS数据转换为Web应用可用的格式

1. 选择 `.shp` 文件作为输入
2. 选择 `.geojson` 作为输出格式
3. 坐标系选择 `EPSG:4326`（Web常用）
4. 开始转换

### 场景 2：Excel 转 Shapefile

**适用于**：将表格数据（含经纬度信息）转换为GIS格式

**前提条件**：Excel中需要有WKT格式的几何列，例如：
```
wkt_geom,名称,类型
POINT(116.4074 39.9042),北京,城市
LINESTRING(116.4 39.9, 116.5 40.0),道路1,道路
```

1. 选择 `.xlsx` 文件作为输入
2. 确认几何列名（默认 `wkt_geom`）
3. 选择 `.shp` 作为输出格式
4. 开始转换

### 场景 3：GeoJSON 转 CSV

**适用于**：将地理数据导出为表格，便于Excel分析

1. 选择 `.geojson` 文件作为输入
2. 选择 `.csv` 作为输出格式
3. 几何信息会自动转换为WKT格式存储在CSV中
4. 可用Excel打开查看

### 场景 4：多格式批量转换

如果需要将一个文件转换为多种格式：

1. 先进行第一次转换
2. 保持输入文件不变
3. 更改输出格式和文件名
4. 再次转换

**提示**：可以修改代码中的 `batch_convert_example()` 函数实现自动批量转换

---

## ⚙️ 高级功能

### 1. 自定义WKT列名

CSV/Excel文件中的几何列名可以自定义：

- 在"几何列名"输入框中填写你的列名
- 例如：`geometry`, `geom`, `wkt`, `shape` 等

### 2. 坐标系转换

程序支持自动坐标系转换：

- 输入数据和输出数据可以是不同坐标系
- 常用转换：
  - CGCS2000 → WGS84（用于GPS设备）
  - WGS84 → Web Mercator（用于Web地图）
  - 任意坐标系 → CGCS2000（中国标准）

### 3. 大数据处理

处理大文件时的建议：

- **CSV/Excel**：文件小于100MB时性能较好
- **Shapefile**：文件小于500MB时性能较好
- **GeoPackage**：推荐用于大数据（支持GB级）
- **Parquet**：最适合大数据，读写速度最快

**数据量过大时**：
- 地图预览会自动限制显示前1000个要素
- 转换功能不受限制

### 4. 处理不同编码

程序会自动尝试多种编码：
- UTF-8
- UTF-8-BOM
- GBK（中文Windows常用）
- GB18030（中文扩展）

如果遇到乱码，建议先用记事本转换编码为UTF-8。

---

## 🐛 常见问题

### Q1：安装geopandas失败

**A**：Windows用户强烈建议使用Anaconda：
```bash
conda install -c conda-forge geopandas
```

### Q2：提示找不到几何列

**A**：
1. 检查CSV/Excel中是否有WKT格式的几何列
2. 确认列名是否正确（区分大小写）
3. WKT格式示例：`POINT(116.4 39.9)` 或 `LINESTRING(116.4 39.9, 116.5 40.0)`

### Q3：Shapefile中文乱码

**A**：
- 程序默认使用UTF-8编码
- 如果仍有问题，可以修改代码中的 `SHP_ENCODING` 变量
- 尝试：`'gbk'`, `'gb18030'`, `'cp936'`

### Q4：KML格式不支持

**A**：需要安装GDAL：
```bash
# Anaconda用户
conda install -c conda-forge gdal

# pip用户（Windows可能需要预编译包）
pip install GDAL
```

### Q5：地图预览空白

**A**：
1. 检查是否配置了天地图API密钥
2. 检查网络连接
3. 检查数据坐标系是否为经纬度坐标（WGS84或CGCS2000）

### Q6：转换很慢

**A**：优化建议：
- 大文件建议转换为Parquet或GeoPackage格式
- CSV转其他格式时，确保WKT解析正确
- Shapefile转换时可能受字段名长度限制（最多10字符）

### Q7：内存不足

**A**：
- 分批处理大文件
- 使用GeoPackage或Parquet格式（流式处理）
- 减少同时显示的要素数量

---

## 🔧 技术说明

### WKT格式说明

Well-Known Text（WKT）是几何对象的文本表示格式：

```
# 点
POINT(116.4074 39.9042)

# 线
LINESTRING(116.4 39.9, 116.5 40.0, 116.6 40.1)

# 面
POLYGON((116.4 39.9, 116.5 39.9, 116.5 40.0, 116.4 40.0, 116.4 39.9))

# 多点
MULTIPOINT(116.4 39.9, 116.5 40.0)

# 多线
MULTILINESTRING((116.4 39.9, 116.5 40.0), (116.6 40.1, 116.7 40.2))

# 多面
MULTIPOLYGON(((116.4 39.9, 116.5 39.9, 116.5 40.0, 116.4 40.0, 116.4 39.9)))
```

### 坐标系说明

| 代码 | 名称 | 说明 | 适用场景 |
|------|------|------|----------|
| EPSG:4490 | CGCS2000 | 中国大地坐标系2000 | 中国境内标准 |
| EPSG:4326 | WGS84 | 世界大地坐标系 | GPS、Web地图 |
| EPSG:3857 | Web Mercator | 网络墨卡托投影 | 在线地图（Google、百度等） |

### 文件格式特点

| 格式 | 优点 | 缺点 | 推荐场景 |
|------|------|------|----------|
| **Shapefile** | GIS标准、兼容性好 | 文件多、字段名限制 | 传统GIS软件 |
| **GeoJSON** | 轻量、Web友好 | 文件较大 | Web应用 |
| **GeoPackage** | 单文件、支持大数据 | 较新格式 | 现代GIS项目 |
| **CSV** | 通用、易编辑 | 需要WKT列 | 数据交换、Excel分析 |
| **Parquet** | 速度快、压缩好 | 需要特殊软件 | 大数据处理 |
| **KML** | Google Earth | 功能受限 | 可视化展示 |

---

## 📚 扩展开发

### 添加新的底图

在代码中可以添加其他底图服务：

```python
# OpenStreetMap
folium.TileLayer(
    tiles='OpenStreetMap',
    name='OpenStreetMap'
).add_to(m)

# Google影像（需要代理）
folium.TileLayer(
    tiles='http://mt.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
    attr='Google',
    name='Google卫星'
).add_to(m)
```

### 批量转换脚本

修改 `batch_convert_example()` 函数：

```python
def batch_convert_all():
    """批量转换目录下所有文件"""
    import os
    
    input_dir = "输入目录"
    output_dir = "输出目录"
    target_format = ".geojson"
    
    for filename in os.listdir(input_dir):
        if filename.endswith('.shp'):
            input_path = os.path.join(input_dir, filename)
            output_path = os.path.join(output_dir, 
                          filename.replace('.shp', target_format))
            
            # 调用转换函数
            gdf = read_file(input_path)
            write_file(gdf, output_path)
```

---

## 📞 支持与反馈

### 获取帮助

1. 查看本说明文档
2. 查看程序日志输出
3. 检查 `requirements_gui.txt` 确保依赖完整

### 常用资源

- **geopandas文档**：https://geopandas.org/
- **天地图API**：https://lbs.tianditu.gov.cn/
- **GDAL文档**：https://gdal.org/
- **WKT标准**：https://en.wikipedia.org/wiki/Well-known_text_representation_of_geometry

---

## 📝 更新日志

### v2.0 (当前版本)
- ✅ 新增GUI图形界面
- ✅ 支持10+种文件格式
- ✅ 集成天地图预览
- ✅ 实时转换日志
- ✅ 格式智能检测
- ✅ 坐标系自动转换

### v1.0
- ✅ 基础命令行版本
- ✅ JSON/GeoJSON ↔ CSV转换

---

## 🙏 致谢

本工具基于以下开源项目：
- **geopandas** - 地理空间数据处理
- **folium** - 交互式地图可视化
- **shapely** - 几何对象操作
- **pandas** - 数据分析

感谢天地图提供的免费地图服务！

---

**祝使用愉快！** 🎉

