#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险评估单元划分工具（含管线预处理+道路分割优化版）

核心功能：
0. 管线数据预处理（新增）：
   - 端点捕捉：差一点没连上的端点，自动连接
   - 间隙填补：一根管线中间断开的小缺口，补上
   - 合并连通段：首尾相连的管线，合并成一条
1. 管线采样 + 筛选管线附近道路
2. 在道路交叉点处打断道路
3. 提取道路节点（端点、交叉点、拐点）
4. 道路采样
5. 创建道路段（节点到节点）
6. 管道处理：
   - 先用linemerge合并所有管线（忽略原始分段）
   - 找真正的节点（端点、交叉点、大角度拐点）
   - 过滤弯折点（度数=2且方向相近的点）
   - 只在真正节点处拆分
7. 管线段匹配道路段（平行优先：先筛平行的，再选最近的）
8. 调用高德API为管线相关的无名节点获取POI名称（最大200m）
9. 按「匹配道路段ID」生成风险单元（同一路段的管线合并）
10. 导出Excel

管道节点判断：
- 度数=1 → 端点（保留）
- 度数=2 → 看方向变化，小于30度是弯折点（过滤），否则是拐点（保留）
- 度数>=3 → 交叉点（保留）
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString, MultiPoint, box, Polygon
from shapely.ops import unary_union, linemerge, nearest_points, substring
from shapely.validation import make_valid
from shapely import STRtree
import numpy as np
from pathlib import Path
import warnings
import requests
import time
import re

warnings.filterwarnings('ignore')


# ==================== 公共工具类和函数 ====================
class UnionFind:
    """并查集，用于端点聚类和分组"""

    def __init__(self, n):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x):
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])
        return self.parent[x]

    def union(self, x, y):
        px, py = self.find(x), self.find(y)
        if px == py:
            return
        if self.rank[px] < self.rank[py]:
            px, py = py, px
        self.parent[py] = px
        if self.rank[px] == self.rank[py]:
            self.rank[px] += 1


def angle_between_vectors(v1, v2):
    """计算两个向量之间的角度（度）"""
    if v1 is None or v2 is None:
        return 90
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    dot = max(-1, min(1, dot))
    return np.degrees(np.arccos(dot))


def is_same_direction(v1, v2, threshold=30):
    """判断两个向量是否方向相近"""
    if v1 is None or v2 is None:
        return False
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    dot = max(-1, min(1, dot))
    angle = np.degrees(np.arccos(abs(dot)))
    return angle < threshold


def get_valid_string(row, field):
    """从行中获取有效的字符串字段"""
    if field not in row.index:
        return None
    val = row[field]
    if pd.isna(val):
        return None
    val = str(val).strip()
    if val == "" or val.lower() == "nan" or val.lower() == "none" or val.lower() == "null":
        return None
    return val


def get_endpoint_degrees(lines):
    """计算每个端点的度数（连接了几条线）"""
    endpoint_count = {}
    for line in lines:
        coords = list(line.coords)
        start = (round(coords[0][0], 3), round(coords[0][1], 3))
        end = (round(coords[-1][0], 3), round(coords[-1][1], 3))
        endpoint_count[start] = endpoint_count.get(start, 0) + 1
        endpoint_count[end] = endpoint_count.get(end, 0) + 1
    return endpoint_count


def get_line_direction(line, at_start=True):
    """获取线段在端点处的方向向量"""
    coords = list(line.coords)
    if len(coords) < 2:
        return None
    if at_start:
        dx = coords[1][0] - coords[0][0]
        dy = coords[1][1] - coords[0][1]
    else:
        dx = coords[-1][0] - coords[-2][0]
        dy = coords[-1][1] - coords[-2][1]
    length = np.sqrt(dx * dx + dy * dy)
    if length < 0.001:
        return None
    return (dx / length, dy / length)


def get_line_direction_at_point(line, point):
    """获取线段在某点处的方向向量"""
    coords = list(line.coords)
    proj = line.project(point)
    cumulative = 0
    for i in range(len(coords) - 1):
        seg = LineString([coords[i], coords[i + 1]])
        if cumulative + seg.length >= proj:
            dx = coords[i + 1][0] - coords[i][0]
            dy = coords[i + 1][1] - coords[i][1]
            length = np.sqrt(dx * dx + dy * dy)
            if length < 0.001:
                return None
            return (dx / length, dy / length)
        cumulative += seg.length
    return None


def get_direction_vector(line, at_start=True):
    """获取线段方向向量（改进版，往前看多个点）"""
    coords = list(line.coords)
    if len(coords) < 2:
        return None

    if at_start:
        p1 = coords[0]
        for i in range(1, min(len(coords), 5)):
            p2 = coords[i]
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            dist = np.sqrt(dx * dx + dy * dy)
            if dist > 0.1:
                return (dx / dist, dy / dist)
        return None
    else:
        p2 = coords[-1]
        for i in range(len(coords) - 2, max(-1, len(coords) - 6), -1):
            p1 = coords[i]
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            dist = np.sqrt(dx * dx + dy * dy)
            if dist > 0.1:
                return (dx / dist, dy / dist)
        return None


# 道路名称字段列表
NAME_FIELDS = ['road_name', 'NAME', 'name', 'Name', '道路名称', '道路名', '路名',
               'NAME_CHN', 'ROAD_NAME', 'RoadName', 'street', 'STREET', 'Street',
               '街道名', '街道', 'FNAME', 'fname', 'FName', 'ENTINAME', 'entiname',
               'display_name', 'DISPLAY_NAME', 'mc', 'MC', 'road']


def get_road_name(row, idx):
    """获取道路名称"""
    for field in NAME_FIELDS:
        val = get_valid_string(row, field)
        if val and not val.startswith("无名道路_"):
            return val
    return f"无名道路_{idx:06d}"


# ==================== 公共工具类和函数结束 ====================


# ==================== 配置区域 ====================
INPUT_ROAD_SHP = r"C:\Users\28547\Desktop\曲靖市道路信息\曲靖市道路信息.shp"
INPUT_PIPELINE_SHP = r"C:\Users\28547\Desktop\曲靖燃气管线_所有信息.json"
OUTPUT_DIR = r"C:\Users\28547\Desktop"

# 核心参数（加了DEFAULT_前缀）
DEFAULT_NODE_MERGE_TOLERANCE = 2.0  # 节点合并容差（米）
DEFAULT_ANGLE_THRESHOLD = 30  # 弯折点判断角度阈值（度）
DEFAULT_MAX_MATCH_DISTANCE = 50.0  # 管线-道路最大匹配距离（米）
DEFAULT_SEARCH_BUFFER = 100.0  # 搜索范围（米）

# 平行匹配参数
DEFAULT_PARALLEL_THRESHOLD = 30  # 夹角小于此值认为"平行"（度）

# ==================== 道路分割参数（新增） ====================
DEFAULT_PIPELINE_SAMPLE_INTERVAL = 50.0  # 管线采样间隔（米）
DEFAULT_PIPELINE_BUFFER_DIST = 200.0  # 管线缓冲区距离（米），只处理此范围内的道路
DEFAULT_ROAD_SAMPLE_INTERVAL = 30.0  # 道路采样间隔（米）
DEFAULT_MIN_ROAD_SAMPLE_INTERVAL = 10.0  # 最小采样间隔（米）
# ==================== 道路分割参数结束 ====================

# ==================== 管线预处理参数 ====================
DEFAULT_SNAP_TOLERANCE = 25.0  # 端点捕捉容差（米）- 距离小于此值的端点会被连接
DEFAULT_GAP_TOLERANCE = 35.0  # T型连接容差（米）- 端点到线的距离小于此值会连接
DEFAULT_DANGLE_LENGTH = 80.0  # 悬挂端最大长度（米）- 短于此值的悬挂端会被删除
DEFAULT_MERGE_ANGLE_TOLERANCE = 15.0  # 合并角度容差（度）- 方向差小于此值的共线段会被合并
DEFAULT_SMALL_LOOP_AREA = 800.0  # 小环面积阈值（平方米）- 小于此值的封闭环会被删除
DEFAULT_SIMPLIFY_TOLERANCE = 3.0  # 简化容差（米）- 用于去除小角度弯折
DEFAULT_COLLINEAR_DIST = 120.0  # 共线连接距离（米）- 方向一致且距离小于此值的线段会连接
DEFAULT_COLLINEAR_ANGLE = 30.0  # 共线连接角度（度）- 方向差小于此值认为共线
DEFAULT_PARALLEL_DIST = 15.0  # 平行管线合并距离（米）- 距离小于此值的平行管线会合并
DEFAULT_PARALLEL_ANGLE = 15.0  # 平行管线合并角度（度）- 方向差小于此值认为平行
DEFAULT_FINAL_SNAP = 30.0  # 最终端点合并距离（米）- 最后一步合并近距离端点
DEFAULT_SHORT_LINE = 50.0  # 短线段阈值（米）- 最后删除短于此值的独立线段
# ==================== 管线预处理参数结束 ====================

# ==================== 高德API配置 ====================
DEFAULT_USE_POI_NAMING = True  # 是否启用POI命名（需要高德API Key）
DEFAULT_AMAP_API_KEY = "815de02e08197a7495782f1ac58598a2"  # 你的高德API Key
DEFAULT_POI_SEARCH_RADII = [100, 200]  # 搜索半径（最大200米）
DEFAULT_POI_API_DELAY = 0.1  # API调用间隔（秒）
DEFAULT_POI_RETRY_COUNT = 3  # 失败重试次数
DEFAULT_POI_RETRY_DELAY = 2.0  # 重试前等待时间（秒）
DEFAULT_MAX_POI_CALLS = 4  # 最大API调用次数（测试用）
# ==================== 高德API配置结束 ====================

# ==================== 无名道路补偿参数 ====================
DEFAULT_UNNAMED_COMPENSATION = True  # 是否启用无名道路补偿
DEFAULT_COMPENSATION_SAMPLE_COUNT = 5  # 补偿采样点数量（沿路段均匀采样）
DEFAULT_COMPENSATION_SEARCH_RADII = [30, 60, 100, 150]  # 补偿采样的搜索半径（米）
# ==================== 无名道路补偿参数结束 ====================

# ==================== 人工标注参数 ====================
# 只标记机器真正判断不了的情况：
DEFAULT_MANUAL_CHECK_NO_NAME = True  # 两端都无名且POI全部失败（完全无法命名）
DEFAULT_MANUAL_CHECK_VERY_FAR = True  # 距离非常远（可能匹配错误）
DEFAULT_MANUAL_CHECK_DISTANCE_THRESHOLD = 100.0  # 距离超过此值才标记（米）- 放宽
DEFAULT_MANUAL_CHECK_ANGLE_THRESHOLD = 70.0  # 角度超过此值才标记（度）- 接近垂直才标记
# ==================== 人工标注参数结束 ====================

# ==================== 置信度分级参数 ====================
# 高置信度：距离近且角度小（管线沿道路敷设）
# 低置信度：距离远或角度大
DEFAULT_CONFIDENCE_DISTANCE_HIGH = 30.0  # 距离小于此值为高置信度（米）
DEFAULT_CONFIDENCE_ANGLE_HIGH = 30.0  # 角度小于此值为高置信度（度）
# ==================== 置信度分级参数结束 ====================

# 输出文件名
OUTPUT_PIPELINE_SAMPLES = "精准版_管线采样点.shp"
OUTPUT_RELATED_ROADS = "精准版_相关道路.shp"
OUTPUT_BROKEN_ROADS = "精准版_打断后道路.shp"
OUTPUT_ROAD_NODES = "精准版_道路节点.shp"
OUTPUT_ROAD_SAMPLES = "精准版_道路采样点.shp"
OUTPUT_SPLIT_ROADS = "精准版_分割后道路段.shp"
OUTPUT_ORIGINAL_PIPES = "精准版_原始管线.shp"
OUTPUT_PREPROCESSED_PIPES = "精准版_预处理后管线.shp"
OUTPUT_PIPE_NODES = "精准版_管线节点.shp"
OUTPUT_SPLIT_PIPES = "精准版_拆分后管线段.shp"
OUTPUT_MATCHED_PIPELINES = "精准版_管线匹配道路结果.shp"
OUTPUT_RISK_UNITS = "精准版_风险评估单元.shp"
OUTPUT_RELATION_CSV = "精准版_管道-道路关联表.csv"
OUTPUT_RISK_UNIT_EXCEL = "精准版_风险评估单元详细表.csv"
OUTPUT_MANUAL_CHECK = "需人工确认_列表.csv"  # 新增：需人工确认的列表
OUTPUT_VISUALIZATION = "可视化结果.html"  # 新增：可视化界面

PROJECTED_CRS = "EPSG:32648"


# ==================== 配置区域结束 ====================


def search_nearby_poi(
        lon: float,
        lat: float,
        radii: list = None,
        api_key: str = None,
        retry_count: int = None,
        retry_delay: float = None
) -> dict:
    """
    调用高德周边搜索API获取最近的POI
    逐级扩大搜索半径直到找到POI，支持失败重试

    参数：
        lon: 经度
        lat: 纬度
        radii: 搜索半径列表（米），会逐个尝试直到找到结果
        api_key: 高德API Key
        retry_count: 重试次数
        retry_delay: 重试延迟（秒）

    返回：
        {
            "poi_name": POI名称,
            "poi_type": POI类型,
            "poi_address": POI地址,
            "poi_distance": 距离（米）,
            "search_radius": 实际搜索成功的半径,
            "success": 是否成功
        }
    """
    # 设置默认值
    if api_key is None:
        api_key = DEFAULT_AMAP_API_KEY
    if radii is None:
        radii = DEFAULT_POI_SEARCH_RADII
    if retry_count is None:
        retry_count = DEFAULT_POI_RETRY_COUNT
    if retry_delay is None:
        retry_delay = DEFAULT_POI_RETRY_DELAY

    if not api_key:
        return {"success": False, "error": "未配置API Key"}

    url = "https://restapi.amap.com/v5/place/around"

    for radius in radii:
        params = {
            "key": api_key,
            "location": f"{lon},{lat}",
            "radius": radius,
            "page_size": 1,  # 只取最近的1个
            "output": "json"
        }

        # 重试机制
        for retry in range(retry_count):
            try:
                response = requests.get(url, params=params, timeout=10)
                data = response.json()

                if data.get("status") == "1" and data.get("pois") and len(data["pois"]) > 0:
                    poi = data["pois"][0]
                    return {
                        "success": True,
                        "poi_name": poi.get("name", ""),
                        "poi_type": poi.get("type", ""),
                        "poi_address": poi.get("address", ""),
                        "poi_distance": poi.get("distance", ""),
                        "poi_id": poi.get("id", ""),
                        "search_radius": radius  # 记录成功的搜索半径
                    }
                # 请求成功但没找到POI，跳出重试循环，尝试更大半径
                break

            except Exception as e:
                if retry < retry_count - 1:
                    # 还有重试机会，等待后重试
                    time.sleep(retry_delay)
                    continue
                else:
                    # 重试次数用完，返回错误
                    return {"success": False, "error": str(e)[:50]}

    # 所有半径都试过了，还是没找到
    return {"success": False, "error": f"200m内无POI"}


def enhance_nodes_with_poi(
        nodes_gdf: gpd.GeoDataFrame,
        target_node_ids: set = None,
        split_roads_gdf: gpd.GeoDataFrame = None,
        use_poi_naming=DEFAULT_USE_POI_NAMING,
        amap_api_key=DEFAULT_AMAP_API_KEY,
        max_poi_calls=DEFAULT_MAX_POI_CALLS,
        poi_search_radii=None
) -> gpd.GeoDataFrame:
    """
    用高德POI增强节点命名

    参数：
        nodes_gdf: 节点GeoDataFrame
        target_node_ids: 只处理这些节点ID（如果为None则处理所有需要命名的节点）
        split_roads_gdf: 拆分后的道路段（用于无名道路补偿采样）
        use_poi_naming: 是否启用POI命名
        amap_api_key: 高德API Key
        max_poi_calls: 最大调用次数
        poi_search_radii: 搜索半径列表

    规则：
    - 含"无名道路"的节点：用POI名称替换
    - "交叉XXXX"/"端点XXXX"格式的节点：用POI名称替换
    - 有名道路+无名道路的交叉：优化为"有名道路(POI附近)路口"
    - 重名POI添加后缀编号
    - 无名道路补偿：当端点POI搜索失败时，沿路段多点采样
    """
    # 设置默认值
    if poi_search_radii is None:
        poi_search_radii = DEFAULT_POI_SEARCH_RADII

    if not use_poi_naming:
        print("  ⏭️ 跳过POI命名（use_poi_naming = False）")
        nodes_gdf["poi_called"] = "否"
        nodes_gdf["need_manual_check"] = "否"
        return nodes_gdf

    print("\n" + "=" * 80)
    print("POI命名：调用高德API为节点获取POI名称")
    print("=" * 80)
    print(f"  📋 配置信息：")
    print(f"    - 搜索半径：{poi_search_radii} 米（逐级扩大）")
    print(f"    - 最大调用次数：{max_poi_calls} 次")
    print(f"    - 调用间隔：{DEFAULT_POI_API_DELAY} 秒")
    print(f"    - 失败重试：{DEFAULT_POI_RETRY_COUNT} 次（间隔 {DEFAULT_POI_RETRY_DELAY} 秒）")
    print(f"    - 无名道路补偿：{'启用' if DEFAULT_UNNAMED_COMPENSATION else '禁用'}")
    if DEFAULT_UNNAMED_COMPENSATION:
        print(f"    - 补偿采样点数：{DEFAULT_COMPENSATION_SAMPLE_COUNT} 个")

    # 转换为经纬度坐标系（高德API需要）
    nodes_wgs84 = nodes_gdf.to_crs("EPSG:4326")

    # 添加POI相关列
    nodes_gdf["poi_name"] = ""
    nodes_gdf["poi_type"] = ""
    nodes_gdf["poi_address"] = ""
    nodes_gdf["poi_distance"] = ""
    nodes_gdf["poi_called"] = "否"  # 标记是否调用了API
    nodes_gdf["original_node_name"] = nodes_gdf["node_name"].copy()  # 保留原始名称
    nodes_gdf["need_manual_check"] = "否"  # 新增：是否需要人工确认
    nodes_gdf["manual_check_reason"] = ""  # 新增：需要人工确认的原因

    # 统计
    total_nodes = len(nodes_gdf)
    poi_success_count = 0
    poi_fail_count = 0
    api_call_count = 0

    # 判断是否需要POI命名的正则
    unnamed_pattern = re.compile(r'无名道路_\d+')
    numbered_pattern = re.compile(r'^(交叉口|端点|拐点)\d{4}$')

    # 筛选需要处理的节点
    need_poi_indices = []
    for idx in range(len(nodes_gdf)):
        node_id = nodes_gdf.loc[idx, "node_id"]
        node_name = nodes_gdf.loc[idx, "node_name"]

        # 如果指定了目标节点，只处理目标节点
        if target_node_ids is not None and node_id not in target_node_ids:
            continue

        has_unnamed = bool(unnamed_pattern.search(node_name))
        is_numbered = bool(numbered_pattern.match(node_name))
        if has_unnamed or is_numbered:
            need_poi_indices.append(idx)

    need_poi_count = len(need_poi_indices)
    actual_to_call = min(need_poi_count, max_poi_calls)

    print(f"\n  📊 节点分析：")
    print(f"    - 总节点数：{total_nodes:,} 个")
    if target_node_ids is not None:
        print(f"    - 管线相关节点：{len(target_node_ids):,} 个")
    print(f"    - 需要POI命名：{need_poi_count:,} 个")
    print(f"    - 实际将调用：{actual_to_call:,} 次")

    if actual_to_call == 0:
        print(f"  ✅ 无需调用API")
        return nodes_gdf

    print(f"\n  🚀 开始调用高德API...")
    print(f"  " + "-" * 60)

    # 用于记录POI名称出现次数（处理重名）
    poi_name_counter = {}

    for i, idx in enumerate(need_poi_indices):
        # 检查是否达到调用上限
        if api_call_count >= max_poi_calls:
            print(f"\n  ⚠️ 已达到最大调用次数 {max_poi_calls}，停止调用")
            print(f"    剩余 {need_poi_count - api_call_count} 个节点未处理")
            break

        node_name = nodes_gdf.loc[idx, "node_name"]
        node_type = nodes_gdf.loc[idx, "node_type"]

        # 获取经纬度
        lon = nodes_wgs84.loc[idx, "geometry"].x
        lat = nodes_wgs84.loc[idx, "geometry"].y

        # 调用高德API（自动逐级扩大搜索半径）
        api_call_count += 1
        poi_result = search_nearby_poi(
            lon,
            lat,
            radii=poi_search_radii,
            api_key=amap_api_key
        )

        # 打印进度
        progress_pct = (api_call_count / actual_to_call) * 100

        if poi_result["success"]:
            poi_success_count += 1
            poi_name = poi_result["poi_name"]
            poi_type_short = poi_result["poi_type"][:15] if poi_result["poi_type"] else ""
            search_radius = poi_result.get("search_radius", "?")
            poi_dist = poi_result.get("poi_distance", "?")

            # 保存POI信息
            nodes_gdf.loc[idx, "poi_name"] = poi_name
            nodes_gdf.loc[idx, "poi_type"] = poi_result["poi_type"]
            nodes_gdf.loc[idx, "poi_address"] = poi_result["poi_address"]
            nodes_gdf.loc[idx, "poi_distance"] = poi_result["poi_distance"]
            nodes_gdf.loc[idx, "poi_called"] = "是"

            # 处理重名：记录POI名称出现次数
            if poi_name not in poi_name_counter:
                poi_name_counter[poi_name] = 0
            poi_name_counter[poi_name] += 1

            # 生成新名称
            has_unnamed = bool(unnamed_pattern.search(node_name))
            is_numbered = bool(numbered_pattern.match(node_name))

            if is_numbered:
                if node_type == "交叉点":
                    base_name = f"{poi_name}路口"
                else:
                    base_name = f"{poi_name}附近"
            elif has_unnamed:
                road_names = nodes_gdf.loc[idx, "road_names"] if "road_names" in nodes_gdf.columns else ""
                if road_names:
                    first_road = road_names.split(";")[0]
                    base_name = f"{first_road}({poi_name}附近)路口"
                else:
                    if node_type == "交叉点":
                        base_name = f"{poi_name}路口"
                    else:
                        base_name = f"{poi_name}附近"
            else:
                base_name = node_name

            # 如果POI重名（出现次数>1），添加后缀编号
            if poi_name_counter[poi_name] > 1:
                new_name = f"{base_name}_{poi_name_counter[poi_name]}"
            else:
                new_name = base_name

            nodes_gdf.loc[idx, "node_name"] = new_name

            # 打印成功信息（包含搜索半径和距离）
            suffix = f"_{poi_name_counter[poi_name]}" if poi_name_counter[poi_name] > 1 else ""
            print(
                f"  [{api_call_count:3d}/{actual_to_call}] {progress_pct:5.1f}% ✅ {node_name[:20]:20s} → {poi_name[:15]}{suffix} ({poi_dist}m, r={search_radius}m)")
        else:
            poi_fail_count += 1
            nodes_gdf.loc[idx, "poi_called"] = "是(失败)"
            error_msg = poi_result.get("error", "未知错误")[:25]

            # ========== 无名道路补偿策略 ==========
            compensation_success = False
            if DEFAULT_UNNAMED_COMPENSATION and split_roads_gdf is not None:
                # 检查是否含无名道路
                has_unnamed = bool(unnamed_pattern.search(node_name))
                if has_unnamed:
                    # 获取节点ID
                    node_id = nodes_gdf.loc[idx, "node_id"]

                    # 找到与该节点连接的道路段
                    connected_roads = split_roads_gdf[
                        (split_roads_gdf["start_node_id"] == node_id) |
                        (split_roads_gdf["end_node_id"] == node_id)
                        ]

                    if len(connected_roads) > 0:
                        # 沿每条连接的道路采样
                        for _, road in connected_roads.iterrows():
                            if compensation_success:
                                break

                            road_geom = road.geometry
                            road_length = road_geom.length

                            # 沿道路均匀采样
                            for sample_i in range(1, DEFAULT_COMPENSATION_SAMPLE_COUNT + 1):
                                if compensation_success:
                                    break

                                # 计算采样点位置（从节点端开始）
                                sample_ratio = sample_i / (DEFAULT_COMPENSATION_SAMPLE_COUNT + 1)
                                sample_dist = road_length * sample_ratio

                                try:
                                    sample_point = road_geom.interpolate(sample_dist)
                                    # 转换为经纬度
                                    sample_gdf = gpd.GeoDataFrame(
                                        [{"geometry": sample_point}],
                                        crs=split_roads_gdf.crs
                                    ).to_crs("EPSG:4326")
                                    sample_lon = sample_gdf.iloc[0].geometry.x
                                    sample_lat = sample_gdf.iloc[0].geometry.y

                                    # 用补偿半径搜索POI
                                    comp_result = search_nearby_poi(
                                        sample_lon,
                                        sample_lat,
                                        radii=DEFAULT_COMPENSATION_SEARCH_RADII,
                                        api_key=amap_api_key
                                    )
                                    api_call_count += 1

                                    if comp_result["success"]:
                                        # 补偿成功！
                                        poi_success_count += 1
                                        compensation_success = True

                                        poi_name = comp_result["poi_name"]
                                        nodes_gdf.loc[idx, "poi_name"] = poi_name
                                        nodes_gdf.loc[idx, "poi_type"] = comp_result["poi_type"]
                                        nodes_gdf.loc[idx, "poi_address"] = comp_result["poi_address"]
                                        nodes_gdf.loc[idx, "poi_distance"] = f"补偿采样{sample_dist:.0f}m处"
                                        nodes_gdf.loc[idx, "poi_called"] = "是(补偿)"

                                        # 处理重名
                                        if poi_name not in poi_name_counter:
                                            poi_name_counter[poi_name] = 0
                                        poi_name_counter[poi_name] += 1

                                        # 生成新名称
                                        road_names = nodes_gdf.loc[
                                            idx, "road_names"] if "road_names" in nodes_gdf.columns else ""
                                        if road_names:
                                            first_road = road_names.split(";")[0]
                                            base_name = f"{first_road}({poi_name}附近)路口"
                                        else:
                                            node_type = nodes_gdf.loc[idx, "node_type"]
                                            if node_type == "交叉点":
                                                base_name = f"{poi_name}路口"
                                            else:
                                                base_name = f"{poi_name}附近"

                                        if poi_name_counter[poi_name] > 1:
                                            new_name = f"{base_name}_{poi_name_counter[poi_name]}"
                                        else:
                                            new_name = base_name

                                        nodes_gdf.loc[idx, "node_name"] = new_name
                                        print(
                                            f"  [{api_call_count:3d}/{actual_to_call}] {progress_pct:5.1f}% 🔄 {node_name[:20]:20s} → {poi_name[:15]}(补偿采样)")
                                        break

                                    time.sleep(DEFAULT_POI_API_DELAY)
                                except Exception as e:
                                    continue

            # 如果补偿也失败，标记需要人工确认
            if not compensation_success:
                print(
                    f"  [{api_call_count:3d}/{actual_to_call}] {progress_pct:5.1f}% ❌ {node_name[:20]:20s} → 失败: {error_msg}")

                # 标记需要人工确认（只标记无名道路且POI失败的）
                if DEFAULT_MANUAL_CHECK_NO_NAME and bool(unnamed_pattern.search(node_name)):
                    nodes_gdf.loc[idx, "need_manual_check"] = "是"
                    nodes_gdf.loc[idx, "manual_check_reason"] = "无名道路POI搜索失败"

        # API调用间隔
        time.sleep(DEFAULT_POI_API_DELAY)

    print(f"  " + "-" * 60)
    print(f"\n  📊 POI命名统计：")
    print(f"    - 实际API调用：{api_call_count:,} 次")
    print(f"    - 调用成功：{poi_success_count:,} 次 ({poi_success_count / max(api_call_count, 1) * 100:.1f}%)")
    print(f"    - 调用失败：{poi_fail_count:,} 次")

    # 统计重名POI
    duplicate_pois = {k: v for k, v in poi_name_counter.items() if v > 1}
    if duplicate_pois:
        print(f"    - 重名POI：{len(duplicate_pois)} 个（已添加后缀编号）")

    print(f"  ✅ POI命名完成")
    return nodes_gdf


def load_data(file_path: str) -> gpd.GeoDataFrame:
    """加载空间数据"""
    print(f"\n正在加载数据：{file_path}")
    try:
        if file_path.endswith(('.json', '.geojson')):
            gdf = gpd.read_file(file_path)
        else:
            try:
                gdf = gpd.read_file(file_path, encoding='utf-8')
            except:
                gdf = gpd.read_file(file_path, encoding='gbk')

        gdf = gdf.dropna(subset=['geometry']).reset_index(drop=True)

        print(f"  ✅ 加载成功")
        print(f"    - 要素数量：{len(gdf):,} 条")
        print(f"    - 坐标系：{gdf.crs}")
        print(f"    - 几何类型：{', '.join(gdf.geometry.type.unique())}")
        return gdf

    except Exception as e:
        print(f"  ❌ 加载失败：{str(e)}")
        raise


# ==================== 道路分割相关函数（来自小工具） ====================
def sample_pipelines(pipes_gdf: gpd.GeoDataFrame, sample_interval=DEFAULT_PIPELINE_SAMPLE_INTERVAL) -> gpd.GeoDataFrame:
    """
    对管线进行采样
    """
    print("\n" + "=" * 80)
    print("步骤1：管线采样")
    print("=" * 80)

    sample_points = []
    point_id = 1

    print(f"  采样间隔：{sample_interval} 米")

    for idx, row in pipes_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        lines = []
        if isinstance(geom, LineString):
            lines = [geom]
        elif isinstance(geom, MultiLineString):
            lines = list(geom.geoms)

        for line in lines:
            if not isinstance(line, LineString) or line.length < 1:
                continue

            length = line.length

            # 计算采样点数量
            n_samples = max(1, int(length / sample_interval))

            # 均匀采样（包括端点）
            for i in range(n_samples + 1):
                dist = (i / max(1, n_samples)) * length
                pt = line.interpolate(dist)

                sample_points.append({
                    "geometry": pt,
                    "sample_id": f"PS_{point_id:06d}",
                    "pipe_idx": idx,
                    "distance_along": round(dist, 1),
                    "pipe_length": round(length, 1),
                    "is_endpoint": (i == 0 or i == n_samples)
                })
                point_id += 1

    # 检查是否有采样点
    if not sample_points:
        print("  ⚠️ 没有生成采样点")
        # 返回空的GeoDataFrame但保持正确的结构
        return gpd.GeoDataFrame(
            columns=["geometry", "sample_id", "pipe_idx", "distance_along", "pipe_length", "is_endpoint"],
            crs=pipes_gdf.crs,
            geometry="geometry"
        )

    sample_gdf = gpd.GeoDataFrame(sample_points, crs=pipes_gdf.crs, geometry="geometry")

    print(f"  ✅ 生成 {len(sample_gdf):,} 个管线采样点")
    return sample_gdf


def filter_roads_near_pipelines(roads_gdf: gpd.GeoDataFrame, pipe_samples_gdf: gpd.GeoDataFrame,
                                buffer_dist=DEFAULT_PIPELINE_BUFFER_DIST) -> gpd.GeoDataFrame:
    """
    筛选管线采样点附近的道路
    """
    print("\n" + "=" * 80)
    print("步骤2：筛选管线附近的道路")
    print("=" * 80)

    print(f"  缓冲区距离：{buffer_dist} 米")
    print(f"  原始道路数：{len(roads_gdf):,} 条")

    # 创建管线采样点的联合缓冲区
    print("  正在创建缓冲区...")
    buffer_union = pipe_samples_gdf.geometry.buffer(buffer_dist).unary_union

    # 筛选与缓冲区相交的道路
    print("  正在筛选道路...")
    related_roads = roads_gdf[roads_gdf.geometry.intersects(buffer_union)].copy()

    print(f"  ✅ 筛选出 {len(related_roads):,} 条相关道路 ({len(related_roads) / len(roads_gdf) * 100:.1f}%)")

    return related_roads


def break_roads_at_intersections(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    在道路交叉点处打断道路（优化版）
    """
    print("\n" + "=" * 80)
    print("步骤3：在道路交叉点处打断")
    print("=" * 80)

    # 1. 提取线段
    print("  正在提取线段...")
    all_lines = []
    line_attrs = []

    for idx, row in roads_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        road_name = get_road_name(row, idx)

        geoms = [geom] if isinstance(geom, LineString) else list(geom.geoms) if isinstance(geom,
                                                                                           MultiLineString) else []

        for g in geoms:
            if isinstance(g, LineString) and len(g.coords) >= 2:
                coords = [(c[0], c[1]) for c in g.coords]
                line = LineString(coords)
                if line.length > 0.1:
                    all_lines.append(line)
                    line_attrs.append({"road_name": road_name, "original_idx": idx})

    print(f"    提取了 {len(all_lines):,} 条线段")

    # 2. 用STRtree找交叉点并记录打断位置
    print("  正在查找交叉点...")
    tree = STRtree(all_lines)
    split_points_per_line = [[] for _ in range(len(all_lines))]
    intersection_count = 0

    for i, line_i in enumerate(all_lines):
        if i % 1000 == 0 and i > 0:
            print(f"    进度：{i:,}/{len(all_lines):,}...")

        candidates = tree.query(line_i)

        for j in candidates:
            if j <= i:
                continue

            line_j = all_lines[j]
            if not line_i.intersects(line_j):
                continue

            try:
                intersection = line_i.intersection(line_j)
            except:
                continue

            if intersection.is_empty:
                continue

            points = []
            if isinstance(intersection, Point):
                points = [intersection]
            elif isinstance(intersection, MultiPoint):
                points = list(intersection.geoms)
            elif hasattr(intersection, 'geoms'):
                points = [g for g in intersection.geoms if isinstance(g, Point)]

            for pt in points:
                intersection_count += 1

                proj_i = line_i.project(pt)
                if 0.5 < proj_i < line_i.length - 0.5:
                    split_points_per_line[i].append(proj_i)

                proj_j = line_j.project(pt)
                if 0.5 < proj_j < line_j.length - 0.5:
                    split_points_per_line[j].append(proj_j)

    print(f"    发现 {intersection_count:,} 个交叉点")

    # 3. 打断道路
    print("  正在打断道路...")
    split_lines = []
    split_attrs = []

    for line_idx, line in enumerate(all_lines):
        attrs = line_attrs[line_idx]
        proj_points = split_points_per_line[line_idx]

        if len(proj_points) == 0:
            split_lines.append(line)
            split_attrs.append(attrs)
            continue

        proj_points = sorted(set(proj_points))

        current_pos = 0
        for proj in proj_points:
            if proj > current_pos + 0.5:
                seg = substring(line, current_pos, proj)
                if seg.length > 0.5:
                    split_lines.append(seg)
                    split_attrs.append(attrs.copy())
            current_pos = proj

        if current_pos < line.length - 0.5:
            seg = substring(line, current_pos, line.length)
            if seg.length > 0.5:
                split_lines.append(seg)
                split_attrs.append(attrs.copy())

    print(f"    打断后：{len(all_lines):,} → {len(split_lines):,} 条")

    result_gdf = gpd.GeoDataFrame(split_attrs, geometry=split_lines, crs=roads_gdf.crs)
    result_gdf["road_id"] = [f"ROAD_{i + 1:06d}" for i in range(len(result_gdf))]
    result_gdf["length_m"] = result_gdf.geometry.length

    print(f"  ✅ 步骤3完成")
    return result_gdf


def extract_road_nodes(
        roads_gdf: gpd.GeoDataFrame,
        node_merge_tolerance=DEFAULT_NODE_MERGE_TOLERANCE,
        angle_threshold=DEFAULT_ANGLE_THRESHOLD
) -> gpd.GeoDataFrame:
    """
    提取道路节点并命名
    节点命名规则：
    - 交叉点：XX路与YY路交叉口
    - 端点：XX路端点
    - 拐点：XX路拐点
    """
    print("\n" + "=" * 80)
    print("步骤4：提取道路节点")
    print("=" * 80)

    # 收集端点
    print("  正在收集端点...")
    point_connections = {}

    for idx, row in roads_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        if isinstance(geom, MultiLineString):
            geom = max(geom.geoms, key=lambda x: x.length)

        if not isinstance(geom, LineString) or len(geom.coords) < 2:
            continue

        coords = list(geom.coords)
        road_name = row.get("road_name", "")

        for is_start in [True, False]:
            coord = coords[0] if is_start else coords[-1]
            coord_key = (round(coord[0], 3), round(coord[1], 3))
            direction = get_direction_vector(geom, at_start=is_start)

            if coord_key not in point_connections:
                point_connections[coord_key] = []
            point_connections[coord_key].append({
                "road_idx": idx,
                "road_name": road_name,
                "is_start": is_start,
                "direction": direction,
                "point": Point(coord)
            })

    print(f"    收集到 {len(point_connections):,} 个端点")

    # 合并邻近端点
    print(f"  正在合并邻近端点（容差：{node_merge_tolerance}米）...")
    point_list = list(point_connections.keys())
    n_points = len(point_list)

    uf = UnionFind(n_points)

    points_gdf_temp = gpd.GeoDataFrame(
        {"idx": range(n_points)},
        geometry=[Point(p) for p in point_list],
        crs=roads_gdf.crs
    )
    sindex = points_gdf_temp.sindex

    for i in range(n_points):
        pt = point_list[i]
        query_box = box(pt[0] - node_merge_tolerance, pt[1] - node_merge_tolerance,
                        pt[0] + node_merge_tolerance, pt[1] + node_merge_tolerance)
        candidates = list(sindex.query(query_box, predicate='intersects'))

        for j in candidates:
            if j <= i:
                continue
            pt2 = point_list[j]
            dist = np.sqrt((pt[0] - pt2[0]) ** 2 + (pt[1] - pt2[1]) ** 2)
            if dist <= node_merge_tolerance:
                uf.union(i, j)

    merged_points = {}
    for i in range(n_points):
        root = uf.find(i)
        if root not in merged_points:
            merged_points[root] = {"connections": [], "coords": []}
        merged_points[root]["connections"].extend(point_connections[point_list[i]])
        merged_points[root]["coords"].append(point_list[i])

    print(f"    合并后：{len(merged_points):,} 个节点")

    # 判断节点类型并命名
    print("  正在判断节点类型并命名...")
    nodes = []
    stats = {"端点": 0, "交叉点": 0, "拐点": 0, "弯折点": 0}
    counters = {"交叉口": 1, "端点": 1, "拐点": 1}

    for root_idx, data in merged_points.items():
        connections = data["connections"]
        coords = data["coords"]
        degree = len(connections)

        center_x = np.mean([c[0] for c in coords])
        center_y = np.mean([c[1] for c in coords])
        center_point = Point(center_x, center_y)

        # 收集所有道路名，区分有名道路和无名道路
        named_roads = []  # 有名道路
        unnamed_roads = []  # 无名道路（带编号）
        for c in connections:
            rn = c.get('road_name', '')
            if not rn:
                continue
            if rn.startswith("无名道路_"):
                if rn not in unnamed_roads:
                    unnamed_roads.append(rn)
            else:
                if rn not in named_roads:
                    named_roads.append(rn)

        # 合并所有道路名用于保存（有名优先）
        road_names_list = named_roads + unnamed_roads

        # 判断节点类型
        if degree == 1:
            node_type = "端点"
            stats["端点"] += 1
        elif degree >= 3:
            node_type = "交叉点"
            stats["交叉点"] += 1
        else:  # degree == 2
            conn1, conn2 = connections[0], connections[1]
            dir1 = conn1["direction"]
            dir2 = conn2["direction"]

            if not conn1["is_start"] and dir1:
                dir1 = (-dir1[0], -dir1[1])
            if not conn2["is_start"] and dir2:
                dir2 = (-dir2[0], -dir2[1])

            if is_same_direction(dir1, dir2, angle_threshold):
                node_type = "弯折点"
                stats["弯折点"] += 1
                continue  # 跳过弯折点，不保存
            else:
                node_type = "拐点"
                stats["拐点"] += 1

        # 生成节点名称
        if node_type == "交叉点":
            if len(named_roads) >= 2:
                # 至少两条有名道路
                node_name = f"{named_roads[0]}与{named_roads[1]}交叉口"
            elif len(named_roads) == 1 and len(unnamed_roads) >= 1:
                # 一条有名道路 + 无名道路（带编号）
                node_name = f"{named_roads[0]}与{unnamed_roads[0]}交叉口"
            elif len(named_roads) == 1:
                # 只有一条有名道路，没有找到无名道路编号
                node_name = f"{named_roads[0]}与无名道路交叉口"
            elif len(unnamed_roads) >= 2:
                # 没有有名道路，但有两条无名道路
                node_name = f"{unnamed_roads[0]}与{unnamed_roads[1]}交叉口"
            elif len(unnamed_roads) == 1:
                # 只有一条无名道路
                node_name = f"{unnamed_roads[0]}交叉口"
            else:
                node_name = f"交叉口{counters['交叉口']:04d}"
                counters['交叉口'] += 1
        elif node_type == "端点":
            if named_roads:
                node_name = f"{named_roads[0]}端点"
            elif unnamed_roads:
                node_name = f"{unnamed_roads[0]}端点"
            else:
                node_name = f"端点{counters['端点']:04d}"
                counters['端点'] += 1
        else:  # 拐点
            if named_roads:
                node_name = f"{named_roads[0]}拐点"
            elif unnamed_roads:
                node_name = f"{unnamed_roads[0]}拐点"
            else:
                node_name = f"拐点{counters['拐点']:04d}"
                counters['拐点'] += 1

        nodes.append({
            "geometry": center_point,
            "node_type": node_type,
            "node_name": node_name,
            "road_names": ";".join(road_names_list) if road_names_list else "",
            "degree": degree
        })

    print(
        f"    端点：{stats['端点']:,}，交叉点：{stats['交叉点']:,}，拐点：{stats['拐点']:,}，弯折点(已过滤)：{stats['弯折点']:,}")

    if not nodes:
        return gpd.GeoDataFrame(columns=["geometry", "node_name", "node_type"], crs=roads_gdf.crs, geometry="geometry")

    nodes_gdf = gpd.GeoDataFrame(nodes, crs=roads_gdf.crs, geometry="geometry")

    # 生成节点ID
    type_prefix = {"端点": "DD", "交叉点": "JC", "拐点": "GD"}
    type_counters = {"端点": 1, "交叉点": 1, "拐点": 1}
    node_ids = []
    for _, row in nodes_gdf.iterrows():
        nt = row["node_type"]
        prefix = type_prefix.get(nt, "ND")
        node_ids.append(f"{prefix}{type_counters[nt]:04d}")
        type_counters[nt] += 1
    nodes_gdf["node_id"] = node_ids

    print(f"  ✅ 步骤4完成：{len(nodes_gdf):,} 个节点")
    return nodes_gdf


def sample_roads(
        roads_gdf: gpd.GeoDataFrame,
        road_sample_interval=DEFAULT_ROAD_SAMPLE_INTERVAL,
        min_road_sample_interval=DEFAULT_MIN_ROAD_SAMPLE_INTERVAL
) -> gpd.GeoDataFrame:
    """
    对道路进行采样
    """
    print("\n" + "=" * 80)
    print("步骤5：道路采样")
    print("=" * 80)

    sample_points = []
    point_id = 1

    print(f"  基础采样间隔：{road_sample_interval} 米")

    for idx, row in roads_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        lines = []
        if isinstance(geom, LineString):
            lines = [geom]
        elif isinstance(geom, MultiLineString):
            lines = list(geom.geoms)

        road_name = get_road_name(row, idx)

        for line in lines:
            if not isinstance(line, LineString) or line.length < 1:
                continue

            length = line.length

            # 根据长度调整采样间隔
            if length < 30:
                interval = max(min_road_sample_interval, length / 3)
            elif length < 100:
                interval = 20
            elif length < 300:
                interval = 30
            else:
                interval = road_sample_interval

            # 计算采样数（至少1个）
            n_samples = max(1, int(length / interval))

            # 均匀分布（不含端点）
            for i in range(1, n_samples + 1):
                dist = (i / (n_samples + 1)) * length
                pt = line.interpolate(dist)

                sample_points.append({
                    "geometry": pt,
                    "sample_id": f"RS_{point_id:06d}",
                    "road_idx": idx,
                    "road_name": road_name,
                    "distance_along": round(dist, 1),
                    "road_length": round(length, 1)
                })
                point_id += 1

    if not sample_points:
        return gpd.GeoDataFrame(columns=["geometry", "sample_id"], crs=roads_gdf.crs, geometry="geometry")

    sample_gdf = gpd.GeoDataFrame(sample_points, crs=roads_gdf.crs, geometry="geometry")

    print(f"  ✅ 步骤5完成：{len(sample_gdf):,} 个道路采样点")
    return sample_gdf


def create_road_segments(
        broken_roads_gdf: gpd.GeoDataFrame,
        nodes_gdf: gpd.GeoDataFrame,
        node_merge_tolerance=DEFAULT_NODE_MERGE_TOLERANCE
) -> gpd.GeoDataFrame:
    """
    创建道路段，连接节点，并命名为"XX节点到YY节点"
    """
    print("\n" + "=" * 80)
    print("步骤6：创建道路段并命名")
    print("=" * 80)

    nodes_sindex = nodes_gdf.sindex

    # 坐标到节点映射
    coord_to_node = {}
    for _, node in nodes_gdf.iterrows():
        coord_key = (round(node.geometry.x, 3), round(node.geometry.y, 3))
        coord_to_node[coord_key] = {
            "node_id": node["node_id"],
            "node_name": node["node_name"],
            "node_type": node["node_type"]
        }

    segments = []
    segment_id = 1
    matched = partial = unmatched = 0
    search_tol = node_merge_tolerance * 3  # 使用参数而不是全局变量

    print(f"  正在处理 {len(broken_roads_gdf):,} 条道路...")

    for idx, row in broken_roads_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        if isinstance(geom, MultiLineString):
            geom = max(geom.geoms, key=lambda x: x.length)

        if not isinstance(geom, LineString) or geom.length < 0.1:
            continue

        coords = list(geom.coords)
        start_pt = Point(coords[0])
        end_pt = Point(coords[-1])

        road_name = row.get("road_name", f"道路_{idx}")
        road_id = row.get("road_id", f"ROAD_{idx:06d}")

        # 查找起点节点（先精确匹配，再空间搜索）
        start_key = (round(coords[0][0], 3), round(coords[0][1], 3))
        start_node = coord_to_node.get(start_key)

        if not start_node:
            start_box = box(start_pt.x - search_tol, start_pt.y - search_tol,
                            start_pt.x + search_tol, start_pt.y + search_tol)
            candidates = list(nodes_sindex.query(start_box, predicate='intersects'))
            min_dist = float('inf')
            for ni in candidates:
                node = nodes_gdf.iloc[ni]
                dist = start_pt.distance(node.geometry)
                if dist < min_dist and dist < search_tol:
                    min_dist = dist
                    start_node = {"node_id": node["node_id"], "node_name": node["node_name"],
                                  "node_type": node["node_type"]}

        # 查找终点节点
        end_key = (round(coords[-1][0], 3), round(coords[-1][1], 3))
        end_node = coord_to_node.get(end_key)

        if not end_node:
            end_box = box(end_pt.x - search_tol, end_pt.y - search_tol,
                          end_pt.x + search_tol, end_pt.y + search_tol)
            candidates = list(nodes_sindex.query(end_box, predicate='intersects'))
            min_dist = float('inf')
            for ni in candidates:
                node = nodes_gdf.iloc[ni]
                dist = end_pt.distance(node.geometry)
                if dist < min_dist and dist < search_tol:
                    min_dist = dist
                    end_node = {"node_id": node["node_id"], "node_name": node["node_name"],
                                "node_type": node["node_type"]}

        # 统计匹配情况
        if start_node and end_node:
            matched += 1
            match_status = "完全匹配"
        elif start_node or end_node:
            partial += 1
            match_status = "部分匹配"
        else:
            unmatched += 1
            match_status = "未匹配"

        # 跳过起终点相同的极短路段
        if start_node and end_node and start_node["node_id"] == end_node["node_id"]:
            continue

        # 生成段名称
        start_name = start_node["node_name"] if start_node else "未知起点"
        end_name = end_node["node_name"] if end_node else "未知终点"
        segment_name = f"{start_name}到{end_name}"

        segments.append({
            "geometry": geom,
            "road_segment_id": f"ROAD_SEG_{segment_id:06d}",
            "segment_name": segment_name,  # 关键：段命名
            "road_id": road_id,
            "original_road_name": road_name,
            "start_node_id": start_node["node_id"] if start_node else "",
            "end_node_id": end_node["node_id"] if end_node else "",
            "start_node_name": start_name,
            "end_node_name": end_name,
            "segment_length_m": round(geom.length, 1),
            "match_status": match_status
        })
        segment_id += 1

    if not segments:
        return gpd.GeoDataFrame(columns=["geometry", "road_segment_id", "segment_name"], crs=broken_roads_gdf.crs,
                                geometry="geometry")

    segments_gdf = gpd.GeoDataFrame(segments, crs=broken_roads_gdf.crs, geometry="geometry")

    print(f"\n  📊 匹配统计：")
    print(f"    完全匹配：{matched:,} 条 ({matched / len(segments) * 100:.1f}%)")
    print(f"    部分匹配：{partial:,} 条")
    print(f"    未匹配：{unmatched:,} 条")
    print(f"    总长度：{segments_gdf['segment_length_m'].sum():,.0f} 米")
    print(f"  ✅ 步骤6完成：{len(segments_gdf):,} 条道路段")
    return segments_gdf


# ==================== 道路分割相关函数结束 ====================


def get_line_direction_vector(geom):
    """获取线段的主方向向量（归一化）"""
    if geom is None or geom.is_empty:
        return None

    if isinstance(geom, MultiLineString):
        # 取最长的线
        geom = max(geom.geoms, key=lambda x: x.length)

    coords = list(geom.coords)
    if len(coords) < 2:
        return None

    # 用起点和终点计算整体方向
    start = coords[0]
    end = coords[-1]
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length = np.sqrt(dx * dx + dy * dy)

    if length < 1e-6:
        return None

    return (dx / length, dy / length)


def get_longest_segment_direction(geom):
    """
    获取管线中最长直线段的方向
    处理管道有大角度弯曲的情况，按最长部分来算方向
    """
    if geom is None or geom.is_empty:
        return None

    if isinstance(geom, MultiLineString):
        # 找最长的子线
        geom = max(geom.geoms, key=lambda x: x.length)

    coords = list(geom.coords)
    if len(coords) < 2:
        return None

    if len(coords) == 2:
        # 只有两个点，直接算
        dx = coords[1][0] - coords[0][0]
        dy = coords[1][1] - coords[0][1]
        length = np.sqrt(dx * dx + dy * dy)
        if length < 1e-6:
            return None
        return (dx / length, dy / length)

    # 找最长的线段
    max_length = 0
    best_direction = None

    for i in range(len(coords) - 1):
        dx = coords[i + 1][0] - coords[i][0]
        dy = coords[i + 1][1] - coords[i][1]
        seg_length = np.sqrt(dx * dx + dy * dy)

        if seg_length > max_length:
            max_length = seg_length
            if seg_length > 1e-6:
                best_direction = (dx / seg_length, dy / seg_length)

    # 如果最长段太短，回退到整体方向
    total_length = geom.length
    if max_length < total_length * 0.3:  # 最长段不到总长30%，用整体方向
        return get_line_direction_vector(geom)

    return best_direction


def calculate_direction_angle(v1, v2):
    """
    计算两个方向向量的夹角（0-90度）
    0度=完全平行，90度=完全垂直
    """
    if v1 is None or v2 is None:
        return 90  # 无法计算时返回垂直

    # 点积
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    dot = max(-1, min(1, dot))  # 防止浮点误差

    # 夹角（0-180度），用abs因为方向可能相反
    angle = np.arccos(abs(dot)) * 180 / np.pi

    return angle  # 0-90度


def calculate_parallel_length(pipe_geom, road_geom, angle_threshold=30, distance_threshold=30, sample_interval=5):
    """
    计算管线与道路平行且靠近的长度

    方法：沿管线每隔sample_interval米采样一个点，检查：
    1. 该点到道路的距离是否小于distance_threshold
    2. 该段管线的方向是否与道路平行（夹角小于angle_threshold）

    只有同时满足"近"和"平行"的部分才计入
    """
    if pipe_geom is None or road_geom is None:
        return 0

    if pipe_geom.is_empty or road_geom.is_empty:
        return 0

    # 获取道路方向
    road_dir = get_line_direction_vector(road_geom)
    if road_dir is None:
        return 0

    # 处理MultiLineString
    if isinstance(pipe_geom, MultiLineString):
        total = 0
        for line in pipe_geom.geoms:
            total += calculate_parallel_length(line, road_geom, angle_threshold, distance_threshold, sample_interval)
        return total

    # 沿管线采样
    pipe_length = pipe_geom.length
    if pipe_length < 1:
        return 0

    parallel_length = 0
    coords = list(pipe_geom.coords)

    # 沿线采样检查
    current_dist = 0
    while current_dist < pipe_length:
        try:
            # 获取当前位置的点
            point = pipe_geom.interpolate(current_dist)

            # 检查距离
            dist_to_road = point.distance(road_geom)

            if dist_to_road <= distance_threshold:
                # 距离OK，检查方向
                # 获取管线在该点附近的方向
                next_dist = min(current_dist + sample_interval, pipe_length)
                if next_dist > current_dist:
                    next_point = pipe_geom.interpolate(next_dist)
                    dx = next_point.x - point.x
                    dy = next_point.y - point.y
                    seg_len = np.sqrt(dx * dx + dy * dy)

                    if seg_len > 0.1:
                        pipe_dir = (dx / seg_len, dy / seg_len)
                        angle = calculate_direction_angle(pipe_dir, road_dir)

                        if angle <= angle_threshold:
                            # 既近又平行，计入
                            parallel_length += sample_interval

            current_dist += sample_interval

        except:
            current_dist += sample_interval
            continue

    return parallel_length


def calculate_avg_distance_along_pipe(pipe_geom, road_geom, sample_interval=10):
    """
    计算管线沿线到道路的平均距离
    沿管线每隔sample_interval米采样，计算平均距离
    """
    if pipe_geom is None or road_geom is None:
        return float('inf')

    if pipe_geom.is_empty or road_geom.is_empty:
        return float('inf')

    # 处理MultiLineString
    if isinstance(pipe_geom, MultiLineString):
        total_dist = 0
        total_len = 0
        for line in pipe_geom.geoms:
            avg_d = calculate_avg_distance_along_pipe(line, road_geom, sample_interval)
            if avg_d < float('inf'):
                total_dist += avg_d * line.length
                total_len += line.length
        if total_len > 0:
            return total_dist / total_len
        return float('inf')

    pipe_length = pipe_geom.length
    if pipe_length < 1:
        return pipe_geom.distance(road_geom)

    distances = []
    current_dist = 0

    while current_dist <= pipe_length:
        try:
            point = pipe_geom.interpolate(current_dist)
            dist_to_road = point.distance(road_geom)
            distances.append(dist_to_road)
        except:
            pass
        current_dist += sample_interval

    if distances:
        return np.mean(distances)
    return float('inf')


def preprocess_pipelines(
        pipes_gdf: gpd.GeoDataFrame,
        snap_tolerance=DEFAULT_SNAP_TOLERANCE,
        gap_tolerance=DEFAULT_GAP_TOLERANCE,
        dangle_length=DEFAULT_DANGLE_LENGTH,
        small_loop_area=DEFAULT_SMALL_LOOP_AREA,
        simplify_tolerance=DEFAULT_SIMPLIFY_TOLERANCE,
        collinear_dist=DEFAULT_COLLINEAR_DIST,
        collinear_angle=DEFAULT_COLLINEAR_ANGLE,
        parallel_dist=DEFAULT_PARALLEL_DIST,
        parallel_angle=DEFAULT_PARALLEL_ANGLE,
        short_line=DEFAULT_SHORT_LINE,
        final_snap=DEFAULT_FINAL_SNAP
) -> gpd.GeoDataFrame:
    """
    管线数据预处理/清洗

    处理：
    1. 在线段交叉处打断（解决穿过交叉点多出一截的问题）
    2. T型连接（端点延伸到最近的线上，形成丁字路口）
    3. 端点聚类（差一点没连上的端点合并）
    4. 删除短悬挂端（小毛毛）
    5. 合并连通线段
    """
    print("\n" + "=" * 80)
    print("步骤0：管线数据预处理（清洗原始数据）")
    print("=" * 80)
    print(f"  📋 配置参数：")
    print(f"    - 端点捕捉容差：{snap_tolerance} 米")
    print(f"    - T型连接容差：{gap_tolerance} 米")
    print(f"    - 悬挂端最大长度：{dangle_length} 米")
    print(f"    - 小环面积阈值：{small_loop_area} 平方米")
    print(f"    - 简化容差：{simplify_tolerance} 米")
    print(f"    - 共线连接距离：{collinear_dist} 米")
    print(f"    - 共线连接角度：{collinear_angle} 度")
    print(f"    - 平行合并距离：{parallel_dist} 米")
    print(f"    - 平行合并角度：{parallel_angle} 度")
    print(f"    - 短线段阈值：{short_line} 米")
    print(f"    - 最终端点合并：{final_snap} 米")

    # 统计原始数据
    original_count = len(pipes_gdf)
    original_length = pipes_gdf.geometry.length.sum()
    print(f"\n  📊 原始数据：")
    print(f"    - 管线数量：{original_count:,} 条")
    print(f"    - 总长度：{original_length:,.1f} 米")

    # ==================== 1. 提取所有线段（转2D） ====================
    print("\n  [1/5] 数据提取与拓扑修复...")
    print("    ├─ 提取线段...")
    all_lines = []

    for idx, row in pipes_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        geoms_to_process = []
        if isinstance(geom, LineString):
            geoms_to_process = [geom]
        elif isinstance(geom, MultiLineString):
            geoms_to_process = list(geom.geoms)

        for g in geoms_to_process:
            if isinstance(g, LineString) and len(g.coords) >= 2:
                coords = [(c[0], c[1]) for c in g.coords]
                line = LineString(coords)
                if line.length > 0.1:
                    all_lines.append(line)

    print(f"    提取了 {len(all_lines)} 条线段")

    # ==================== 2. 在线段交叉处打断 ====================
    print("    ├─ 在线段交叉处打断...")

    # 找出所有线段之间的交点
    all_intersection_points = []

    for i in range(len(all_lines)):
        for j in range(i + 1, len(all_lines)):
            line_i = all_lines[i]
            line_j = all_lines[j]

            if not line_i.intersects(line_j):
                continue

            intersection = line_i.intersection(line_j)

            if intersection.is_empty:
                continue

            if isinstance(intersection, Point):
                all_intersection_points.append(intersection)
            elif isinstance(intersection, MultiPoint):
                all_intersection_points.extend(list(intersection.geoms))
            elif hasattr(intersection, 'geoms'):
                for g in intersection.geoms:
                    if isinstance(g, Point):
                        all_intersection_points.append(g)

    print(f"    发现 {len(all_intersection_points)} 个交叉点")

    # 在交叉点处打断所有线段
    if len(all_intersection_points) > 0:
        split_lines = []

        for line in all_lines:
            points_on_line = []
            for pt in all_intersection_points:
                dist = line.distance(pt)
                if dist < 0.5:
                    proj = line.project(pt)
                    if 0.5 < proj < line.length - 0.5:
                        points_on_line.append((proj, pt))

            if len(points_on_line) == 0:
                split_lines.append(line)
                continue

            points_on_line.sort(key=lambda x: x[0])

            current_pos = 0
            segments = []
            for proj, pt in points_on_line:
                if proj > current_pos + 0.5:
                    seg = substring(line, current_pos, proj)
                    if seg.length > 0.5:
                        segments.append(seg)
                current_pos = proj

            if current_pos < line.length - 0.5:
                seg = substring(line, current_pos, line.length)
                if seg.length > 0.5:
                    segments.append(seg)

            if len(segments) > 0:
                split_lines.extend(segments)
            else:
                split_lines.append(line)

        print(f"    打断后：{len(all_lines)} → {len(split_lines)} 条")
        all_lines = split_lines

    # ==================== 3. T型连接（端点延伸到最近的线上） ====================
    print(f"\n  [2/5] 连接修复...")
    print(f"    ├─ T型连接（容差：{gap_tolerance}米）...")

    # 建立线段空间索引
    lines_gdf_temp = gpd.GeoDataFrame({"idx": range(len(all_lines))}, geometry=all_lines, crs=pipes_gdf.crs)
    line_sindex = lines_gdf_temp.sindex

    # 收集端点信息
    endpoints = []
    endpoint_count = {}
    for i, line in enumerate(all_lines):
        coords = list(line.coords)
        start_coord = (round(coords[0][0], 3), round(coords[0][1], 3))
        end_coord = (round(coords[-1][0], 3), round(coords[-1][1], 3))

        endpoints.append({"point": Point(coords[0]), "coord": start_coord, "line_idx": i, "is_start": True})
        endpoints.append({"point": Point(coords[-1]), "coord": end_coord, "line_idx": i, "is_start": False})

        endpoint_count[start_coord] = endpoint_count.get(start_coord, 0) + 1
        endpoint_count[end_coord] = endpoint_count.get(end_coord, 0) + 1

    # 找T型连接点（需要方向检查）
    t_connections = []
    for ep in endpoints:
        if endpoint_count[ep["coord"]] > 1:
            continue

        pt = ep["point"]
        line_idx = ep["line_idx"]
        my_line = all_lines[line_idx]

        # 获取我这条线在端点处的方向
        my_dir = get_line_direction(my_line, at_start=ep["is_start"])

        query_box = box(pt.x - gap_tolerance, pt.y - gap_tolerance, pt.x + gap_tolerance, pt.y + gap_tolerance)
        candidates = list(line_sindex.query(query_box, predicate='intersects'))

        best_target = None
        best_dist = gap_tolerance

        for other_idx in candidates:
            if other_idx == line_idx:
                continue

            other_line = all_lines[other_idx]
            dist = pt.distance(other_line)

            if dist < best_dist and dist > 0.1:
                nearest_pt = nearest_points(pt, other_line)[1]
                other_coords = list(other_line.coords)
                is_endpoint = (nearest_pt.distance(Point(other_coords[0])) < 1.0 or
                               nearest_pt.distance(Point(other_coords[-1])) < 1.0)

                if not is_endpoint:
                    # 检查方向：我的线应该和目标线大致垂直（T型连接）
                    other_dir = get_line_direction_at_point(other_line, nearest_pt)
                    angle = angle_between_vectors(my_dir, other_dir)

                    # 角度应该接近90度（垂直）才是真正的T型连接
                    # 允许45-90度范围
                    if angle >= 45:
                        # 检查连接线是否会穿过其他线
                        connect_line = LineString([pt, nearest_pt])
                        crosses_other = False
                        for check_idx, check_line in enumerate(all_lines):
                            if check_idx == line_idx or check_idx == other_idx:
                                continue
                            if connect_line.crosses(check_line):
                                crosses_other = True
                                break

                        if not crosses_other:
                            best_dist = dist
                            best_target = (other_idx, nearest_pt)

        if best_target is not None:
            t_connections.append((ep, best_target[0], best_target[1]))

    print(f"    发现 {len(t_connections)} 个T型连接点")

    if len(t_connections) > 0:
        split_points_by_line = {}

        for ep, target_idx, target_pt in t_connections:
            if target_idx not in split_points_by_line:
                split_points_by_line[target_idx] = []
            split_points_by_line[target_idx].append(target_pt)

            line = all_lines[ep["line_idx"]]
            coords = list(line.coords)

            if ep["is_start"]:
                coords[0] = (target_pt.x, target_pt.y)
            else:
                coords[-1] = (target_pt.x, target_pt.y)

            all_lines[ep["line_idx"]] = LineString(coords)

        new_lines = []
        for i, line in enumerate(all_lines):
            if i not in split_points_by_line:
                new_lines.append(line)
                continue

            points = split_points_by_line[i]
            proj_points = []
            for pt in points:
                proj = line.project(pt)
                if 0.5 < proj < line.length - 0.5:
                    proj_points.append(proj)

            if len(proj_points) == 0:
                new_lines.append(line)
                continue

            proj_points.sort()

            current_pos = 0
            for proj in proj_points:
                if proj > current_pos + 0.5:
                    seg = substring(line, current_pos, proj)
                    if seg.length > 0.5:
                        new_lines.append(seg)
                current_pos = proj

            if current_pos < line.length - 0.5:
                seg = substring(line, current_pos, line.length)
                if seg.length > 0.5:
                    new_lines.append(seg)

        all_lines = new_lines
        print(f"    T型连接后：{len(all_lines)} 条")

    # ==================== 4. 端点聚类 ====================
    print(f"    └─ 端点聚类（容差：{snap_tolerance}米）...")

    all_endpoints_coords = []
    for line in all_lines:
        coords = list(line.coords)
        start = (round(coords[0][0], 6), round(coords[0][1], 6))
        end = (round(coords[-1][0], 6), round(coords[-1][1], 6))
        all_endpoints_coords.append(start)
        all_endpoints_coords.append(end)

    unique_endpoints = list(set(all_endpoints_coords))
    n_endpoints = len(unique_endpoints)

    uf = UnionFind(n_endpoints)

    endpoint_points = [Point(ep[0], ep[1]) for ep in unique_endpoints]
    endpoints_gdf = gpd.GeoDataFrame({"idx": range(n_endpoints)}, geometry=endpoint_points, crs=pipes_gdf.crs)
    sindex = endpoints_gdf.sindex

    merge_count = 0
    for i, ep in enumerate(unique_endpoints):
        query_box = box(ep[0] - snap_tolerance, ep[1] - snap_tolerance, ep[0] + snap_tolerance, ep[1] + snap_tolerance)
        candidates = list(sindex.query(query_box, predicate='intersects'))

        for j in candidates:
            if j <= i:
                continue
            other = unique_endpoints[j]
            dist = np.sqrt((ep[0] - other[0]) ** 2 + (ep[1] - other[1]) ** 2)
            if dist <= snap_tolerance and dist > 0.001:
                uf.union(i, j)
                merge_count += 1

    print(f"    合并了 {merge_count} 对端点")

    clusters = {}
    for i in range(n_endpoints):
        root = uf.find(i)
        if root not in clusters:
            clusters[root] = []
        clusters[root].append(unique_endpoints[i])

    endpoint_mapping = {}
    for root, points in clusters.items():
        cx = round(np.mean([p[0] for p in points]), 3)
        cy = round(np.mean([p[1] for p in points]), 3)
        center = (cx, cy)
        for p in points:
            endpoint_mapping[p] = center

    new_lines = []
    for line in all_lines:
        coords = list(line.coords)
        coords = [(round(c[0], 6), round(c[1], 6)) for c in coords]

        old_start = coords[0]
        old_end = coords[-1]

        new_start = endpoint_mapping.get(old_start, old_start)
        new_end = endpoint_mapping.get(old_end, old_end)

        new_coords = [new_start] + list(coords[1:-1]) + [new_end]

        if len(new_coords) >= 2:
            new_line = LineString(new_coords)
            if new_line.length > 0.5:
                new_lines.append(new_line)

    all_lines = new_lines

    # ==================== 5. 删除小环/小三角形 ====================
    print(f"\n  [3/5] 清理冗余...")
    print(f"    ├─ 删除小环/小三角形（面积<{small_loop_area}平方米）...")

    from shapely.ops import polygonize

    # 找出形成小环的线段
    endpoint_degrees = get_endpoint_degrees(all_lines)

    # 方法1：找出自身闭合的小环（起点=终点）
    small_loops_removed = 0
    new_lines = []
    for line in all_lines:
        coords = list(line.coords)
        start = (round(coords[0][0], 3), round(coords[0][1], 3))
        end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

        # 检查是否是闭合环
        if start == end and len(coords) >= 4:
            try:
                poly = Polygon(coords)
                if poly.is_valid and poly.area < small_loop_area:
                    small_loops_removed += 1
                    continue
            except:
                pass

        new_lines.append(line)

    # 方法2：找出由多条短线段形成的小三角形/小多边形
    # 检查度数>=2的端点组成的短边
    endpoint_degrees = get_endpoint_degrees(new_lines)

    # 找出所有短线段（可能是三角形的边）
    short_lines_idx = set()
    for i, line in enumerate(new_lines):
        if line.length < dangle_length:
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))
            # 如果两端都连着其他线（度数>=2），可能是小三角形的边
            if endpoint_degrees.get(start, 0) >= 2 and endpoint_degrees.get(end, 0) >= 2:
                short_lines_idx.add(i)

    # 尝试找出由短线段组成的小三角形
    if len(short_lines_idx) >= 3:
        try:
            short_lines = [new_lines[i] for i in short_lines_idx]
            polygons = list(polygonize(short_lines))

            # 找出小面积多边形
            small_poly_lines = set()
            for poly in polygons:
                if poly.area < small_loop_area:
                    # 标记组成这个多边形的线段
                    for i in short_lines_idx:
                        line = new_lines[i]
                        # 检查这条线是否是多边形的边
                        if poly.exterior.distance(line) < 1.0:
                            small_poly_lines.add(i)

            if len(small_poly_lines) > 0:
                new_lines = [line for i, line in enumerate(new_lines) if i not in small_poly_lines]
                small_loops_removed += len(small_poly_lines)
        except:
            pass

    all_lines = new_lines
    print(f"    删除了 {small_loops_removed} 条形成小环的线段")

    # ==================== 6. 简化去除小角度弯折 ====================
    print(f"    ├─ 简化去除小角度弯折（容差：{simplify_tolerance}米）...")

    simplified_count = 0
    new_lines = []
    for line in all_lines:
        # 使用Douglas-Peucker算法简化
        simplified = line.simplify(simplify_tolerance, preserve_topology=True)
        if simplified.length > 0.5:
            if len(list(simplified.coords)) < len(list(line.coords)):
                simplified_count += 1
            new_lines.append(simplified)

    all_lines = new_lines
    print(f"    简化了 {simplified_count} 条线段")

    # ==================== 7. 删除短悬挂端（保守策略） ====================
    print(f"    └─ 删除短悬挂端（<{dangle_length}米）...")

    # 多轮删除悬挂端（保守策略）
    removed_total = 0
    for round_num in range(5):
        endpoint_degrees = get_endpoint_degrees(all_lines)

        new_lines = []
        removed_this_round = 0

        for line in all_lines:
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

            start_degree = endpoint_degrees.get(start, 0)
            end_degree = endpoint_degrees.get(end, 0)

            # 保守策略：只删除两端都是悬挂端且短的，或一端悬挂且很短的
            is_both_dangle = (start_degree == 1 and end_degree == 1)
            is_one_dangle = (start_degree == 1 or end_degree == 1)

            should_remove = False
            if is_both_dangle and line.length < dangle_length:
                should_remove = True
            elif is_one_dangle and line.length < dangle_length / 2:
                should_remove = True

            if should_remove:
                removed_this_round += 1
                continue

            new_lines.append(line)

        all_lines = new_lines
        removed_total += removed_this_round

        if removed_this_round == 0:
            break

    print(f"    删除了 {removed_total} 条短悬挂端")

    # ==================== 8. 合并连通线段 ====================
    print("\n  [4/5] 合并与连接...")
    print("    ├─ 合并连通线段...")

    lines_before = len(all_lines)
    merged_lines = manual_merge_lines(all_lines, snap_tolerance)
    lines_after = len(merged_lines)

    print(f"    合并前：{lines_before} 条 → 合并后：{lines_after} 条")

    all_lines = merged_lines

    # ==================== 9. 共线段连接（方向一致的断开线段连起来） ====================
    print(f"    ├─ 共线段连接（距离<{collinear_dist}米，角度<{collinear_angle}度）...")

    def get_endpoint_direction(line, is_start):
        """获取端点处的方向向量（指向外部）"""
        coords = list(line.coords)
        if len(coords) < 2:
            return None
        if is_start:
            # 起点方向：从第二个点指向第一个点
            dx = coords[0][0] - coords[1][0]
            dy = coords[0][1] - coords[1][1]
        else:
            # 终点方向：从倒数第二个点指向最后一个点
            dx = coords[-1][0] - coords[-2][0]
            dy = coords[-1][1] - coords[-2][1]
        length = np.sqrt(dx * dx + dy * dy)
        if length < 0.001:
            return None
        return (dx / length, dy / length)

    # 收集所有悬挂端点
    endpoint_degrees = get_endpoint_degrees(all_lines)

    dangle_endpoints = []
    for i, line in enumerate(all_lines):
        coords = list(line.coords)
        start = (round(coords[0][0], 3), round(coords[0][1], 3))
        end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

        if endpoint_degrees.get(start, 0) == 1:
            dangle_endpoints.append({
                "point": Point(coords[0]),
                "coord": start,
                "line_idx": i,
                "is_start": True,
                "direction": get_endpoint_direction(line, True)
            })
        if endpoint_degrees.get(end, 0) == 1:
            dangle_endpoints.append({
                "point": Point(coords[-1]),
                "coord": end,
                "line_idx": i,
                "is_start": False,
                "direction": get_endpoint_direction(line, False)
            })

    # 找共线连接对
    collinear_connections = []
    used_endpoints = set()

    for i, ep1 in enumerate(dangle_endpoints):
        if i in used_endpoints:
            continue

        pt1 = ep1["point"]
        dir1 = ep1["direction"]

        if dir1 is None:
            continue

        best_match = None
        best_score = float('inf')

        for j, ep2 in enumerate(dangle_endpoints):
            if j <= i or j in used_endpoints:
                continue
            if ep2["line_idx"] == ep1["line_idx"]:
                continue

            pt2 = ep2["point"]
            dir2 = ep2["direction"]

            if dir2 is None:
                continue

            # 检查距离
            dist = pt1.distance(pt2)
            if dist > collinear_dist or dist < 0.1:
                continue

            # 检查方向一致性（两个方向应该大致相反，因为都指向外部）
            # 或者方向一致（如果一个线段延伸方向正好指向另一个）
            dot = dir1[0] * dir2[0] + dir1[1] * dir2[1]

            # 检查连接方向
            conn_dx = pt2.x - pt1.x
            conn_dy = pt2.y - pt1.y
            conn_len = np.sqrt(conn_dx * conn_dx + conn_dy * conn_dy)
            if conn_len < 0.001:
                continue
            conn_dir = (conn_dx / conn_len, conn_dy / conn_len)

            # ep1的方向应该指向ep2（即dir1和conn_dir同向）
            dot1 = dir1[0] * conn_dir[0] + dir1[1] * conn_dir[1]
            # ep2的方向应该指向ep1（即dir2和conn_dir反向）
            dot2 = dir2[0] * conn_dir[0] + dir2[1] * conn_dir[1]

            # 两条线应该大致共线延伸
            # dot1应该是正的（dir1指向ep2方向）
            # dot2应该是负的（dir2指向ep1方向，即反向）
            angle1 = np.degrees(np.arccos(max(-1, min(1, dot1))))  # 不取绝对值
            angle2 = np.degrees(np.arccos(max(-1, min(1, -dot2))))  # dot2取反

            if angle1 < collinear_angle and angle2 < collinear_angle:
                # 检查连接线是否会穿过其他线
                connect_line = LineString([pt1, pt2])
                crosses_other = False
                for check_idx, check_line in enumerate(all_lines):
                    if check_idx == ep1["line_idx"] or check_idx == ep2["line_idx"]:
                        continue
                    if connect_line.crosses(check_line):
                        crosses_other = True
                        break

                if not crosses_other:
                    score = dist + angle1 + angle2
                    if score < best_score:
                        best_score = score
                        best_match = j

        if best_match is not None:
            collinear_connections.append((i, best_match))
            used_endpoints.add(i)
            used_endpoints.add(best_match)

    print(f"    发现 {len(collinear_connections)} 对共线连接")

    # 执行连接
    if len(collinear_connections) > 0:
        lines_to_merge = {}  # line_idx -> new_endpoint

        for idx1, idx2 in collinear_connections:
            ep1 = dangle_endpoints[idx1]
            ep2 = dangle_endpoints[idx2]

            # 计算中点作为连接点
            mid_x = (ep1["point"].x + ep2["point"].x) / 2
            mid_y = (ep1["point"].y + ep2["point"].y) / 2
            mid_pt = (mid_x, mid_y)

            # 修改两条线的端点
            for ep in [ep1, ep2]:
                line = all_lines[ep["line_idx"]]
                coords = list(line.coords)

                if ep["is_start"]:
                    coords[0] = mid_pt
                else:
                    coords[-1] = mid_pt

                all_lines[ep["line_idx"]] = LineString(coords)

        # 再次合并
        all_lines = manual_merge_lines(all_lines, snap_tolerance)
        print(f"    共线连接后：{len(all_lines)} 条")

    # ==================== 10. 平行管线合并 ====================
    print(f"    ├─ 平行管线合并（距离<{parallel_dist}米，角度<{parallel_angle}度）...")

    def get_line_main_direction(line):
        """获取线段的主方向（起点到终点）"""
        coords = list(line.coords)
        dx = coords[-1][0] - coords[0][0]
        dy = coords[-1][1] - coords[0][1]
        length = np.sqrt(dx * dx + dy * dy)
        if length < 0.001:
            return None
        return (dx / length, dy / length)

    def lines_are_parallel(line1, line2, angle_threshold, dist_threshold):
        """检查两条线是否平行且接近"""
        dir1 = get_line_main_direction(line1)
        dir2 = get_line_main_direction(line2)
        if dir1 is None or dir2 is None:
            return False

        # 检查方向（平行或反向都算）
        dot = abs(dir1[0] * dir2[0] + dir1[1] * dir2[1])
        angle = np.degrees(np.arccos(max(-1, min(1, dot))))
        if angle > angle_threshold:
            return False

        # 检查距离（用Hausdorff距离的简化版）
        dist = line1.distance(line2)
        if dist > dist_threshold:
            return False

        return True

    # 用Union-Find找平行管线组
    n_lines = len(all_lines)

    uf = UnionFind(n_lines)

    # 建立空间索引
    lines_gdf_temp = gpd.GeoDataFrame({"idx": range(n_lines)}, geometry=all_lines, crs=pipes_gdf.crs)
    line_sindex = lines_gdf_temp.sindex

    parallel_pairs = 0
    for i, line in enumerate(all_lines):
        # 只处理短线段（可能是重复的平行线）
        if line.length > 200:  # 长线段不处理
            continue

        bounds = line.bounds
        query_box = box(
            bounds[0] - parallel_dist, bounds[1] - parallel_dist,
            bounds[2] + parallel_dist, bounds[3] + parallel_dist
        )
        candidates = list(line_sindex.query(query_box, predicate='intersects'))

        for j in candidates:
            if j <= i:
                continue
            other_line = all_lines[j]

            # 检查是否平行且接近
            if lines_are_parallel(line, other_line, parallel_angle, parallel_dist):
                # 检查长度相近（避免把主线和支线合并）
                len_ratio = min(line.length, other_line.length) / max(line.length, other_line.length)
                if len_ratio > 0.3:  # 长度比至少30%
                    uf.union(i, j)
                    parallel_pairs += 1

    # 合并平行管线组
    groups = {}
    for i in range(n_lines):
        root = uf.find(i)
        if root not in groups:
            groups[root] = []
        groups[root].append(i)

    merged_parallel = 0
    new_lines = []
    processed = set()

    for root, indices in groups.items():
        if root in processed:
            continue

        if len(indices) == 1:
            new_lines.append(all_lines[indices[0]])
        else:
            # 多条平行线，保留最长的那条
            lines_in_group = [all_lines[i] for i in indices]
            longest = max(lines_in_group, key=lambda x: x.length)
            new_lines.append(longest)
            merged_parallel += len(indices) - 1

        for idx in indices:
            processed.add(idx)

    all_lines = new_lines
    print(f"    合并了 {merged_parallel} 条平行管线")

    # ==================== 11. 最终清理：删除小环和悬挂端 ====================
    print("    ├─ 二次清理...")

    # 再删一轮小环
    small_loops_removed = 0
    new_lines = []
    for line in all_lines:
        coords = list(line.coords)
        start = (round(coords[0][0], 3), round(coords[0][1], 3))
        end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

        if start == end and len(coords) >= 4:
            try:
                poly = Polygon(coords)
                if poly.is_valid and poly.area < small_loop_area:
                    small_loops_removed += 1
                    continue
            except:
                pass
        new_lines.append(line)
    all_lines = new_lines

    # 多轮删除悬挂端
    total_dangle_removed = 0
    for _ in range(5):
        endpoint_degrees = get_endpoint_degrees(all_lines)
        new_lines = []
        removed = 0
        for line in all_lines:
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

            start_degree = endpoint_degrees.get(start, 0)
            end_degree = endpoint_degrees.get(end, 0)

            is_both_dangle = (start_degree == 1 and end_degree == 1)
            is_one_dangle = (start_degree == 1 or end_degree == 1)

            should_remove = False
            if is_both_dangle and line.length < dangle_length:
                should_remove = True
            elif is_one_dangle and line.length < dangle_length / 3:
                should_remove = True

            if should_remove:
                removed += 1
                continue
            new_lines.append(line)
        all_lines = new_lines
        total_dangle_removed += removed
        if removed == 0:
            break

    print(f"    清理了 {small_loops_removed} 个小环，{total_dangle_removed} 条悬挂端")

    # ==================== 12. 最终共线连接 ====================
    print(f"    └─ 二次共线连接...")

    # 再做一轮共线连接
    endpoint_degrees = get_endpoint_degrees(all_lines)

    dangle_endpoints = []
    for i, line in enumerate(all_lines):
        coords = list(line.coords)
        start = (round(coords[0][0], 3), round(coords[0][1], 3))
        end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

        if endpoint_degrees.get(start, 0) == 1:
            dangle_endpoints.append({
                "point": Point(coords[0]),
                "coord": start,
                "line_idx": i,
                "is_start": True,
                "direction": get_endpoint_direction(line, True)
            })
        if endpoint_degrees.get(end, 0) == 1:
            dangle_endpoints.append({
                "point": Point(coords[-1]),
                "coord": end,
                "line_idx": i,
                "is_start": False,
                "direction": get_endpoint_direction(line, False)
            })

    # 找共线连接对（更激进的距离）
    final_collinear = []
    used_endpoints = set()

    for i, ep1 in enumerate(dangle_endpoints):
        if i in used_endpoints:
            continue

        pt1 = ep1["point"]
        dir1 = ep1["direction"]
        if dir1 is None:
            continue

        best_match = None
        best_score = float('inf')

        for j, ep2 in enumerate(dangle_endpoints):
            if j <= i or j in used_endpoints:
                continue
            if ep2["line_idx"] == ep1["line_idx"]:
                continue

            pt2 = ep2["point"]
            dir2 = ep2["direction"]
            if dir2 is None:
                continue

            dist = pt1.distance(pt2)
            if dist > collinear_dist * 1.5 or dist < 0.1:  # 更激进
                continue

            # 计算连接方向
            conn_dx = pt2.x - pt1.x
            conn_dy = pt2.y - pt1.y
            conn_len = np.sqrt(conn_dx * conn_dx + conn_dy * conn_dy)
            if conn_len < 0.001:
                continue
            conn_dir = (conn_dx / conn_len, conn_dy / conn_len)

            dot1 = dir1[0] * conn_dir[0] + dir1[1] * conn_dir[1]
            dot2 = dir2[0] * conn_dir[0] + dir2[1] * conn_dir[1]

            angle1 = np.degrees(np.arccos(max(-1, min(1, dot1))))
            angle2 = np.degrees(np.arccos(max(-1, min(1, -dot2))))

            if angle1 < collinear_angle * 1.2 and angle2 < collinear_angle * 1.2:
                # 检查不穿过其他线
                connect_line = LineString([pt1, pt2])
                crosses_other = False
                for check_idx, check_line in enumerate(all_lines):
                    if check_idx == ep1["line_idx"] or check_idx == ep2["line_idx"]:
                        continue
                    if connect_line.crosses(check_line):
                        crosses_other = True
                        break

                if not crosses_other:
                    score = dist + angle1 + angle2
                    if score < best_score:
                        best_score = score
                        best_match = j

        if best_match is not None:
            final_collinear.append((i, best_match))
            used_endpoints.add(i)
            used_endpoints.add(best_match)

    print(f"    发现 {len(final_collinear)} 对最终连接")

    if len(final_collinear) > 0:
        for idx1, idx2 in final_collinear:
            ep1 = dangle_endpoints[idx1]
            ep2 = dangle_endpoints[idx2]

            mid_x = (ep1["point"].x + ep2["point"].x) / 2
            mid_y = (ep1["point"].y + ep2["point"].y) / 2
            mid_pt = (mid_x, mid_y)

            for ep in [ep1, ep2]:
                line = all_lines[ep["line_idx"]]
                coords = list(line.coords)

                if ep["is_start"]:
                    coords[0] = mid_pt
                else:
                    coords[-1] = mid_pt

                all_lines[ep["line_idx"]] = LineString(coords)

        all_lines = manual_merge_lines(all_lines, snap_tolerance)
        print(f"    最终连接后：{len(all_lines)} 条")

    # ==================== 13. 删除短线段（毛刺） ====================
    print(f"\n  [5/5] 最终优化...")
    print(f"    ├─ 删除短线段（<{short_line}米）...")

    # 多轮删除
    total_short_removed = 0
    for _ in range(5):
        endpoint_degrees = get_endpoint_degrees(all_lines)
        new_lines = []
        removed = 0

        for line in all_lines:
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

            start_degree = endpoint_degrees.get(start, 0)
            end_degree = endpoint_degrees.get(end, 0)

            # 两端都是悬挂端的短线段
            is_both_dangle = (start_degree == 1 and end_degree == 1)
            # 一端悬挂的短线段
            is_one_dangle = (start_degree == 1 or end_degree == 1)

            should_remove = False
            if is_both_dangle and line.length < short_line:
                should_remove = True
            elif is_one_dangle and line.length < short_line / 2:
                should_remove = True

            if should_remove:
                removed += 1
                continue
            new_lines.append(line)

        all_lines = new_lines
        total_short_removed += removed
        if removed == 0:
            break

    print(f"    删除了 {total_short_removed} 条短线段")

    # ==================== 14. 最终端点合并 ====================
    print(f"    └─ 最终端点合并（距离<{final_snap}米）...")

    # 收集所有端点
    all_endpoints_coords = []
    for line in all_lines:
        coords = list(line.coords)
        start = (round(coords[0][0], 6), round(coords[0][1], 6))
        end = (round(coords[-1][0], 6), round(coords[-1][1], 6))
        all_endpoints_coords.append(start)
        all_endpoints_coords.append(end)

    unique_endpoints = list(set(all_endpoints_coords))
    n_endpoints = len(unique_endpoints)

    uf = UnionFind(n_endpoints)

    # 空间索引
    endpoint_points = [Point(ep[0], ep[1]) for ep in unique_endpoints]
    endpoints_gdf = gpd.GeoDataFrame({"idx": range(n_endpoints)}, geometry=endpoint_points, crs=pipes_gdf.crs)
    sindex = endpoints_gdf.sindex

    final_merge_count = 0
    for i, ep in enumerate(unique_endpoints):
        query_box = box(ep[0] - final_snap, ep[1] - final_snap, ep[0] + final_snap, ep[1] + final_snap)
        candidates = list(sindex.query(query_box, predicate='intersects'))

        for j in candidates:
            if j <= i:
                continue
            other = unique_endpoints[j]
            dist = np.sqrt((ep[0] - other[0]) ** 2 + (ep[1] - other[1]) ** 2)
            if dist <= final_snap and dist > 0.001:
                uf.union(i, j)
                final_merge_count += 1

    print(f"    合并了 {final_merge_count} 对端点")

    # 计算聚类中心
    clusters = {}
    for i in range(n_endpoints):
        root = uf.find(i)
        if root not in clusters:
            clusters[root] = []
        clusters[root].append(unique_endpoints[i])

    endpoint_mapping = {}
    for root, points in clusters.items():
        cx = round(np.mean([p[0] for p in points]), 3)
        cy = round(np.mean([p[1] for p in points]), 3)
        center = (cx, cy)
        for p in points:
            endpoint_mapping[p] = center

    # 修改线段端点
    new_lines = []
    for line in all_lines:
        coords = list(line.coords)
        coords = [(round(c[0], 6), round(c[1], 6)) for c in coords]

        old_start = coords[0]
        old_end = coords[-1]

        new_start = endpoint_mapping.get(old_start, old_start)
        new_end = endpoint_mapping.get(old_end, old_end)

        new_coords = [new_start] + list(coords[1:-1]) + [new_end]

        if len(new_coords) >= 2:
            new_line = LineString(new_coords)
            if new_line.length > 0.5:
                new_lines.append(new_line)

    all_lines = new_lines

    # 最后合并一次
    all_lines = manual_merge_lines(all_lines, final_snap)
    print(f"    最终合并后：{len(all_lines)} 条")

    # 确保2D
    final_lines = []
    for line in all_lines:
        if line and not line.is_empty and line.length > 0.5:
            coords = [(c[0], c[1]) for c in line.coords]
            if len(coords) >= 2:
                final_lines.append(LineString(coords))

    # ==================== 创建输出 ====================
    result_gdf = gpd.GeoDataFrame(
        {"geometry": final_lines},
        crs=pipes_gdf.crs
    )

    result_gdf["pipe_id"] = [f"PIPE_{i + 1:06d}" for i in range(len(result_gdf))]
    result_gdf["length_m"] = result_gdf.geometry.length

    final_count = len(result_gdf)
    final_length = result_gdf["length_m"].sum()

    print(f"\n  📊 预处理结果：")
    print(f"    - 管线数量：{original_count:,} → {final_count:,} 条")
    print(f"    - 总长度：{original_length:,.1f} → {final_length:,.1f} 米")
    print(f"    - 长度变化：{final_length - original_length:+,.1f} 米")
    print(f"  ✅ 步骤0完成")

    return result_gdf


def manual_merge_lines(lines: list, tolerance: float) -> list:
    """
    手动合并线段：基于图论的方法
    把端点相近的线段连接起来
    """
    if len(lines) == 0:
        return lines

    # 建立端点到线段的映射
    endpoint_to_line = {}  # (x,y) -> [(line_idx, is_start), ...]

    def round_coord(c):
        return (round(c[0], 3), round(c[1], 3))

    for i, line in enumerate(lines):
        coords = list(line.coords)
        start = round_coord(coords[0])
        end = round_coord(coords[-1])

        if start not in endpoint_to_line:
            endpoint_to_line[start] = []
        endpoint_to_line[start].append((i, True))

        if end not in endpoint_to_line:
            endpoint_to_line[end] = []
        endpoint_to_line[end].append((i, False))

    # 找出可以合并的线段对（共享端点）
    used = set()
    merged_lines = []

    for i, line in enumerate(lines):
        if i in used:
            continue

        # 从这条线开始，尝试向两端延伸
        current_coords = list(lines[i].coords)
        used.add(i)

        # 向起点方向延伸
        while True:
            start = round_coord(current_coords[0])
            connections = endpoint_to_line.get(start, [])
            extended = False

            for (other_idx, other_is_start) in connections:
                if other_idx in used:
                    continue

                other_line = lines[other_idx]
                other_coords = list(other_line.coords)

                if other_is_start:
                    # 对方的起点连到我的起点，需要反转对方
                    other_coords = other_coords[::-1]
                # else: 对方的终点连到我的起点，直接连接

                # 合并：other_coords[:-1] + current_coords
                current_coords = list(other_coords[:-1]) + current_coords
                used.add(other_idx)
                extended = True
                break

            if not extended:
                break

        # 向终点方向延伸
        while True:
            end = round_coord(current_coords[-1])
            connections = endpoint_to_line.get(end, [])
            extended = False

            for (other_idx, other_is_start) in connections:
                if other_idx in used:
                    continue

                other_line = lines[other_idx]
                other_coords = list(other_line.coords)

                if not other_is_start:
                    # 对方的终点连到我的终点，需要反转对方
                    other_coords = other_coords[::-1]
                # else: 对方的起点连到我的终点，直接连接

                # 合并：current_coords + other_coords[1:]
                current_coords = current_coords + list(other_coords[1:])
                used.add(other_idx)
                extended = True
                break

            if not extended:
                break

        if len(current_coords) >= 2:
            merged_lines.append(LineString(current_coords))

    return merged_lines


def split_pipelines(pipes_gdf: gpd.GeoDataFrame, angle_threshold=DEFAULT_ANGLE_THRESHOLD):
    """
    拆分管道（按真正的交点和端点）

    逻辑：
    1. 先把所有管线合并成连通的网络（忽略原始分段）
    2. 收集所有端点，合并邻近点
    3. 根据度数判断：度数=1是端点，度数>=3是交叉点，度数=2要看角度
    4. 过滤掉弯折点（度数=2但方向相近）
    5. 只在真正的节点处拆分

    参数:
        pipes_gdf: 管线GeoDataFrame
        angle_threshold: 弯折点角度阈值（度）

    返回：(split_pipes_gdf, pipe_nodes_gdf)
    """
    print("\n" + "=" * 80)
    print("步骤7：拆分管道（按真正交点和端点）")
    print("=" * 80)

    PIPE_MERGE_TOLERANCE = 2.0
    BEND_ANGLE_THRESHOLD = angle_threshold  # 使用传入的参数

    # 统计原始长度
    original_total_length = 0
    all_lines = []

    for idx, row in pipes_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue

        if isinstance(geom, MultiLineString):
            for line in geom.geoms:
                if isinstance(line, LineString) and line.length >= 0.01:
                    all_lines.append(line)
                    original_total_length += line.length
        elif isinstance(geom, LineString) and geom.length >= 0.01:
            all_lines.append(geom)
            original_total_length += geom.length

    print(f"  原始管线总长度：{original_total_length:,.1f} 米")
    print(f"  原始线段数：{len(all_lines)} 条")

    if len(all_lines) == 0:
        print("  ⚠️ 没有有效管线")
        return pipes_gdf.copy(), gpd.GeoDataFrame()

    # ==================== 1. 合并管线网络 ====================
    print("  正在合并管线网络...")

    try:
        merged = linemerge(all_lines)
        if isinstance(merged, LineString):
            merged_lines = [merged]
        elif isinstance(merged, MultiLineString):
            merged_lines = list(merged.geoms)
        else:
            merged_lines = all_lines
    except:
        merged_lines = all_lines

    print(f"    合并后线段数：{len(merged_lines)} 条")

    # ==================== 2. 收集端点 ====================
    print("  正在收集端点...")

    def get_direction_at_point(line, at_start):
        """获取线在端点处的方向向量"""
        coords = list(line.coords)
        if len(coords) < 2:
            return None
        if at_start:
            dx = coords[1][0] - coords[0][0]
            dy = coords[1][1] - coords[0][1]
        else:
            dx = coords[-1][0] - coords[-2][0]
            dy = coords[-1][1] - coords[-2][1]
        length = np.sqrt(dx * dx + dy * dy)
        if length < 1e-6:
            return None
        return (dx / length, dy / length)

    point_connections = {}

    for line_idx, line in enumerate(merged_lines):
        if not isinstance(line, LineString) or line.length < 0.01:
            continue

        coords = list(line.coords)
        if len(coords) < 2:
            continue

        # 起点
        start_coord = (round(coords[0][0], 3), round(coords[0][1], 3))
        start_dir = get_direction_at_point(line, at_start=True)
        if start_coord not in point_connections:
            point_connections[start_coord] = []
        point_connections[start_coord].append({
            "line_idx": line_idx,
            "is_start": True,
            "direction": start_dir,
            "point": Point(coords[0])
        })

        # 终点
        end_coord = (round(coords[-1][0], 3), round(coords[-1][1], 3))
        end_dir = get_direction_at_point(line, at_start=False)
        if end_coord not in point_connections:
            point_connections[end_coord] = []
        point_connections[end_coord].append({
            "line_idx": line_idx,
            "is_start": False,
            "direction": end_dir,
            "point": Point(coords[-1])
        })

    print(f"    端点数：{len(point_connections)} 个")

    # ==================== 3. Union-Find合并邻近点 ====================
    print(f"  正在合并邻近点（容差：{PIPE_MERGE_TOLERANCE}米）...")

    point_list = list(point_connections.keys())
    n_points = len(point_list)

    if n_points == 0:
        print("  ⚠️ 没有找到端点")
        return pipes_gdf.copy(), gpd.GeoDataFrame()

    uf = UnionFind(n_points)

    points_gdf_temp = gpd.GeoDataFrame(
        {"idx": range(n_points)},
        geometry=[Point(p) for p in point_list],
        crs=pipes_gdf.crs
    )
    point_sindex = points_gdf_temp.sindex

    for i in range(n_points):
        pt = point_list[i]
        query_box = box(
            pt[0] - PIPE_MERGE_TOLERANCE,
            pt[1] - PIPE_MERGE_TOLERANCE,
            pt[0] + PIPE_MERGE_TOLERANCE,
            pt[1] + PIPE_MERGE_TOLERANCE
        )
        candidates = list(point_sindex.query(query_box, predicate='intersects'))
        for j in candidates:
            if j <= i:
                continue
            pt2 = point_list[j]
            dist = np.sqrt((pt[0] - pt2[0]) ** 2 + (pt[1] - pt2[1]) ** 2)
            if dist <= PIPE_MERGE_TOLERANCE:
                uf.union(i, j)

    # 合并点信息
    merged_points = {}
    for i in range(n_points):
        root = uf.find(i)
        if root not in merged_points:
            merged_points[root] = {"connections": [], "coords": []}
        merged_points[root]["connections"].extend(point_connections[point_list[i]])
        merged_points[root]["coords"].append(point_list[i])

    print(f"    合并后点数：{len(merged_points)} 个")

    # ==================== 4. 判断节点类型，过滤弯折点 ====================
    print("  正在判断节点类型...")

    pipe_nodes = []
    node_id_counter = 1
    filtered_bend_count = 0

    for root, data in merged_points.items():
        connections = data["connections"]
        coords = data["coords"]
        degree = len(connections)

        # 计算中心点
        center_x = np.mean([c[0] for c in coords])
        center_y = np.mean([c[1] for c in coords])
        center_point = Point(center_x, center_y)

        # 判断节点类型
        if degree == 1:
            # 端点，保留
            node_type = "端点"
        elif degree == 2:
            # 度数=2，检查是否为弯折点
            dir1 = connections[0]["direction"]
            dir2 = connections[1]["direction"]

            # 如果两个方向相近，是弯折点，过滤掉
            if is_same_direction(dir1, dir2):
                filtered_bend_count += 1
                continue
            else:
                # 方向变化大，是真正的拐点
                node_type = "拐点"
        else:
            # 度数>=3，是交叉点
            node_type = "交叉点"

        pipe_nodes.append({
            "geometry": center_point,
            "node_id": f"PIPE_NODE_{node_id_counter:06d}",
            "node_type": node_type,
            "degree": degree
        })
        node_id_counter += 1

    if not pipe_nodes:
        print("  ⚠️ 没有提取到管线节点")
        pipe_nodes_gdf = gpd.GeoDataFrame(
            columns=["geometry", "node_id", "node_type", "degree"],
            crs=pipes_gdf.crs,
            geometry="geometry"
        )
    else:
        pipe_nodes_gdf = gpd.GeoDataFrame(pipe_nodes, crs=pipes_gdf.crs, geometry="geometry")

    if len(pipe_nodes_gdf) > 0:
        endpoint_count = len(pipe_nodes_gdf[pipe_nodes_gdf["node_type"] == "端点"])
        intersection_count = len(pipe_nodes_gdf[pipe_nodes_gdf["node_type"] == "交叉点"])
        corner_count = len(pipe_nodes_gdf[pipe_nodes_gdf["node_type"] == "拐点"])

        print(f"    有效节点数：{len(pipe_nodes_gdf)} 个")
        print(f"    - 端点：{endpoint_count} 个")
        print(f"    - 交叉点：{intersection_count} 个")
        print(f"    - 拐点：{corner_count} 个")
        print(f"    - 过滤弯折点：{filtered_bend_count} 个")

    # ==================== 5. 在节点处拆分管道 ====================
    print("  正在拆分管道...")

    split_pipes = []
    segment_id_counter = 1

    for line_idx, line in enumerate(merged_lines):
        if not isinstance(line, LineString) or line.length < 0.01:
            continue

        line_bbox = line.bounds

        # 找这条线上的节点
        candidate_nodes = pipe_nodes_gdf.cx[
            line_bbox[0] - PIPE_MERGE_TOLERANCE * 2:line_bbox[2] + PIPE_MERGE_TOLERANCE * 2,
            line_bbox[1] - PIPE_MERGE_TOLERANCE * 2:line_bbox[3] + PIPE_MERGE_TOLERANCE * 2
        ].copy()

        if len(candidate_nodes) == 0:
            # 没有节点，保留整条线
            split_pipes.append({
                "geometry": line,
                "pipe_segment_id": f"PIPE_SEG_{segment_id_counter:06d}",
                "original_pipe_id": f"MERGED_{line_idx}",
                "segment_length_m": line.length
            })
            segment_id_counter += 1
            continue

        # 计算节点到线的距离和投影距离
        nodes_on_line = []
        for _, node_row in candidate_nodes.iterrows():
            dist = node_row.geometry.distance(line)
            if dist < PIPE_MERGE_TOLERANCE * 2:
                proj_dist = line.project(node_row.geometry)
                nodes_on_line.append(proj_dist)

        if len(nodes_on_line) == 0:
            split_pipes.append({
                "geometry": line,
                "pipe_segment_id": f"PIPE_SEG_{segment_id_counter:06d}",
                "original_pipe_id": f"MERGED_{line_idx}",
                "segment_length_m": line.length
            })
            segment_id_counter += 1
            continue

        # 构建分割点（包含起点和终点）
        split_distances = [0.0]
        nodes_on_line.sort()
        for d in nodes_on_line:
            if d > split_distances[-1] + 0.5 and d < line.length - 0.5:
                split_distances.append(d)
        split_distances.append(line.length)

        # 拆分
        for i in range(len(split_distances) - 1):
            start_dist = split_distances[i]
            end_dist = split_distances[i + 1]

            if end_dist - start_dist < 0.5:
                continue

            try:
                segment_geom = substring(line, start_dist, end_dist)
            except:
                start_point = line.interpolate(start_dist)
                end_point = line.interpolate(end_dist)
                segment_geom = LineString([start_point, end_point])

            if segment_geom is None or segment_geom.is_empty or segment_geom.length < 0.5:
                continue

            split_pipes.append({
                "geometry": segment_geom,
                "pipe_segment_id": f"PIPE_SEG_{segment_id_counter:06d}",
                "original_pipe_id": f"MERGED_{line_idx}",
                "segment_length_m": segment_geom.length
            })
            segment_id_counter += 1

    if not split_pipes:
        print("  ⚠️ 没有拆分出管线段")
        split_pipes_gdf = gpd.GeoDataFrame(
            columns=["geometry", "pipe_segment_id", "original_pipe_id", "segment_length_m"],
            crs=pipes_gdf.crs,
            geometry="geometry"
        )
    else:
        split_pipes_gdf = gpd.GeoDataFrame(split_pipes, crs=pipes_gdf.crs, geometry="geometry")

    # ==================== 6. 合并短线段 ====================
    MIN_SEGMENT_LENGTH = 5.0  # 短于5米的线段尝试合并

    short_count = len(split_pipes_gdf[split_pipes_gdf["segment_length_m"] < MIN_SEGMENT_LENGTH])
    if short_count > 0:
        print(f"    短线段（<{MIN_SEGMENT_LENGTH}米）：{short_count} 条（已保留）")

    # 计算拆分后总长度
    split_total_length = split_pipes_gdf["segment_length_m"].sum() if len(split_pipes_gdf) > 0 else 0
    length_ratio = split_total_length / original_total_length * 100 if original_total_length > 0 else 0

    print(f"\n  📊 管道拆分统计：")
    print(f"    - 原管道数：{len(pipes_gdf):,} 条")
    print(f"    - 合并后：{len(merged_lines):,} 条")
    print(f"    - 拆分后：{len(split_pipes_gdf):,} 段")
    print(f"    - 原始总长度：{original_total_length:,.1f} 米")
    print(f"    - 拆分后总长度：{split_total_length:,.1f} 米")
    print(f"    - 长度保留率：{length_ratio:.2f}%")
    print(f"  ✅ 步骤7完成")

    return split_pipes_gdf, pipe_nodes_gdf


def match_pipelines_to_road_segments(
        pipes_gdf: gpd.GeoDataFrame,
        split_roads_gdf: gpd.GeoDataFrame,
        parallel_threshold=DEFAULT_PARALLEL_THRESHOLD,
        max_match_distance=DEFAULT_MAX_MATCH_DISTANCE,
        search_buffer=DEFAULT_SEARCH_BUFFER,
        confidence_distance_high=DEFAULT_CONFIDENCE_DISTANCE_HIGH,
        confidence_angle_high=DEFAULT_CONFIDENCE_ANGLE_HIGH,
        manual_check_distance_threshold=DEFAULT_MANUAL_CHECK_DISTANCE_THRESHOLD,
        manual_check_angle_threshold=DEFAULT_MANUAL_CHECK_ANGLE_THRESHOLD
) -> gpd.GeoDataFrame:
    """
    管线段匹配道路段（平行优先）

    核心逻辑：
    1. 计算管线段与每条候选道路的夹角
    2. 筛选出平行的道路（夹角<30度）
    3. 在平行的道路里选最近的
    4. 没有平行的才退回选最近的
    """
    print("\n" + "=" * 80)
    print("步骤8：管线段匹配道路段（平行优先）")
    print("=" * 80)
    print(f"  📋 平行阈值：夹角<{parallel_threshold}度")
    print(f"  📋 逻辑：先筛平行 → 再选最近")

    # 过滤无效管线几何
    valid_mask = pipes_gdf.geometry.is_valid & ~pipes_gdf.geometry.is_empty
    invalid_count = len(valid_mask) - sum(valid_mask)
    if invalid_count > 0:
        print(f"  ⚠️ 过滤 {invalid_count} 条无效几何的管线")
        pipes_gdf = pipes_gdf[valid_mask].copy()
        pipes_gdf = pipes_gdf.reset_index(drop=True)

    road_sindex = split_roads_gdf.sindex
    matched_pipelines = []

    # 统计
    sindex_match_count = 0
    global_search_count = 0
    far_distance_count = 0
    parallel_chosen_count = 0  # 因平行而选择非最近道路
    named_chosen_count = 0  # 因有名而选择非最近道路

    print(f"\n  正在匹配（共 {len(pipes_gdf):,} 条管线）...")

    skipped_invalid = 0
    for idx, row in pipes_gdf.iterrows():
        if idx % 500 == 0 and idx > 0:
            print(f"    进度：{idx:,}/{len(pipes_gdf):,}")

        pipe_geom = row.geometry

        # 检查几何有效性
        if pipe_geom is None or pipe_geom.is_empty:
            skipped_invalid += 1
            continue

        # 检查坐标是否有效
        try:
            bounds = pipe_geom.bounds
            if any(not np.isfinite(b) for b in bounds):
                skipped_invalid += 1
                continue
        except:
            skipped_invalid += 1
            continue

        # 获取管线ID（支持拆分后的管道段）
        pipe_segment_id = row.get('pipe_segment_id')
        original_pipe_id = row.get('original_pipe_id')

        if pipe_segment_id:
            # 拆分后的管道段
            pipe_id = pipe_segment_id
        else:
            # 原始管道
            pipe_id = row.get('id') or row.get('ID') or row.get('pipe_id')
            if pipe_id is None or str(pipe_id).strip() == '':
                pipe_id = f"PIPE_{idx:06d}"
            else:
                pipe_id = str(pipe_id)

        # 计算管线主方向
        pipe_dir = get_longest_segment_direction(pipe_geom)

        # 找候选道路
        pipe_buffer = pipe_geom.buffer(search_buffer)
        candidate_road_idx = list(road_sindex.query(pipe_buffer, predicate='intersects'))

        if candidate_road_idx:
            candidate_roads = split_roads_gdf.iloc[candidate_road_idx].copy()
            sindex_match_count += 1
        else:
            distances = split_roads_gdf.geometry.distance(pipe_geom)
            nearest_indices = distances.nsmallest(10).index.tolist()
            candidate_roads = split_roads_gdf.loc[nearest_indices].copy()
            global_search_count += 1

        # 计算每条道路与管线的夹角
        def calc_angle(road_geom):
            road_dir = get_line_direction_vector(road_geom)
            if pipe_dir is None or road_dir is None:
                return 90
            # 点积算夹角
            dot = abs(pipe_dir[0] * road_dir[0] + pipe_dir[1] * road_dir[1])
            dot = min(1, dot)
            angle = np.arccos(dot) * 180 / np.pi
            return angle

        candidate_roads["angle_to_pipe"] = candidate_roads.geometry.apply(calc_angle)

        # 计算距离
        candidate_roads["distance_to_pipe"] = candidate_roads.geometry.distance(pipe_geom)

        # 判断是否有名道路
        def is_named_road(name):
            if pd.isna(name) or str(name).strip() == "" or "无名道路" in str(name):
                return 0
            return 1

        candidate_roads["is_named"] = candidate_roads["original_road_name"].apply(is_named_road)

        # ============ 核心选择逻辑 ============
        # 第一步：只看平行的（夹角<30度）
        parallel_roads = candidate_roads[candidate_roads["angle_to_pipe"] < parallel_threshold].copy()

        if len(parallel_roads) > 0:
            # 有平行道路，在里面选最近的（有名优先）
            parallel_roads = parallel_roads.sort_values(
                by=["distance_to_pipe", "is_named"],
                ascending=[True, False]
            )
            best_road = parallel_roads.iloc[0]
            parallel_chosen_count += 1
        else:
            # 没有平行道路，选最近的
            candidate_roads_sorted = candidate_roads.sort_values("distance_to_pipe")
            best_road = candidate_roads_sorted.iloc[0]

        nearest_road = candidate_roads.sort_values("distance_to_pipe").iloc[0]

        # 统计
        if best_road["road_segment_id"] != nearest_road["road_segment_id"]:
            if best_road["is_named"] > is_named_road(nearest_road["original_road_name"]):
                named_chosen_count += 1

        final_distance = best_road["distance_to_pipe"]
        final_angle = best_road["angle_to_pipe"]
        if final_distance > max_match_distance:
            far_distance_count += 1

        # 计算管线长度
        if isinstance(pipe_geom, MultiLineString):
            pipe_length = sum(line.length for line in pipe_geom.geoms)
        else:
            pipe_length = pipe_geom.length

        # 判断是否需要人工确认（只标记极端情况）
        need_manual = "否"
        manual_reason = ""
        if DEFAULT_MANUAL_CHECK_VERY_FAR:
            reasons = []
            # 只有距离非常远才标记（可能匹配错误）
            if final_distance > manual_check_distance_threshold:
                reasons.append(f"距离远({final_distance:.0f}m)")
            # 只有角度接近垂直才标记（可能不是沿路敷设）
            if final_angle > manual_check_angle_threshold:
                reasons.append(f"近乎垂直({final_angle:.0f}°)")
            if reasons:
                need_manual = "是"
                manual_reason = ";".join(reasons)

        # 计算置信度等级（高/低）
        if final_distance <= confidence_distance_high and final_angle <= confidence_angle_high:
            confidence_level = "高"
        else:
            confidence_level = "低"

        matched_data = {
            "geometry": pipe_geom,
            "pipe_id": pipe_id,
            "pipe_length_m": pipe_length,
            "matched_road_segment_id": best_road["road_segment_id"],
            "matched_original_road_name": best_road["original_road_name"],
            "matched_road_segment_name": best_road["segment_name"],
            "distance_to_road_m": final_distance,
            "angle_to_road_deg": final_angle,
            "matched_start_node_id": best_road["start_node_id"],
            "matched_end_node_id": best_road["end_node_id"],
            "matched_start_node_name": best_road["start_node_name"],
            "matched_end_node_name": best_road["end_node_name"],
            "matched_start_poi": best_road.get("start_poi", ""),
            "matched_end_poi": best_road.get("end_poi", ""),
            "matched_start_poi_called": best_road.get("start_poi_called", "否"),
            "matched_end_poi_called": best_road.get("end_poi_called", "否"),
            "confidence_level": confidence_level,
            "need_manual_check": need_manual,
            "manual_check_reason": manual_reason
        }

        matched_pipelines.append(matched_data)

    # 检查是否有匹配结果
    if not matched_pipelines:
        print("  ⚠️ 没有成功匹配的管线")
        # 返回空的GeoDataFrame但保持正确的结构
        return gpd.GeoDataFrame(
            columns=[
                "geometry", "pipe_id", "pipe_length_m",
                "matched_road_segment_id", "matched_original_road_name",
                "matched_road_segment_name", "matched_start_node_id",
                "matched_start_node_name", "matched_end_node_id",
                "matched_end_node_name", "distance_to_road_m",
                "angle_to_road_deg", "confidence_level",
                "need_manual_check", "manual_check_reason"
            ],
            crs=pipes_gdf.crs,
            geometry="geometry"
        )

    matched_pipes_gdf = gpd.GeoDataFrame(matched_pipelines, crs=pipes_gdf.crs, geometry="geometry")

    print(f"\n  📊 匹配统计：")
    print(f"    - 总管线数：{len(pipes_gdf):,} 条")
    if skipped_invalid > 0:
        print(f"    - 跳过无效几何：{skipped_invalid:,} 条")
    print(f"    - 成功匹配：{len(matched_pipelines):,} 条")
    print(f"    - 空间索引匹配：{sindex_match_count:,} 条")
    print(f"    - 全局搜索匹配：{global_search_count:,} 条")
    print(f"    - 因平行优先改变匹配：{parallel_chosen_count:,} 条")
    print(f"    - 因有名优先改变匹配：{named_chosen_count:,} 条")
    if far_distance_count > 0:
        print(f"    - 距离>{max_match_distance}米：{far_distance_count:,} 条")

    # 置信度统计
    high_conf = sum(1 for p in matched_pipelines if p.get("confidence_level") == "高")
    low_conf = len(matched_pipelines) - high_conf
    print(f"    - 置信度统计：高={high_conf:,} 条，低={low_conf:,} 条")

    print(f"  ✅ 步骤8完成")

    return matched_pipes_gdf


def generate_risk_units_by_pipe_road(
        matched_pipes_gdf: gpd.GeoDataFrame,
        confidence_distance_high=DEFAULT_CONFIDENCE_DISTANCE_HIGH,
        confidence_angle_high=DEFAULT_CONFIDENCE_ANGLE_HIGH
) -> gpd.GeoDataFrame:
    """
    生成风险评估单元
    逻辑：匹配到同一路段的所有管线 → 合并为一个风险单元
    """
    print("\n" + "=" * 80)
    print("步骤9：生成风险评估单元")
    print("=" * 80)

    # 定义几何验证函数
    def is_geom_valid(geom):
        """检查几何是否有效（无NaN、无穷大）"""
        if geom is None or geom.is_empty:
            return False
        try:
            bounds = geom.bounds
            if any(b is None or not np.isfinite(b) for b in bounds):
                return False
            return True
        except:
            return False

    # 过滤无效几何
    valid_mask = matched_pipes_gdf['geometry'].apply(is_geom_valid)
    invalid_count = len(valid_mask) - sum(valid_mask)
    if invalid_count > 0:
        print(f"  ⚠️ 过滤 {invalid_count} 条无效几何的管线")
        matched_pipes_gdf = matched_pipes_gdf[valid_mask].copy()

    # 按道路段分组（同一道路段的所有管线合并）
    group_key = ["matched_road_segment_id"]
    grouped = matched_pipes_gdf.groupby(group_key)
    risk_units = []
    risk_unit_id_counter = 1
    skipped_count = 0

    print(f"  正在生成风险单元（共 {len(grouped)} 个分组）...")
    for road_segment_id, group in grouped:
        try:
            # 再次过滤组内无效几何
            valid_geoms = [g for g in group["geometry"] if is_geom_valid(g)]
            if not valid_geoms:
                skipped_count += 1
                continue

            merged_geom = unary_union(valid_geoms)

            # 尝试修复几何
            if not merged_geom.is_valid:
                merged_geom = make_valid(merged_geom)

            # 检查合并后的几何是否有效
            if not is_geom_valid(merged_geom):
                skipped_count += 1
                continue

            total_pipe_count = len(group)
            total_pipe_length = group["pipe_length_m"].sum()
            avg_distance_to_road = group["distance_to_road_m"].mean()
            max_distance_to_road = group["distance_to_road_m"].max()
            avg_angle_to_road = group["angle_to_road_deg"].mean() if "angle_to_road_deg" in group.columns else 0

            road_name = group["matched_original_road_name"].iloc[0]
            road_segment_name = group["matched_road_segment_name"].iloc[0]

            # 获取POI信息
            start_poi = group["matched_start_poi"].iloc[0] if "matched_start_poi" in group.columns else ""
            end_poi = group["matched_end_poi"].iloc[0] if "matched_end_poi" in group.columns else ""
            start_poi_called = group["matched_start_poi_called"].iloc[
                0] if "matched_start_poi_called" in group.columns else "否"
            end_poi_called = group["matched_end_poi_called"].iloc[
                0] if "matched_end_poi_called" in group.columns else "否"

            # 判断是否有POI信息
            has_poi = "是" if (start_poi != "" or end_poi != "") else "否"

            # 管线ID列表
            pipe_ids = ";".join(group["pipe_id"].unique().tolist())

            # 聚合人工标注信息（只标记真正需要人工的情况）
            need_manual_check = "否"
            manual_check_reasons = []

            # 情况1：从匹配管线继承极端情况（距离非常远或角度接近垂直）
            if "need_manual_check" in group.columns:
                manual_checks = group["need_manual_check"].tolist()
                if "是" in manual_checks:
                    if "manual_check_reason" in group.columns:
                        reasons = group[group["need_manual_check"] == "是"]["manual_check_reason"].tolist()
                        # 只保留极端情况
                        for r in reasons:
                            if r and ("距离远" in r or "近乎垂直" in r):
                                manual_check_reasons.append(r)

            # 情况2：完全无法命名（两端都是无名道路且POI全部失败）
            # 检查路段名称是否完全由无名道路组成
            is_fully_unnamed = False
            if has_poi == "否":
                # 检查起点和终点名称
                start_name = group["matched_start_node_name"].iloc[
                    0] if "matched_start_node_name" in group.columns else ""
                end_name = group["matched_end_node_name"].iloc[0] if "matched_end_node_name" in group.columns else ""

                # 如果两端都包含"无名道路"或都是数字编号格式
                unnamed_pattern = re.compile(r'无名道路|^(交叉口|端点|拐点)\d{4}$')
                start_unnamed = bool(unnamed_pattern.search(str(start_name))) if start_name else True
                end_unnamed = bool(unnamed_pattern.search(str(end_name))) if end_name else True

                if start_unnamed and end_unnamed:
                    is_fully_unnamed = True
                    manual_check_reasons.append("完全无法命名(两端均无名)")

            # 只有有原因才标记
            if manual_check_reasons:
                need_manual_check = "是"

            manual_reason_str = ";".join(set(manual_check_reasons))[:200]

            # 计算风险单元置信度（基于管线置信度）
            if "confidence_level" in group.columns:
                high_count = (group["confidence_level"] == "高").sum()
                total_count = len(group)
                # 如果超过一半管线是高置信度，则风险单元为高置信度
                unit_confidence = "高" if high_count > total_count / 2 else "低"
            else:
                # 基于距离和角度判断
                unit_confidence = "高" if avg_distance_to_road <= confidence_distance_high and avg_angle_to_road <= confidence_angle_high else "低"

            # 风险单元命名：路段名称
            risk_unit_name = f"{road_segment_name}_风险单元"

            risk_units.append({
                "geometry": merged_geom,
                "risk_unit_id": f"RISK_UNIT_{risk_unit_id_counter:06d}",
                "risk_unit_name": risk_unit_name,
                "matched_road_segment_id": road_segment_id,
                "matched_road_name": road_name,
                "matched_road_segment_name": road_segment_name,
                "start_poi": start_poi,
                "end_poi": end_poi,
                "has_poi": has_poi,
                "start_poi_called": start_poi_called,
                "end_poi_called": end_poi_called,
                "total_pipe_count": total_pipe_count,
                "total_pipe_length_m": total_pipe_length,
                "avg_distance_to_road_m": avg_distance_to_road,
                "max_distance_to_road_m": max_distance_to_road,
                "avg_angle_to_road_deg": avg_angle_to_road,
                "pipe_ids": pipe_ids[:500] if len(pipe_ids) > 500 else pipe_ids,
                "confidence_level": unit_confidence,
                "need_manual_check": need_manual_check,
                "manual_check_reason": manual_reason_str
            })
            risk_unit_id_counter += 1
        except Exception as e:
            skipped_count += 1
            continue

    # 检查是否有风险单元
    if not risk_units:
        print("  ⚠️ 没有生成风险单元")
        # 返回空的GeoDataFrame但保持正确的结构
        return gpd.GeoDataFrame(
            columns=[
                "geometry", "risk_unit_id", "risk_unit_name",
                "matched_road_segment_id", "matched_road_name",
                "matched_road_segment_name", "start_poi", "end_poi",
                "has_poi", "start_poi_called", "end_poi_called",
                "total_pipe_count", "total_pipe_length_m",
                "avg_distance_to_road_m", "max_distance_to_road_m",
                "avg_angle_to_road_deg", "pipe_ids", "confidence_level",
                "need_manual_check", "manual_check_reason"
            ],
            crs=matched_pipes_gdf.crs,
            geometry="geometry"
        )

    risk_units_gdf = gpd.GeoDataFrame(risk_units, crs=matched_pipes_gdf.crs, geometry="geometry")

    print(f"\n  📊 风险单元统计：")
    print(f"    - 风险单元总数：{len(risk_units_gdf):,} 个")
    if skipped_count > 0:
        print(f"    - 跳过无效分组：{skipped_count} 个")
    if len(risk_units_gdf) > 0:
        print(f"    - 平均每个单元管线数：{risk_units_gdf['total_pipe_count'].mean():.1f} 条")
        print(f"    - 平均管线长度：{risk_units_gdf['total_pipe_length_m'].mean():.1f} 米")
        # 置信度统计
        if "confidence_level" in risk_units_gdf.columns:
            high_conf = (risk_units_gdf["confidence_level"] == "高").sum()
            low_conf = len(risk_units_gdf) - high_conf
            print(f"    - 置信度统计：高={high_conf:,} 个，低={low_conf:,} 个")

    # 显示示例
    if len(risk_units_gdf) > 0:
        print(f"\n  📋 风险单元命名示例（前3条）：")
        for i, row in risk_units_gdf.head(3).iterrows():
            print(f"    {i + 1}. {row['risk_unit_name'][:80]}")

    print(f"  ✅ 步骤9完成")

    return risk_units_gdf


def generate_visualization_html(output_path, roads_gdf=None, pipes_gdf=None,
                                matched_pipes_gdf=None, risk_units_gdf=None,
                                nodes_gdf=None):
    """
    生成可视化HTML界面
    用Leaflet.js在浏览器中展示结果，方便快速迭代查看
    """
    import json

    print("\n" + "=" * 80)
    print("生成可视化界面")
    print("=" * 80)

    # 准备图层数据
    layers_data = {}
    center_lat, center_lon = 25.5, 103.8  # 默认中心（曲靖附近）

    def gdf_to_geojson(gdf, max_features=2000, simplify_tolerance=0.0001):
        """将GeoDataFrame转为GeoJSON字符串"""
        if gdf is None or len(gdf) == 0:
            return None

        # 转换到WGS84
        gdf_wgs84 = gdf.to_crs("EPSG:4326")

        # 限制数量
        if len(gdf_wgs84) > max_features:
            gdf_wgs84 = gdf_wgs84.head(max_features)

        # 简化几何（加快渲染）
        if simplify_tolerance > 0:
            gdf_wgs84 = gdf_wgs84.copy()
            gdf_wgs84["geometry"] = gdf_wgs84["geometry"].simplify(simplify_tolerance)

        # 过滤掉无效几何
        gdf_wgs84 = gdf_wgs84[gdf_wgs84.geometry.notna() & ~gdf_wgs84.geometry.is_empty]

        if len(gdf_wgs84) == 0:
            return None

        # 转为GeoJSON
        features = []
        for idx, row in gdf_wgs84.iterrows():
            try:
                geom = row.geometry
                if geom is None or geom.is_empty:
                    continue

                # 构建属性（只保留简单类型）
                props = {}
                for col in gdf_wgs84.columns:
                    if col == "geometry":
                        continue
                    val = row[col]
                    if pd.isna(val):
                        props[col] = ""
                    elif isinstance(val, (int, float, str, bool)):
                        props[col] = val
                    else:
                        props[col] = str(val)

                feature = {
                    "type": "Feature",
                    "geometry": json.loads(gpd.GeoSeries([geom]).to_json())["features"][0]["geometry"],
                    "properties": props
                }
                features.append(feature)
            except:
                continue

        if len(features) == 0:
            return None

        return json.dumps({"type": "FeatureCollection", "features": features})

    # 转换各图层
    try:
        if roads_gdf is not None and len(roads_gdf) > 0:
            roads_json = gdf_to_geojson(roads_gdf, max_features=3000)
            if roads_json:
                layers_data["roads"] = roads_json
                # 获取中心点
                bounds = roads_gdf.to_crs("EPSG:4326").total_bounds
                center_lon = (bounds[0] + bounds[2]) / 2
                center_lat = (bounds[1] + bounds[3]) / 2
            print(f"  ✓ 道路图层：{len(roads_gdf):,} 条")
    except Exception as e:
        print(f"  ✗ 道路图层转换失败：{e}")

    try:
        if pipes_gdf is not None and len(pipes_gdf) > 0:
            pipes_json = gdf_to_geojson(pipes_gdf, max_features=5000)
            if pipes_json:
                layers_data["pipes"] = pipes_json
            print(f"  ✓ 管线图层：{len(pipes_gdf):,} 条")
    except Exception as e:
        print(f"  ✗ 管线图层转换失败：{e}")

    try:
        if matched_pipes_gdf is not None and len(matched_pipes_gdf) > 0:
            matched_json = gdf_to_geojson(matched_pipes_gdf, max_features=5000)
            if matched_json:
                layers_data["matched"] = matched_json
            print(f"  ✓ 匹配结果图层：{len(matched_pipes_gdf):,} 条")
    except Exception as e:
        print(f"  ✗ 匹配结果图层转换失败：{e}")

    try:
        if risk_units_gdf is not None and len(risk_units_gdf) > 0:
            risk_json = gdf_to_geojson(risk_units_gdf, max_features=2000)
            if risk_json:
                layers_data["risk_units"] = risk_json
            print(f"  ✓ 风险单元图层：{len(risk_units_gdf):,} 个")
    except Exception as e:
        print(f"  ✗ 风险单元图层转换失败：{e}")

    try:
        if nodes_gdf is not None and len(nodes_gdf) > 0:
            nodes_json = gdf_to_geojson(nodes_gdf, max_features=1000, simplify_tolerance=0)
            if nodes_json:
                layers_data["nodes"] = nodes_json
            print(f"  ✓ 节点图层：{len(nodes_gdf):,} 个")
    except Exception as e:
        print(f"  ✗ 节点图层转换失败：{e}")

    # 生成HTML
    html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>管线风险单元可视化</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", sans-serif; }}
        #map {{ width: 100%; height: 100vh; }}
        .info-panel {{
            position: absolute; top: 10px; right: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 380px;
            max-height: 90vh; overflow-y: auto;
        }}
        .info-panel h3 {{ margin-bottom: 10px; color: #333; }}
        .stats {{ font-size: 13px; color: #666; margin-bottom: 15px; }}
        .stats div {{ margin: 3px 0; }}
        .legend {{ margin-top: 15px; }}
        .legend-item {{ display: flex; align-items: center; margin: 5px 0; font-size: 12px; }}
        .legend-color {{ width: 20px; height: 4px; margin-right: 8px; }}
        .legend-circle {{ width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; }}
        .filter-section {{ margin-top: 15px; padding-top: 15px; border-top: 1px solid #eee; }}
        .filter-section label {{ display: block; margin: 5px 0; font-size: 13px; cursor: pointer; }}
        .detail-panel {{
            position: absolute; top: 10px; left: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 420px;
            max-height: 80vh; overflow-y: auto; display: none;
        }}
        .detail-panel h4 {{ margin-bottom: 10px; color: #333; display: flex; justify-content: space-between; align-items: center; }}
        .detail-panel .close-btn {{ cursor: pointer; font-size: 18px; color: #999; }}
        .detail-panel .close-btn:hover {{ color: #333; }}
        .detail-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        .detail-table td {{ padding: 6px 8px; border-bottom: 1px solid #eee; }}
        .detail-table td:first-child {{ font-weight: bold; color: #666; white-space: nowrap; width: 100px; }}
        .detail-table tr:hover {{ background: #f9f9f9; }}
        .confidence-high {{ color: #27ae60; font-weight: bold; }}
        .confidence-low {{ color: #e74c3c; font-weight: bold; }}
        .poi-info {{ color: #3498db; }}
        .section-title {{ background: #f5f5f5; font-weight: bold; color: #333; }}
        .hint {{ font-size: 11px; color: #999; margin-top: 10px; padding-top: 10px; border-top: 1px solid #eee; }}
        .popup-content {{ font-size: 12px; max-width: 280px; }}
        .popup-content table {{ width: 100%; border-collapse: collapse; }}
        .popup-content td {{ padding: 3px 5px; border-bottom: 1px solid #eee; }}
        .popup-content td:first-child {{ font-weight: bold; color: #666; white-space: nowrap; }}
    </style>
</head>
<body>
    <div id="map"></div>
    <div class="info-panel">
        <h3>🗺️ 管线风险单元可视化</h3>
        <div class="stats" id="stats"></div>
        <div class="filter-section">
            <strong>图层控制</strong>
            <label><input type="checkbox" id="layer-roads" checked> 🛣️ 道路</label>
            <label><input type="checkbox" id="layer-pipes"> 🔵 预处理后管线</label>
            <label><input type="checkbox" id="layer-matched"> 🟢 匹配结果（高置信度）</label>
            <label><input type="checkbox" id="layer-matched-low"> 🟡 匹配结果（低置信度）</label>
            <label><input type="checkbox" id="layer-risk" checked> 🟣 风险单元</label>
            <label><input type="checkbox" id="layer-nodes"> 📍 节点</label>
        </div>
        <div class="legend">
            <strong>图例</strong>
            <div class="legend-item"><div class="legend-color" style="background:#888"></div>道路</div>
            <div class="legend-item"><div class="legend-color" style="background:#3498db"></div>预处理后管线</div>
            <div class="legend-item"><div class="legend-color" style="background:#27ae60"></div>匹配（高置信度）</div>
            <div class="legend-item"><div class="legend-color" style="background:#f39c12"></div>匹配（低置信度）</div>
            <div class="legend-item"><div class="legend-color" style="background:#9b59b6; height:8px"></div>风险单元（高置信）</div>
            <div class="legend-item"><div class="legend-color" style="background:#c0392b; height:8px"></div>风险单元（低置信）</div>
            <div class="legend-item"><div class="legend-color" style="background:#00ff00; height:10px"></div>🔆 选中高亮</div>
        </div>
        <div class="hint">💡 点击风险单元查看详情，同时高亮显示对应道路</div>
    </div>
    <div class="detail-panel" id="detailPanel">
        <h4><span>📋 风险单元详情</span><span class="close-btn" onclick="closeDetailPanel()">✕</span></h4>
        <div id="detailContent"></div>
    </div>
    <script>
        var PI = 3.1415926535897932384626;
        var a = 6378245.0;
        var ee = 0.00669342162296594323;
        function outOfChina(lng, lat) {{ return (lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271); }}
        function transformLat(x, y) {{ var ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x)); ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0; ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0; ret += (160.0 * Math.sin(y / 12.0 * PI) + 320 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0; return ret; }}
        function transformLng(x, y) {{ var ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x)); ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0; ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0; ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0; return ret; }}
        function wgs84ToGcj02(lng, lat) {{ if (outOfChina(lng, lat)) return [lng, lat]; var dLat = transformLat(lng - 105.0, lat - 35.0); var dLng = transformLng(lng - 105.0, lat - 35.0); var radLat = lat / 180.0 * PI; var magic = Math.sin(radLat); magic = 1 - ee * magic * magic; var sqrtMagic = Math.sqrt(magic); dLat = (dLat * 180.0) / ((a * (1 - ee)) / (magic * sqrtMagic) * PI); dLng = (dLng * 180.0) / (a / sqrtMagic * Math.cos(radLat) * PI); return [lng + dLng, lat + dLat]; }}
        function convertGeoJSON(geojson) {{ if (!geojson || !geojson.features) return geojson; geojson.features.forEach(function(feature) {{ if (feature.geometry) {{ convertGeometry(feature.geometry); }} }}); return geojson; }}
        function convertGeometry(geom) {{ if (geom.type === 'Point') {{ var converted = wgs84ToGcj02(geom.coordinates[0], geom.coordinates[1]); geom.coordinates = converted; }} else if (geom.type === 'LineString') {{ geom.coordinates = geom.coordinates.map(function(coord) {{ return wgs84ToGcj02(coord[0], coord[1]); }}); }} else if (geom.type === 'MultiLineString' || geom.type === 'Polygon') {{ geom.coordinates = geom.coordinates.map(function(ring) {{ return ring.map(function(coord) {{ return wgs84ToGcj02(coord[0], coord[1]); }}); }}); }} else if (geom.type === 'MultiPolygon') {{ geom.coordinates = geom.coordinates.map(function(polygon) {{ return polygon.map(function(ring) {{ return ring.map(function(coord) {{ return wgs84ToGcj02(coord[0], coord[1]); }}); }}); }}); }} }}
        var centerConverted = wgs84ToGcj02({center_lon}, {center_lat});
        var map = L.map('map').setView([centerConverted[1], centerConverted[0]], 14);
        L.tileLayer('https://webrd0{{s}}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={{x}}&y={{y}}&z={{z}}', {{ subdomains: ['1', '2', '3', '4'], attribution: '© 高德地图' }}).addTo(map);
        var layersData = {json.dumps(layers_data)};
        var layers = {{}};
        var stats = {{}};
        var selectedLayer = null;
        var highlightedRoad = null;
        var roadsById = {{}};
        function closeDetailPanel() {{ document.getElementById('detailPanel').style.display = 'none'; clearSelection(); }}
        function clearSelection() {{ if (selectedLayer) {{ if (selectedLayer._originalStyle) {{ selectedLayer.setStyle(selectedLayer._originalStyle); }} selectedLayer = null; }} if (highlightedRoad) {{ highlightedRoad.setStyle({{ color: '#888', weight: 2, opacity: 0.7 }}); highlightedRoad = null; }} }}
        function createRiskUnitDetail(props) {{ var html = '<table class="detail-table">'; html += '<tr class="section-title"><td colspan="2">📍 基本信息</td></tr>'; html += '<tr><td>单元ID</td><td>' + (props.risk_unit_id || '-') + '</td></tr>'; html += '<tr><td>单元名称</td><td>' + (props.risk_unit_name || '-') + '</td></tr>'; html += '<tr class="section-title"><td colspan="2">🛣️ 匹配道路</td></tr>'; html += '<tr><td>道路名称</td><td><strong>' + (props.matched_road_name || '-') + '</strong></td></tr>'; html += '<tr><td>路段ID</td><td>' + (props.matched_road_segment_id || '-') + '</td></tr>'; html += '<tr><td>路段描述</td><td>' + (props.matched_road_segment_name || '-') + '</td></tr>'; html += '<tr class="section-title"><td colspan="2">📌 位置信息（POI）</td></tr>'; var hasPoi = props.has_poi === '是'; html += '<tr><td>起点POI</td><td class="poi-info">' + (props.start_poi || '无') + '</td></tr>'; html += '<tr><td>终点POI</td><td class="poi-info">' + (props.end_poi || '无') + '</td></tr>'; html += '<tr><td>POI状态</td><td>' + (hasPoi ? '<span class="confidence-high">✓ 已获取</span>' : '<span class="confidence-low">✗ 未获取</span>') + '</td></tr>'; html += '<tr class="section-title"><td colspan="2">📊 管线统计</td></tr>'; html += '<tr><td>管线数量</td><td>' + (props.total_pipe_count || 0) + ' 条</td></tr>'; html += '<tr><td>管线总长</td><td>' + (props.total_pipe_length_m ? props.total_pipe_length_m.toFixed(1) : 0) + ' 米</td></tr>'; html += '<tr class="section-title"><td colspan="2">📈 匹配质量</td></tr>'; var confLevel = props.confidence_level; html += '<tr><td>置信度</td><td>' + (confLevel === '高' ? '<span class="confidence-high">高</span>' : '<span class="confidence-low">低</span>') + '</td></tr>'; html += '<tr><td>平均距离</td><td>' + (props.avg_distance_to_road_m ? props.avg_distance_to_road_m.toFixed(1) : '-') + ' 米</td></tr>'; html += '<tr><td>最大距离</td><td>' + (props.max_distance_to_road_m ? props.max_distance_to_road_m.toFixed(1) : '-') + ' 米</td></tr>'; html += '<tr><td>平均夹角</td><td>' + (props.avg_angle_to_road_deg ? props.avg_angle_to_road_deg.toFixed(1) : '-') + '°</td></tr>'; html += '</table>'; return html; }}
        function onRiskUnitClick(e) {{ var layer = e.target; var props = layer.feature.properties; clearSelection(); layer._originalStyle = {{ color: props.confidence_level === '高' ? '#9b59b6' : '#c0392b', weight: 5, opacity: 0.8 }}; layer.setStyle({{ color: '#00ff00', weight: 8, opacity: 1 }}); selectedLayer = layer; var roadSegmentId = props.matched_road_segment_id; if (roadSegmentId && roadsById[roadSegmentId]) {{ highlightedRoad = roadsById[roadSegmentId]; highlightedRoad.setStyle({{ color: '#00ff00', weight: 6, opacity: 1 }}); highlightedRoad.bringToFront(); }} document.getElementById('detailContent').innerHTML = createRiskUnitDetail(props); document.getElementById('detailPanel').style.display = 'block'; layer.bringToFront(); }}
        function createSimplePopup(props, type) {{ var html = '<div class="popup-content"><table>'; var fieldMap = {{ 'roads': {{'road_segment_id': '路段ID', 'segment_name': '路段名称', 'original_road_name': '道路名称'}}, 'pipes': {{'pipe_id': '管线ID', 'length_m': '长度(米)'}}, 'matched': {{'pipe_id': '管线ID', 'matched_road_segment_name': '匹配路段', 'distance_to_road_m': '距离(米)', 'angle_to_road_deg': '夹角(度)', 'confidence_level': '置信度'}}, 'nodes': {{'node_id': '节点ID', 'node_name': '节点名称', 'node_type': '类型', 'poi_name': 'POI名称'}} }}; var fields = fieldMap[type] || {{}}; for (var key in fields) {{ if (props[key] !== undefined && props[key] !== '' && props[key] !== null) {{ var val = props[key]; if (key === 'confidence_level') {{ val = val === '高' ? '<span class="confidence-high">高</span>' : '<span class="confidence-low">低</span>'; }} else if (typeof val === 'number') {{ val = val.toFixed(1); }} html += '<tr><td>' + fields[key] + '</td><td>' + val + '</td></tr>'; }} }} html += '</table></div>'; return html; }}
        if (layersData.roads) {{ var roadsData = convertGeoJSON(JSON.parse(layersData.roads)); stats.roads = roadsData.features.length; layers.roads = L.geoJSON(roadsData, {{ style: {{ color: '#888', weight: 2, opacity: 0.7 }}, onEachFeature: function(f, l) {{ if (f.properties.road_segment_id) {{ roadsById[f.properties.road_segment_id] = l; }} l.bindPopup(createSimplePopup(f.properties, 'roads')); }} }}); layers.roads.addTo(map); }}
        if (layersData.pipes) {{ var pipesData = convertGeoJSON(JSON.parse(layersData.pipes)); stats.pipes = pipesData.features.length; layers.pipes = L.geoJSON(pipesData, {{ style: {{ color: '#3498db', weight: 3, opacity: 0.8 }}, onEachFeature: function(f, l) {{ l.bindPopup(createSimplePopup(f.properties, 'pipes')); }} }}); }}
        if (layersData.matched) {{ var matchedData = convertGeoJSON(JSON.parse(layersData.matched)); var highConf = {{ type: 'FeatureCollection', features: [] }}; var lowConf = {{ type: 'FeatureCollection', features: [] }}; matchedData.features.forEach(function(f) {{ if (f.properties.confidence_level === '高') {{ highConf.features.push(f); }} else {{ lowConf.features.push(f); }} }}); stats.matched_high = highConf.features.length; stats.matched_low = lowConf.features.length; layers.matched = L.geoJSON(highConf, {{ style: {{ color: '#27ae60', weight: 3, opacity: 0.9 }}, onEachFeature: function(f, l) {{ l.bindPopup(createSimplePopup(f.properties, 'matched')); }} }}); layers.matched_low = L.geoJSON(lowConf, {{ style: {{ color: '#f39c12', weight: 3, opacity: 0.9 }}, onEachFeature: function(f, l) {{ l.bindPopup(createSimplePopup(f.properties, 'matched')); }} }}); }}
        if (layersData.risk_units) {{ var riskData = convertGeoJSON(JSON.parse(layersData.risk_units)); stats.risk_units = riskData.features.length; stats.risk_high = 0; stats.risk_low = 0; riskData.features.forEach(function(f) {{ if (f.properties.confidence_level === '高') stats.risk_high++; else stats.risk_low++; }}); layers.risk = L.geoJSON(riskData, {{ style: function(f) {{ var color = f.properties.confidence_level === '高' ? '#9b59b6' : '#c0392b'; return {{ color: color, weight: 5, opacity: 0.8 }}; }}, onEachFeature: function(f, l) {{ l.on('click', onRiskUnitClick); l.on('mouseover', function(e) {{ if (l !== selectedLayer) {{ l.setStyle({{ weight: 7, opacity: 1 }}); }} }}); l.on('mouseout', function(e) {{ if (l !== selectedLayer) {{ var color = f.properties.confidence_level === '高' ? '#9b59b6' : '#c0392b'; l.setStyle({{ color: color, weight: 5, opacity: 0.8 }}); }} }}); }} }}); layers.risk.addTo(map); }}
        if (layersData.nodes) {{ var nodesData = convertGeoJSON(JSON.parse(layersData.nodes)); stats.nodes = nodesData.features.length; layers.nodes = L.geoJSON(nodesData, {{ pointToLayer: function(f, latlng) {{ return L.circleMarker(latlng, {{ radius: 5, fillColor: '#e74c3c', color: '#fff', weight: 1, opacity: 1, fillOpacity: 0.8 }}); }}, onEachFeature: function(f, l) {{ l.bindPopup(createSimplePopup(f.properties, 'nodes')); }} }}); }}
        var statsHtml = ''; if (stats.roads) statsHtml += '<div>🛣️ 道路段：' + stats.roads + ' 条</div>'; if (stats.pipes) statsHtml += '<div>🔵 管线：' + stats.pipes + ' 条</div>'; if (stats.matched_high !== undefined) statsHtml += '<div>🟢 匹配（高置信）：' + stats.matched_high + ' 条</div>'; if (stats.matched_low !== undefined) statsHtml += '<div>🟡 匹配（低置信）：' + stats.matched_low + ' 条</div>'; if (stats.risk_units) {{ statsHtml += '<div>🟣 风险单元：' + stats.risk_units + ' 个</div>'; statsHtml += '<div style="padding-left:20px;font-size:11px;">高置信：' + stats.risk_high + ' / 低置信：' + stats.risk_low + '</div>'; }} if (stats.nodes) statsHtml += '<div>📍 节点：' + stats.nodes + ' 个</div>'; document.getElementById('stats').innerHTML = statsHtml;
        document.getElementById('layer-roads').onchange = function() {{ if (this.checked && layers.roads) map.addLayer(layers.roads); else if (layers.roads) map.removeLayer(layers.roads); }};
        document.getElementById('layer-pipes').onchange = function() {{ if (this.checked && layers.pipes) map.addLayer(layers.pipes); else if (layers.pipes) map.removeLayer(layers.pipes); }};
        document.getElementById('layer-matched').onchange = function() {{ if (this.checked && layers.matched) map.addLayer(layers.matched); else if (layers.matched) map.removeLayer(layers.matched); }};
        document.getElementById('layer-matched-low').onchange = function() {{ if (this.checked && layers.matched_low) map.addLayer(layers.matched_low); else if (layers.matched_low) map.removeLayer(layers.matched_low); }};
        document.getElementById('layer-risk').onchange = function() {{ if (this.checked && layers.risk) map.addLayer(layers.risk); else if (layers.risk) map.removeLayer(layers.risk); }};
        document.getElementById('layer-nodes').onchange = function() {{ if (this.checked && layers.nodes) map.addLayer(layers.nodes); else if (layers.nodes) map.removeLayer(layers.nodes); }};
        map.on('click', function(e) {{ if (!e.originalEvent.target.closest('.leaflet-interactive')) {{ closeDetailPanel(); }} }});
        var allLayers = []; if (layers.roads) allLayers.push(layers.roads); if (layers.risk) allLayers.push(layers.risk); if (allLayers.length > 0) {{ var group = L.featureGroup(allLayers); map.fitBounds(group.getBounds().pad(0.1)); }}
    </script>
</body>
</html>'''

    # 写入文件
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"\n  ✅ 可视化文件已生成：{output_path}")
    print(f"  💡 双击打开即可在浏览器中查看结果")

    return True


def main(
        roads_gdf=None,
        pipes_gdf=None,
        output_dir=None,
        # 管线预处理参数
        snap_tolerance=DEFAULT_SNAP_TOLERANCE,
        gap_tolerance=DEFAULT_GAP_TOLERANCE,
        dangle_length=DEFAULT_DANGLE_LENGTH,
        small_loop_area=DEFAULT_SMALL_LOOP_AREA,
        simplify_tolerance=DEFAULT_SIMPLIFY_TOLERANCE,
        collinear_dist=DEFAULT_COLLINEAR_DIST,
        collinear_angle=DEFAULT_COLLINEAR_ANGLE,
        parallel_dist=DEFAULT_PARALLEL_DIST,
        parallel_angle=DEFAULT_PARALLEL_ANGLE,
        short_line=DEFAULT_SHORT_LINE,
        final_snap=DEFAULT_FINAL_SNAP,
        # 采样参数
        pipeline_sample_interval=DEFAULT_PIPELINE_SAMPLE_INTERVAL,
        pipeline_buffer_dist=DEFAULT_PIPELINE_BUFFER_DIST,
        road_sample_interval=DEFAULT_ROAD_SAMPLE_INTERVAL,
        min_road_sample_interval=DEFAULT_MIN_ROAD_SAMPLE_INTERVAL,
        # 节点参数
        node_merge_tolerance=DEFAULT_NODE_MERGE_TOLERANCE,
        angle_threshold=DEFAULT_ANGLE_THRESHOLD,
        # 匹配参数
        parallel_threshold=DEFAULT_PARALLEL_THRESHOLD,
        max_match_distance=DEFAULT_MAX_MATCH_DISTANCE,
        search_buffer=DEFAULT_SEARCH_BUFFER,
        # POI参数
        use_poi_naming=DEFAULT_USE_POI_NAMING,
        amap_api_key=DEFAULT_AMAP_API_KEY,
        poi_search_radii=None,
        max_poi_calls=DEFAULT_MAX_POI_CALLS,
        # 人工确认参数
        manual_check_distance_threshold=DEFAULT_MANUAL_CHECK_DISTANCE_THRESHOLD,
        manual_check_angle_threshold=DEFAULT_MANUAL_CHECK_ANGLE_THRESHOLD
):
    """
    主函数

    参数:
        roads_gdf: 道路GeoDataFrame (如果为None，从INPUT_ROAD_SHP读取)
        pipes_gdf: 管线GeoDataFrame (如果为None，从INPUT_PIPELINE_SHP读取)
        output_dir: 输出目录 (如果为None，使用OUTPUT_DIR)
        其他: 各种处理参数

    返回:
        dict: 包含所有结果的字典
    """
    # 设置默认值
    if poi_search_radii is None:
        poi_search_radii = DEFAULT_POI_SEARCH_RADII

    if output_dir is None:
        output_dir = Path(OUTPUT_DIR)
    else:
        output_dir = Path(output_dir)

    print("=" * 80)
    print("风险评估单元划分工具（含管线预处理+道路分割优化版）")
    print("=" * 80)

    print("\n📋 管线预处理参数：")
    print(f"  - 端点捕捉容差：{snap_tolerance} 米（邻近端点会合并）")
    print(f"  - 间隙填补容差：{gap_tolerance} 米")

    print("\n📋 道路分割参数：")
    print(f"  - 管线采样间隔：{pipeline_sample_interval} 米")
    print(f"  - 管线缓冲距离：{pipeline_buffer_dist} 米")
    print(f"  - 道路采样间隔：{road_sample_interval} 米")

    print("\n📋 核心匹配参数：")
    print(f"  - 节点合并容差：{node_merge_tolerance} 米")
    print(f"  - 弯折点判断角度：{angle_threshold} 度")
    print(f"  - 平行阈值：{parallel_threshold} 度（夹角小于此值才算平行）")
    print(f"  - 匹配逻辑：先筛平行 → 再选最近")

    print(f"\n📋 高德API配置：")
    print(f"  - 启用POI命名：{use_poi_naming}")
    print(f"  - POI搜索半径：{poi_search_radii} 米（最大200m）")
    print(f"  - 最大调用次数：{max_poi_calls} 次")
    print(f"  - API Key：{amap_api_key[:8] if amap_api_key else 'None'}...（已隐藏）")

    output_dir.mkdir(exist_ok=True)

    try:
        # 加载数据（如果没有传入）
        if roads_gdf is None:
            roads_gdf = load_data(INPUT_ROAD_SHP)
        if pipes_gdf is None:
            pipes_gdf = load_data(INPUT_PIPELINE_SHP)

        # 转换坐标系
        print("\n" + "=" * 80)
        print("转换为投影坐标系")
        print("=" * 80)
        roads_proj_gdf = roads_gdf.to_crs(PROJECTED_CRS)
        pipes_proj_gdf = pipes_gdf.to_crs(PROJECTED_CRS)
        print(f"  ✅ 坐标系转换完成")

        # ==================== 核心流程 ====================
        # 步骤0: 管线数据预处理（清洗）
        preprocessed_pipes_gdf = preprocess_pipelines(
            pipes_proj_gdf,
            snap_tolerance=snap_tolerance,
            gap_tolerance=gap_tolerance,
            dangle_length=dangle_length,
            small_loop_area=small_loop_area,
            simplify_tolerance=simplify_tolerance,
            collinear_dist=collinear_dist,
            collinear_angle=collinear_angle,
            parallel_dist=parallel_dist,
            parallel_angle=parallel_angle,
            short_line=short_line,
            final_snap=final_snap
        )

        # 步骤1: 管线采样
        pipe_samples_gdf = sample_pipelines(
            preprocessed_pipes_gdf,
            sample_interval=pipeline_sample_interval
        )

        # 步骤2: 筛选管线附近的道路
        related_roads_gdf = filter_roads_near_pipelines(
            roads_proj_gdf,
            pipe_samples_gdf,
            buffer_dist=pipeline_buffer_dist
        )

        # 步骤3: 在道路交叉点处打断道路
        broken_roads_gdf = break_roads_at_intersections(related_roads_gdf)

        # 步骤4: 提取道路节点
        nodes_gdf = extract_road_nodes(
            broken_roads_gdf,
            node_merge_tolerance=node_merge_tolerance,
            angle_threshold=angle_threshold
        )

        # 步骤5: 道路采样
        road_samples_gdf = sample_roads(
            related_roads_gdf,
            road_sample_interval=road_sample_interval,
            min_road_sample_interval=min_road_sample_interval
        )

        # 步骤6: 创建道路段
        split_roads_gdf = create_road_segments(
            broken_roads_gdf,
            nodes_gdf,
            node_merge_tolerance=node_merge_tolerance
        )

        # 步骤7: 拆分管道（按管线交点和端点）
        split_pipes_gdf, pipe_nodes_gdf = split_pipelines(
            preprocessed_pipes_gdf,
            angle_threshold=angle_threshold
        )

        # 步骤8: 匹配管线段和道路段（平行优先）
        matched_pipes_gdf = match_pipelines_to_road_segments(
            split_pipes_gdf,
            split_roads_gdf,
            parallel_threshold=parallel_threshold,
            max_match_distance=max_match_distance,
            search_buffer=search_buffer,
            confidence_distance_high=DEFAULT_CONFIDENCE_DISTANCE_HIGH,
            confidence_angle_high=DEFAULT_CONFIDENCE_ANGLE_HIGH,
            manual_check_distance_threshold=manual_check_distance_threshold,
            manual_check_angle_threshold=manual_check_angle_threshold
        )

        # 步骤8.5: 收集管线相关的节点ID，只对这些节点调用POI
        print("\n" + "=" * 80)
        print("步骤8.5：识别管线相关节点")
        print("=" * 80)

        # 从匹配结果中提取所有涉及的节点ID
        pipeline_related_node_ids = set()
        pipeline_related_node_ids.update(matched_pipes_gdf["matched_start_node_id"].unique())
        pipeline_related_node_ids.update(matched_pipes_gdf["matched_end_node_id"].unique())

        print(f"  - 管线相关的节点数：{len(pipeline_related_node_ids):,} 个")
        print(f"  - 总节点数：{len(nodes_gdf):,} 个")
        print(f"  - 过滤比例：{(1 - len(pipeline_related_node_ids) / len(nodes_gdf)) * 100:.1f}% 的节点被跳过")

        # 只对管线相关节点调用POI（传入道路段用于补偿采样）
        nodes_gdf = enhance_nodes_with_poi(
            nodes_gdf,
            target_node_ids=pipeline_related_node_ids,
            split_roads_gdf=split_roads_gdf,
            use_poi_naming=use_poi_naming,
            amap_api_key=amap_api_key,
            max_poi_calls=max_poi_calls,
            poi_search_radii=poi_search_radii
        )

        # 步骤8.6: 更新道路段和匹配结果的名称
        print("\n" + "=" * 80)
        print("步骤8.6：更新名称（含POI）")
        print("=" * 80)

        # 构建节点ID到新名称的映射
        node_name_map = dict(zip(nodes_gdf["node_id"], nodes_gdf["node_name"]))
        node_poi_map = dict(zip(nodes_gdf["node_id"], nodes_gdf["poi_name"]))
        node_poi_called_map = dict(zip(nodes_gdf["node_id"], nodes_gdf["poi_called"]))

        # 更新道路段的节点名称
        split_roads_gdf["start_node_name"] = split_roads_gdf["start_node_id"].map(node_name_map)
        split_roads_gdf["end_node_name"] = split_roads_gdf["end_node_id"].map(node_name_map)
        split_roads_gdf["start_poi"] = split_roads_gdf["start_node_id"].map(node_poi_map).fillna("")
        split_roads_gdf["end_poi"] = split_roads_gdf["end_node_id"].map(node_poi_map).fillna("")
        split_roads_gdf["start_poi_called"] = split_roads_gdf["start_node_id"].map(node_poi_called_map).fillna("否")
        split_roads_gdf["end_poi_called"] = split_roads_gdf["end_node_id"].map(node_poi_called_map).fillna("否")

        split_roads_gdf["segment_name"] = split_roads_gdf.apply(
            lambda r: f"{r['start_node_name']}到{r['end_node_name']}", axis=1
        )
        print(f"  ✅ 道路段名称已更新")

        # 更新匹配结果的名称
        matched_pipes_gdf["matched_start_node_name"] = matched_pipes_gdf["matched_start_node_id"].map(node_name_map)
        matched_pipes_gdf["matched_end_node_name"] = matched_pipes_gdf["matched_end_node_id"].map(node_name_map)
        matched_pipes_gdf["matched_start_poi"] = matched_pipes_gdf["matched_start_node_id"].map(node_poi_map).fillna("")
        matched_pipes_gdf["matched_end_poi"] = matched_pipes_gdf["matched_end_node_id"].map(node_poi_map).fillna("")
        matched_pipes_gdf["matched_start_poi_called"] = matched_pipes_gdf["matched_start_node_id"].map(
            node_poi_called_map).fillna("否")
        matched_pipes_gdf["matched_end_poi_called"] = matched_pipes_gdf["matched_end_node_id"].map(
            node_poi_called_map).fillna("否")

        matched_pipes_gdf["matched_road_segment_name"] = matched_pipes_gdf.apply(
            lambda r: f"{r['matched_start_node_name']}到{r['matched_end_node_name']}", axis=1
        )
        print(f"  ✅ 匹配结果名称已更新")

        # 步骤9: 生成风险单元
        risk_units_gdf = generate_risk_units_by_pipe_road(
            matched_pipes_gdf,
            confidence_distance_high=DEFAULT_CONFIDENCE_DISTANCE_HIGH,
            confidence_angle_high=DEFAULT_CONFIDENCE_ANGLE_HIGH
        )

        # 转回经纬度
        print("\n" + "=" * 80)
        print("保存结果")
        print("=" * 80)
        nodes_gdf = nodes_gdf.to_crs("EPSG:4326")
        split_roads_gdf = split_roads_gdf.to_crs("EPSG:4326")
        pipes_proj_gdf = pipes_proj_gdf.to_crs("EPSG:4326")  # 原始管道
        preprocessed_pipes_gdf = preprocessed_pipes_gdf.to_crs("EPSG:4326")  # 预处理后管道
        split_pipes_gdf = split_pipes_gdf.to_crs("EPSG:4326")  # 拆分后管道
        matched_pipes_gdf = matched_pipes_gdf.to_crs("EPSG:4326")
        risk_units_gdf = risk_units_gdf.to_crs("EPSG:4326")
        pipe_samples_gdf = pipe_samples_gdf.to_crs("EPSG:4326")  # 管线采样点
        road_samples_gdf = road_samples_gdf.to_crs("EPSG:4326")  # 道路采样点
        related_roads_gdf = related_roads_gdf.to_crs("EPSG:4326")  # 相关道路
        broken_roads_gdf = broken_roads_gdf.to_crs("EPSG:4326")  # 打断后道路

        if len(risk_units_gdf) > 0:
            risk_units_gdf["center_lon"] = risk_units_gdf.geometry.centroid.x
            risk_units_gdf["center_lat"] = risk_units_gdf.geometry.centroid.y

        # 保存SHP
        nodes_gdf.to_file(output_dir / OUTPUT_ROAD_NODES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_ROAD_NODES}")

        split_roads_gdf.to_file(output_dir / OUTPUT_SPLIT_ROADS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_SPLIT_ROADS}")

        # 保存管线采样点
        pipe_samples_gdf.to_file(output_dir / OUTPUT_PIPELINE_SAMPLES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_PIPELINE_SAMPLES}")

        # 保存相关道路
        related_roads_gdf.to_file(output_dir / OUTPUT_RELATED_ROADS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_RELATED_ROADS}")

        # 保存打断后道路
        broken_roads_gdf.to_file(output_dir / OUTPUT_BROKEN_ROADS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_BROKEN_ROADS}")

        # 保存道路采样点
        road_samples_gdf.to_file(output_dir / OUTPUT_ROAD_SAMPLES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_ROAD_SAMPLES}")

        # 保存原始管线
        pipes_proj_gdf.to_file(output_dir / OUTPUT_ORIGINAL_PIPES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_ORIGINAL_PIPES}")

        # 保存预处理后的管线
        preprocessed_pipes_gdf.to_file(output_dir / OUTPUT_PREPROCESSED_PIPES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_PREPROCESSED_PIPES}")

        # 保存拆分后的管线段
        split_pipes_gdf.to_file(output_dir / OUTPUT_SPLIT_PIPES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_SPLIT_PIPES}")

        # 保存管线节点（交点和端点）
        if len(pipe_nodes_gdf) > 0:
            pipe_nodes_gdf = pipe_nodes_gdf.to_crs("EPSG:4326")
            pipe_nodes_gdf.to_file(output_dir / OUTPUT_PIPE_NODES, encoding='utf-8')
            print(f"  ✅ 已保存：{OUTPUT_PIPE_NODES}")

        # 保存管线匹配结果前过滤无效几何
        def is_valid_geom_simple(geom):
            if geom is None or geom.is_empty:
                return False
            try:
                bounds = geom.bounds
                return all(np.isfinite(b) for b in bounds)
            except:
                return False

        valid_pipe_mask = matched_pipes_gdf['geometry'].apply(is_valid_geom_simple)
        invalid_pipe_save = len(valid_pipe_mask) - sum(valid_pipe_mask)
        if invalid_pipe_save > 0:
            print(f"  ⚠️ 保存前过滤 {invalid_pipe_save} 条无效管线")
            matched_pipes_gdf = matched_pipes_gdf[valid_pipe_mask].copy()

        matched_pipes_gdf.to_file(output_dir / OUTPUT_MATCHED_PIPELINES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_MATCHED_PIPELINES}")

        # 保存风险单元前过滤无效几何
        def is_valid_geometry(geom):
            """彻底检查几何是否有效"""
            if geom is None or geom.is_empty:
                return False
            try:
                # 方法1：检查bounds
                bounds = geom.bounds
                if any(b is None or not np.isfinite(b) for b in bounds):
                    return False

                # 方法2：检查WKT是否包含nan或inf
                wkt = geom.wkt
                if 'nan' in wkt.lower() or 'inf' in wkt.lower():
                    return False

                # 方法3：尝试计算centroid，如果失败说明有问题
                centroid = geom.centroid
                if not np.isfinite(centroid.x) or not np.isfinite(centroid.y):
                    return False

                return True
            except Exception as e:
                return False

        valid_risk_mask = risk_units_gdf.geometry.apply(is_valid_geometry)
        invalid_risk_count = len(valid_risk_mask) - sum(valid_risk_mask)
        if invalid_risk_count > 0:
            print(f"  ⚠️ 过滤 {invalid_risk_count} 个无效几何的风险单元")
            risk_units_gdf = risk_units_gdf[valid_risk_mask].copy()
            risk_units_gdf = risk_units_gdf.reset_index(drop=True)
            # 重新计算center_lon/lat
            if len(risk_units_gdf) > 0:
                risk_units_gdf["center_lon"] = risk_units_gdf.geometry.centroid.x
                risk_units_gdf["center_lat"] = risk_units_gdf.geometry.centroid.y

        risk_units_gdf.to_file(output_dir / OUTPUT_RISK_UNITS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_RISK_UNITS}")

        # 保存CSV - 管道道路关联表
        relation_columns = [
            "pipe_id", "pipe_length_m",
            "matched_road_segment_id", "matched_original_road_name", "matched_road_segment_name",
            "distance_to_road_m", "angle_to_road_deg", "confidence_level"
        ]
        relation_columns = [c for c in relation_columns if c in matched_pipes_gdf.columns]
        relation_df = matched_pipes_gdf[relation_columns].copy()
        relation_df.to_csv(output_dir / OUTPUT_RELATION_CSV, index=False, encoding='utf-8-sig')
        print(f"  ✅ 已保存：{OUTPUT_RELATION_CSV}")

        # 风险单元详细表（包含POI信息）
        risk_export_columns = [
            "risk_unit_id", "risk_unit_name",
            "pipe_ids", "matched_road_segment_id",
            "matched_road_name", "matched_road_segment_name",
            "start_poi", "end_poi", "has_poi", "start_poi_called", "end_poi_called",
            "total_pipe_count", "total_pipe_length_m",
            "avg_distance_to_road_m", "max_distance_to_road_m", "avg_angle_to_road_deg",
            "confidence_level",
            "center_lon", "center_lat"
        ]
        risk_export_columns = [c for c in risk_export_columns if c in risk_units_gdf.columns]
        risk_export_df = risk_units_gdf[risk_export_columns].copy()

        column_rename = {
            "risk_unit_id": "风险单元ID",
            "risk_unit_name": "风险单元名称",
            "pipe_ids": "管道ID列表",
            "matched_road_segment_id": "道路段ID",
            "matched_road_name": "道路名称",
            "matched_road_segment_name": "路段位置描述",
            "start_poi": "起点POI",
            "end_poi": "终点POI",
            "has_poi": "是否有POI",
            "start_poi_called": "起点POI是否调用API",
            "end_poi_called": "终点POI是否调用API",
            "total_pipe_count": "包含管线数",
            "total_pipe_length_m": "管线总长度(米)",
            "avg_distance_to_road_m": "平均距道路(米)",
            "max_distance_to_road_m": "最大距道路(米)",
            "avg_angle_to_road_deg": "平均夹角(度)",
            "confidence_level": "匹配置信度",
            "center_lon": "中心经度",
            "center_lat": "中心纬度"
        }
        risk_export_df = risk_export_df.rename(columns=column_rename)
        risk_export_df.to_csv(output_dir / OUTPUT_RISK_UNIT_EXCEL, index=False, encoding='utf-8-sig')
        print(f"  ✅ 已保存：{OUTPUT_RISK_UNIT_EXCEL}")

        # ========== 保存需人工确认列表 ==========
        manual_check_list = []

        # 从风险单元中提取
        if "need_manual_check" in risk_units_gdf.columns:
            for _, row in risk_units_gdf[risk_units_gdf["need_manual_check"] == "是"].iterrows():
                manual_check_list.append({
                    "类型": "风险单元",
                    "ID": row["risk_unit_id"],
                    "名称": row["risk_unit_name"],
                    "道路名称": row.get("matched_road_name", ""),
                    "路段描述": row.get("matched_road_segment_name", ""),
                    "原因": row.get("manual_check_reason", ""),
                    "中心经度": row.get("center_lon", ""),
                    "中心纬度": row.get("center_lat", "")
                })

        # 从匹配管线中提取
        if "need_manual_check" in matched_pipes_gdf.columns:
            for _, row in matched_pipes_gdf[matched_pipes_gdf["need_manual_check"] == "是"].iterrows():
                # 获取管线中心点
                try:
                    centroid = row.geometry.centroid
                    center_lon = centroid.x
                    center_lat = centroid.y
                except:
                    center_lon = ""
                    center_lat = ""

                manual_check_list.append({
                    "类型": "管线匹配",
                    "ID": row["pipe_id"],
                    "名称": row.get("matched_road_segment_name", ""),
                    "道路名称": row.get("matched_original_road_name", ""),
                    "路段描述": row.get("matched_road_segment_name", ""),
                    "原因": row.get("manual_check_reason", ""),
                    "中心经度": center_lon,
                    "中心纬度": center_lat
                })

        # 从节点中提取
        if "need_manual_check" in nodes_gdf.columns:
            for _, row in nodes_gdf[nodes_gdf["need_manual_check"] == "是"].iterrows():
                try:
                    center_lon = row.geometry.x
                    center_lat = row.geometry.y
                except:
                    center_lon = ""
                    center_lat = ""

                manual_check_list.append({
                    "类型": "节点命名",
                    "ID": row["node_id"],
                    "名称": row["node_name"],
                    "道路名称": row.get("road_names", ""),
                    "路段描述": row.get("original_node_name", ""),
                    "原因": row.get("manual_check_reason", ""),
                    "中心经度": center_lon,
                    "中心纬度": center_lat
                })

        if len(manual_check_list) > 0:
            manual_check_df = pd.DataFrame(manual_check_list)
            manual_check_df.to_csv(output_dir / OUTPUT_MANUAL_CHECK, index=False, encoding='utf-8-sig')
            print(f"  ✅ 已保存：{OUTPUT_MANUAL_CHECK}（{len(manual_check_list)} 条需人工确认）")

        print("\n" + "=" * 80)
        print("🎉 全部步骤执行完成！")
        print("=" * 80)

        # POI统计
        if use_poi_naming:
            has_poi_count = len(risk_units_gdf[risk_units_gdf["has_poi"] == "是"])
            print(f"\n📊 POI覆盖统计：")
            print(f"  - 总风险单元数：{len(risk_units_gdf):,} 个")
            print(f"  - 有POI信息的单元：{has_poi_count:,} 个 ({has_poi_count / len(risk_units_gdf) * 100:.1f}%)")
            print(f"  - 无POI信息的单元：{len(risk_units_gdf) - has_poi_count:,} 个")

        # 人工确认统计
        if len(manual_check_list) > 0:
            print(f"\n⚠️ 需人工确认统计：")
            print(f"  - 总计需人工确认：{len(manual_check_list):,} 条")
            type_counts = pd.DataFrame(manual_check_list)["类型"].value_counts()
            for type_name, count in type_counts.items():
                print(f"    - {type_name}：{count:,} 条")
            print(f"  - 详见：{OUTPUT_MANUAL_CHECK}")

        # 生成可视化界面
        try:
            generate_visualization_html(
                output_path=output_dir / OUTPUT_VISUALIZATION,
                roads_gdf=split_roads_gdf,
                pipes_gdf=preprocessed_pipes_gdf,
                matched_pipes_gdf=matched_pipes_gdf,
                risk_units_gdf=risk_units_gdf,
                nodes_gdf=nodes_gdf
            )
        except Exception as viz_e:
            print(f"\n⚠️ 可视化生成失败（不影响主要输出）：{viz_e}")

        # 返回所有结果
        return {
            'risk_units_gdf': risk_units_gdf,
            'matched_pipes_gdf': matched_pipes_gdf,
            'nodes_gdf': nodes_gdf,
            'split_roads_gdf': split_roads_gdf,
            'preprocessed_pipes_gdf': preprocessed_pipes_gdf,
            'split_pipes_gdf': split_pipes_gdf,
            'pipe_samples_gdf': pipe_samples_gdf,
            'road_samples_gdf': road_samples_gdf,
            'output_dir': output_dir
        }

    except Exception as e:
        print(f"\n❌ 程序执行失败：{str(e)}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    # 命令行模式：使用默认参数和配置文件中的路径
    print("=" * 80)
    print("命令行模式运行")
    print("=" * 80)
    results = main()
    if results:
        print("\n✅ 处理完成！")
    else:
        print("\n❌ 处理失败！")