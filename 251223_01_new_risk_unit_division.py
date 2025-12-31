#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险评估单元划分工具（管道合并+真正节点拆分+平行优先版）
核心功能：
1. 提取路网有效节点（基于度数判断：端点+交叉点，过滤弯折点）
2. 按节点拆分道路，生成带唯一ID的道路段
2.5. 管道处理：
   - 先用linemerge合并所有管线（忽略原始分段）
   - 找真正的节点（端点、交叉点、大角度拐点）
   - 过滤弯折点（度数=2且方向相近的点）
   - 只在真正节点处拆分
3. 管线段匹配道路段（平行优先：先筛平行的，再选最近的）
4. 调用高德API为管线相关的无名节点获取POI名称（最大200m）
5. 按「匹配道路段ID」生成风险单元（同一路段的管线合并）
6. 导出Excel

管道节点判断：
- 度数=1 → 端点（保留）
- 度数=2 → 看方向变化，小于30度是弯折点（过滤），否则是拐点（保留）
- 度数>=3 → 交叉点（保留）
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString, MultiPoint, box
from shapely.ops import unary_union, linemerge
from shapely.validation import make_valid
import numpy as np
from pathlib import Path
import warnings
import requests
import time
import re
warnings.filterwarnings('ignore')


# ==================== 配置区域 ====================
INPUT_ROAD_SHP = r"C:\Users\28547\Desktop\曲靖市道路信息\曲靖市道路信息.shp"
INPUT_PIPELINE_SHP = r"C:\Users\28547\Desktop\曲靖燃气管线_所有信息.json"
OUTPUT_DIR = r"C:\Users\28547\Desktop"

# 核心参数
NODE_MERGE_TOLERANCE = 2.0    # 节点合并容差（米）
ANGLE_THRESHOLD = 30          # 弯折点判断角度阈值（度）
MAX_MATCH_DISTANCE = 50.0     # 管线-道路最大匹配距离（米）
SEARCH_BUFFER = 100.0         # 搜索范围（米）

# 平行匹配参数
PARALLEL_THRESHOLD = 30       # 夹角小于此值认为"平行"（度）

# ==================== 高德API配置 ====================
USE_POI_NAMING = True  # 是否启用POI命名（需要高德API Key）
AMAP_API_KEY = "815de02e08197a7495782f1ac58598a2"  # 你的高德API Key
POI_SEARCH_RADII = [100, 200]  # 搜索半径（最大200米）
POI_API_DELAY = 0.1  # API调用间隔（秒）
POI_RETRY_COUNT = 3  # 失败重试次数
POI_RETRY_DELAY = 2.0  # 重试前等待时间（秒）
MAX_POI_CALLS = 20  # 最大API调用次数（测试用）
# ==================== 高德API配置结束 ====================

# 输出文件名
OUTPUT_INTERSECTIONS = "精准版_交叉点_端点.shp"
OUTPUT_SPLIT_ROADS = "精准版_拆分后道路段.shp"
OUTPUT_PIPE_NODES = "精准版_管线节点.shp"
OUTPUT_SPLIT_PIPES = "精准版_拆分后管线段.shp"
OUTPUT_MATCHED_PIPELINES = "精准版_管线匹配道路结果.shp"
OUTPUT_RISK_UNITS = "精准版_风险评估单元.shp"
OUTPUT_RELATION_CSV = "精准版_管道-道路关联表.csv"
OUTPUT_RISK_UNIT_EXCEL = "精准版_风险评估单元详细表.csv"

PROJECTED_CRS = "EPSG:32648"
# ==================== 配置区域结束 ====================


def search_nearby_poi(lon: float, lat: float, radii: list = None) -> dict:
    """
    调用高德周边搜索API获取最近的POI
    逐级扩大搜索半径直到找到POI，支持失败重试
    
    参数：
        lon: 经度
        lat: 纬度
        radii: 搜索半径列表（米），会逐个尝试直到找到结果
    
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
    if not AMAP_API_KEY:
        return {"success": False, "error": "未配置API Key"}
    
    if radii is None:
        radii = POI_SEARCH_RADII
    
    url = "https://restapi.amap.com/v5/place/around"
    
    for radius in radii:
        params = {
            "key": AMAP_API_KEY,
            "location": f"{lon},{lat}",
            "radius": radius,
            "page_size": 1,  # 只取最近的1个
            "output": "json"
        }
        
        # 重试机制
        for retry in range(POI_RETRY_COUNT):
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
                if retry < POI_RETRY_COUNT - 1:
                    # 还有重试机会，等待后重试
                    time.sleep(POI_RETRY_DELAY)
                    continue
                else:
                    # 重试次数用完，返回错误
                    return {"success": False, "error": str(e)[:50]}
    
    # 所有半径都试过了，还是没找到
    return {"success": False, "error": f"200m内无POI"}


def enhance_nodes_with_poi(nodes_gdf: gpd.GeoDataFrame, target_node_ids: set = None) -> gpd.GeoDataFrame:
    """
    用高德POI增强节点命名
    
    参数：
        nodes_gdf: 节点GeoDataFrame
        target_node_ids: 只处理这些节点ID（如果为None则处理所有需要命名的节点）
    
    规则：
    - 含"无名道路"的节点：用POI名称替换
    - "交叉XXXX"/"端点XXXX"格式的节点：用POI名称替换
    - 有名道路+无名道路的交叉：优化为"有名道路(POI附近)路口"
    - 重名POI添加后缀编号
    """
    if not USE_POI_NAMING:
        print("  ⏭️ 跳过POI命名（USE_POI_NAMING = False）")
        nodes_gdf["poi_called"] = "否"
        return nodes_gdf
    
    print("\n" + "=" * 80)
    print("POI命名：调用高德API为节点获取POI名称")
    print("=" * 80)
    print(f"  📋 配置信息：")
    print(f"    - 搜索半径：{POI_SEARCH_RADII} 米（逐级扩大）")
    print(f"    - 最大调用次数：{MAX_POI_CALLS} 次")
    print(f"    - 调用间隔：{POI_API_DELAY} 秒")
    print(f"    - 失败重试：{POI_RETRY_COUNT} 次（间隔 {POI_RETRY_DELAY} 秒）")
    
    # 转换为经纬度坐标系（高德API需要）
    nodes_wgs84 = nodes_gdf.to_crs("EPSG:4326")
    
    # 添加POI相关列
    nodes_gdf["poi_name"] = ""
    nodes_gdf["poi_type"] = ""
    nodes_gdf["poi_address"] = ""
    nodes_gdf["poi_distance"] = ""
    nodes_gdf["poi_called"] = "否"  # 标记是否调用了API
    nodes_gdf["original_node_name"] = nodes_gdf["node_name"].copy()  # 保留原始名称
    
    # 统计
    total_nodes = len(nodes_gdf)
    poi_success_count = 0
    poi_fail_count = 0
    api_call_count = 0
    
    # 判断是否需要POI命名的正则
    unnamed_pattern = re.compile(r'无名道路_\d+')
    numbered_pattern = re.compile(r'^(交叉|端点)\d{4}$')
    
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
    actual_to_call = min(need_poi_count, MAX_POI_CALLS)
    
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
        if api_call_count >= MAX_POI_CALLS:
            print(f"\n  ⚠️ 已达到最大调用次数 {MAX_POI_CALLS}，停止调用")
            print(f"    剩余 {need_poi_count - api_call_count} 个节点未处理")
            break
        
        node_name = nodes_gdf.loc[idx, "node_name"]
        node_type = nodes_gdf.loc[idx, "node_type"]
        
        # 获取经纬度
        lon = nodes_wgs84.loc[idx, "geometry"].x
        lat = nodes_wgs84.loc[idx, "geometry"].y
        
        # 调用高德API（自动逐级扩大搜索半径）
        api_call_count += 1
        poi_result = search_nearby_poi(lon, lat)
        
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
                real_roads = nodes_gdf.loc[idx, "real_road_names"]
                if real_roads:
                    first_road = real_roads.split(";")[0]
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
            print(f"  [{api_call_count:3d}/{actual_to_call}] {progress_pct:5.1f}% ✅ {node_name[:20]:20s} → {poi_name[:15]}{suffix} ({poi_dist}m, r={search_radius}m)")
        else:
            poi_fail_count += 1
            nodes_gdf.loc[idx, "poi_called"] = "是(失败)"
            error_msg = poi_result.get("error", "未知错误")[:25]
            print(f"  [{api_call_count:3d}/{actual_to_call}] {progress_pct:5.1f}% ❌ {node_name[:20]:20s} → 失败: {error_msg}")
        
        # API调用间隔
        time.sleep(POI_API_DELAY)
    
    print(f"  " + "-" * 60)
    print(f"\n  📊 POI命名统计：")
    print(f"    - 实际API调用：{api_call_count:,} 次")
    print(f"    - 调用成功：{poi_success_count:,} 次 ({poi_success_count/max(api_call_count,1)*100:.1f}%)")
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


def extract_valid_intersections(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    精确提取节点（基于度数判断）：
    - 度=1：端点（保留）
    - 度>=3：交叉点（保留）
    - 度=2：判断角度，方向差异大才是交叉点，否则是弯折点（过滤）
    """
    print("\n" + "=" * 80)
    print("步骤1：提取节点（基于度数判断，精确过滤弯折点）")
    print("=" * 80)

    # ==================== 辅助函数 ====================
    def simplify_road(geom, tolerance=2.0):
        """简化道路几何，处理MultiLineString"""
        if geom is None or geom.is_empty:
            return None
        if isinstance(geom, MultiLineString):
            lines = list(geom.geoms)
            if len(lines) == 1:
                geom = lines[0]
            else:
                try:
                    merged = linemerge(geom)
                    if isinstance(merged, LineString):
                        geom = merged
                    else:
                        geom = max(lines, key=lambda x: x.length)
                except:
                    geom = max(lines, key=lambda x: x.length)
        return geom.simplify(tolerance, preserve_topology=True)

    def get_direction_vector(line, at_start=True):
        """获取线段在起点或终点的方向向量"""
        coords = list(line.coords)
        if len(coords) < 2:
            return None
        
        if at_start:
            p1 = coords[0]
            for i in range(1, min(len(coords), 5)):
                p2 = coords[i]
                dx, dy = p2[0] - p1[0], p2[1] - p1[1]
                dist = np.sqrt(dx*dx + dy*dy)
                if dist > 0.1:
                    return (dx/dist, dy/dist)
            return None
        else:
            p2 = coords[-1]
            for i in range(len(coords)-2, max(-1, len(coords)-6), -1):
                p1 = coords[i]
                dx, dy = p2[0] - p1[0], p2[1] - p1[1]
                dist = np.sqrt(dx*dx + dy*dy)
                if dist > 0.1:
                    return (dx/dist, dy/dist)
            return None

    def angle_between_vectors(v1, v2):
        """计算两个向量之间的夹角（0-180度）"""
        if v1 is None or v2 is None:
            return 90
        dot = v1[0]*v2[0] + v1[1]*v2[1]
        dot = max(-1, min(1, dot))
        return np.arccos(dot) * 180 / np.pi

    def is_same_direction(v1, v2, threshold=ANGLE_THRESHOLD):
        """判断两个向量是否方向相近"""
        angle = angle_between_vectors(v1, v2)
        return angle < threshold or angle > (180 - threshold)

    def get_valid_string(row, field):
        """获取有效的字符串值"""
        try:
            val = row[field] if field in row.index else None
        except:
            val = None
        if val is None or pd.isna(val):
            return None
        val_str = str(val).strip()
        if val_str == '' or val_str.lower() in ('none', 'nan'):
            return None
        return val_str

    # ==================== 1. 预处理道路 ====================
    print("  正在预处理道路数据...")
    roads_gdf = roads_gdf.copy()
    roads_gdf["merged_geom"] = roads_gdf["geometry"].apply(simplify_road)
    roads_gdf = roads_gdf[roads_gdf["merged_geom"].notna()].reset_index(drop=True)
    print(f"    有效道路数：{len(roads_gdf):,} 条")

    # ==================== 2. 获取道路名称 ====================
    print("  正在获取道路名称...")
    name_fields = ['NAME', 'name', 'Name', '道路名称', '道路名', '路名', 
                   'NAME_CHN', 'ROAD_NAME', 'RoadName', 'road_name',
                   'street', 'STREET', 'Street', '街道名', '街道',
                   'FNAME', 'fname', 'FName', 'ENTINAME', 'entiname',
                   'display_name', 'DISPLAY_NAME', 'mc', 'MC', 'road']
    
    road_name_map = {}
    unnamed_count = 0
    
    for road_idx, row in roads_gdf.iterrows():
        road_name = None
        for field in name_fields:
            val = get_valid_string(row, field)
            if val:
                road_name = val
                break
        
        if road_name:
            road_name_map[road_idx] = road_name
        else:
            road_name_map[road_idx] = None
            unnamed_count += 1
    
    named_count = len(roads_gdf) - unnamed_count
    print(f"    - 有名道路：{named_count:,} 条 ({named_count/len(roads_gdf)*100:.1f}%)")
    print(f"    - 无名道路：{unnamed_count:,} 条 ({unnamed_count/len(roads_gdf)*100:.1f}%)")

    # ==================== 3. 收集端点并统计度数 ====================
    print("  正在收集道路端点...")
    point_connections = {}
    
    for road_idx, row in roads_gdf.iterrows():
        geom = row["merged_geom"]
        if geom is None or geom.is_empty:
            continue
        
        coords = list(geom.coords)
        if len(coords) < 2:
            continue
        
        road_name = road_name_map.get(road_idx)
        
        # 起点
        start_coord = (round(coords[0][0], 3), round(coords[0][1], 3))
        start_dir = get_direction_vector(geom, at_start=True)
        
        if start_coord not in point_connections:
            point_connections[start_coord] = []
        point_connections[start_coord].append({
            "road_idx": road_idx,
            "road_name": road_name,
            "is_start": True,
            "direction": start_dir,
            "point": Point(coords[0])
        })
        
        # 终点
        end_coord = (round(coords[-1][0], 3), round(coords[-1][1], 3))
        end_dir = get_direction_vector(geom, at_start=False)
        
        if end_coord not in point_connections:
            point_connections[end_coord] = []
        point_connections[end_coord].append({
            "road_idx": road_idx,
            "road_name": road_name,
            "is_start": False,
            "direction": end_dir,
            "point": Point(coords[-1])
        })
    
    print(f"    收集到的点数：{len(point_connections):,} 个")

    # ==================== 4. Union-Find合并邻近点 ====================
    print(f"  正在合并邻近点（容差：{NODE_MERGE_TOLERANCE}米）...")
    
    point_list = list(point_connections.keys())
    n_points = len(point_list)
    
    class UnionFind:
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
    
    uf = UnionFind(n_points)
    
    # 空间索引加速
    points_gdf_temp = gpd.GeoDataFrame(
        {"idx": range(n_points)},
        geometry=[Point(p) for p in point_list],
        crs=roads_gdf.crs
    )
    point_sindex = points_gdf_temp.sindex
    
    for i in range(n_points):
        pt = point_list[i]
        query_box = box(
            pt[0] - NODE_MERGE_TOLERANCE,
            pt[1] - NODE_MERGE_TOLERANCE,
            pt[0] + NODE_MERGE_TOLERANCE,
            pt[1] + NODE_MERGE_TOLERANCE
        )
        candidates = list(point_sindex.query(query_box, predicate='intersects'))
        
        for j in candidates:
            if j <= i:
                continue
            pt2 = point_list[j]
            dist = np.sqrt((pt[0]-pt2[0])**2 + (pt[1]-pt2[1])**2)
            if dist <= NODE_MERGE_TOLERANCE:
                uf.union(i, j)
    
    # 合并点的连接信息
    merged_points = {}
    for i in range(n_points):
        root = uf.find(i)
        if root not in merged_points:
            merged_points[root] = {"connections": [], "coords": []}
        merged_points[root]["connections"].extend(point_connections[point_list[i]])
        merged_points[root]["coords"].append(point_list[i])
    
    print(f"    合并后的点数：{len(merged_points):,} 个")

    # ==================== 5. 根据度数判断节点类型 ====================
    print("  正在根据度数判断节点类型...")
    
    nodes = []
    stats = {"端点": 0, "交叉点": 0, "弯折点_过滤": 0}
    intersection_counter = 1
    endpoint_counter = 1
    
    for root_idx, data in merged_points.items():
        connections = data["connections"]
        coords = data["coords"]
        degree = len(connections)
        
        # 计算中心点
        center_x = np.mean([c[0] for c in coords])
        center_y = np.mean([c[1] for c in coords])
        center_point = Point(center_x, center_y)
        
        # 收集相关道路名称
        road_names_set = set()
        road_idx_set = set()
        for c in connections:
            road_idx_set.add(c['road_idx'])
            if c.get('road_name'):
                road_names_set.add(c['road_name'])
        
        real_road_names = list(road_names_set)
        related_road_indices = list(road_idx_set)
        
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
            
            # 调整方向
            if not conn1["is_start"] and dir1 is not None:
                dir1 = (-dir1[0], -dir1[1])
            if not conn2["is_start"] and dir2 is not None:
                dir2 = (-dir2[0], -dir2[1])
            
            if is_same_direction(dir1, dir2, ANGLE_THRESHOLD):
                stats["弯折点_过滤"] += 1
                continue
            else:
                node_type = "交叉点"
                stats["交叉点"] += 1
        
        # 生成节点名称（初始版本，后续会被POI增强）
        if node_type == "交叉点":
            if len(real_road_names) >= 2:
                node_name = f"{real_road_names[0]}与{real_road_names[1]}交叉口"
            elif len(real_road_names) == 1:
                # 有一个有名道路，另一个是无名道路
                node_name = f"{real_road_names[0]}与无名道路_{related_road_indices[0]:06d}交叉口"
            else:
                node_name = f"交叉{intersection_counter:04d}"
                intersection_counter += 1
        else:
            if len(real_road_names) >= 1:
                node_name = f"{real_road_names[0]}端点"
            else:
                node_name = f"端点{endpoint_counter:04d}"
                endpoint_counter += 1
        
        nodes.append({
            "geometry": center_point,
            "node_type": node_type,
            "node_name": node_name,
            "real_road_names": ";".join(real_road_names) if real_road_names else "",
            "road_count": len(related_road_indices),
            "degree": degree
        })
    
    print(f"    - 端点：{stats['端点']:,} 个")
    print(f"    - 交叉点：{stats['交叉点']:,} 个")
    print(f"    - 过滤的弯折点：{stats['弯折点_过滤']:,} 个")

    if not nodes:
        print("  ⚠️ 警告：未提取到任何节点！")
        return gpd.GeoDataFrame(columns=["geometry", "node_name", "node_type"], crs=roads_gdf.crs)

    nodes_gdf = gpd.GeoDataFrame(nodes, crs=roads_gdf.crs)
    nodes_gdf["node_id"] = [f"{row['node_type'][:2]}{i+1:04d}" for i, row in nodes_gdf.iterrows()]
    
    print(f"  ✅ 步骤1完成：提取到 {len(nodes_gdf):,} 个有效节点")
    return nodes_gdf


def split_roads_by_valid_nodes(roads_gdf: gpd.GeoDataFrame, nodes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """按有效节点拆分道路"""
    print("\n" + "=" * 80)
    print("步骤2：按有效节点拆分道路")
    print("=" * 80)

    # 构建节点坐标映射
    node_info_map = {}
    for _, row in nodes_gdf.iterrows():
        coord_key = (round(row.geometry.x, 3), round(row.geometry.y, 3))
        node_info_map[coord_key] = {
            "node_id": row["node_id"],
            "node_name": row["node_name"]
        }

    def get_valid_string(row, field):
        try:
            val = row[field] if field in row.index else None
        except:
            val = None
        if val is None or pd.isna(val):
            return None
        val_str = str(val).strip()
        if val_str == '' or val_str.lower() in ('none', 'nan'):
            return None
        return val_str

    name_fields = ['NAME', 'name', 'Name', '道路名称', '道路名', '路名', 
                   'NAME_CHN', 'ROAD_NAME', 'RoadName', 'road_name',
                   'street', 'STREET', 'Street', '街道名', '街道',
                   'FNAME', 'fname', 'FName', 'ENTINAME', 'entiname',
                   'display_name', 'DISPLAY_NAME', 'mc', 'MC', 'road']

    split_road_segments = []
    segment_id_counter = 1
    unnamed_road_count = 0

    print(f"  正在拆分道路（共 {len(roads_gdf):,} 条）...")
    for idx, row in roads_gdf.iterrows():
        if idx % 1000 == 0 and idx > 0:
            print(f"    进度：{idx:,}/{len(roads_gdf):,}")
        
        # 获取道路名称
        road_name = None
        for field in name_fields:
            val = get_valid_string(row, field)
            if val:
                road_name = val
                break
        
        if not road_name:
            road_name = f"无名道路_{idx:06d}"
            unnamed_road_count += 1
        
        # 处理几何
        geom = row.geometry
        if isinstance(geom, MultiLineString):
            lines = list(geom.geoms)
            if len(lines) == 1:
                geom = lines[0]
            else:
                try:
                    merged = linemerge(geom)
                    if isinstance(merged, LineString):
                        geom = merged
                    else:
                        geom = max(lines, key=lambda x: x.length)
                except:
                    geom = max(lines, key=lambda x: x.length)
        
        if not isinstance(geom, LineString) or geom.length < 1e-3:
            continue
        
        line = geom
        line_bbox = line.bounds
        
        # 找这条道路上的节点
        candidate_nodes = nodes_gdf.cx[
            line_bbox[0]-NODE_MERGE_TOLERANCE:line_bbox[2]+NODE_MERGE_TOLERANCE,
            line_bbox[1]-NODE_MERGE_TOLERANCE:line_bbox[3]+NODE_MERGE_TOLERANCE
        ].copy()
        
        if candidate_nodes.empty:
            continue
        
        candidate_nodes["distance_to_road"] = candidate_nodes.geometry.distance(line)
        road_nodes = candidate_nodes[candidate_nodes["distance_to_road"] < NODE_MERGE_TOLERANCE].copy()
        
        if len(road_nodes) < 2:
            continue
        
        road_nodes["project_distance"] = road_nodes.geometry.apply(lambda p: line.project(p))
        road_nodes = road_nodes.sort_values("project_distance").reset_index(drop=True)

        for i in range(len(road_nodes) - 1):
            start_node = road_nodes.iloc[i]
            end_node = road_nodes.iloc[i + 1]
            
            start_dist = start_node["project_distance"]
            end_dist = end_node["project_distance"]
            
            if end_dist - start_dist < 1e-3:
                continue
            
            start_point = line.interpolate(start_dist)
            end_point = line.interpolate(end_dist)
            segment_geom = LineString([start_point, end_point])
            
            segment_length = segment_geom.length
            if segment_length < 1e-3:
                continue
            
            segment_name = f"{start_node['node_name']}到{end_node['node_name']}"
            
            # 获取POI信息（如果有）
            start_poi = start_node.get("poi_name", "") if "poi_name" in start_node.index else ""
            end_poi = end_node.get("poi_name", "") if "poi_name" in end_node.index else ""
            start_poi_called = start_node.get("poi_called", "否") if "poi_called" in start_node.index else "否"
            end_poi_called = end_node.get("poi_called", "否") if "poi_called" in end_node.index else "否"
            
            segment_data = {
                "geometry": segment_geom,
                "road_segment_id": f"ROAD_SEG_{segment_id_counter:06d}",
                "original_road_name": road_name,
                "segment_name": segment_name,
                "start_node_id": start_node["node_id"],
                "end_node_id": end_node["node_id"],
                "start_node_name": start_node["node_name"],
                "end_node_name": end_node["node_name"],
                "start_poi": start_poi,
                "end_poi": end_poi,
                "start_poi_called": start_poi_called,
                "end_poi_called": end_poi_called,
                "segment_length_m": segment_length
            }
            
            split_road_segments.append(segment_data)
            segment_id_counter += 1

    split_roads_gdf = gpd.GeoDataFrame(split_road_segments, crs=roads_gdf.crs)

    print(f"\n  📊 道路拆分统计：")
    print(f"    - 原始道路数：{len(roads_gdf):,} 条")
    print(f"    - 拆分后道路段数：{len(split_roads_gdf):,} 条")
    print(f"    - 无名称道路：{unnamed_road_count:,} 条")
    print(f"  ✅ 步骤2完成")

    return split_roads_gdf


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
    length = np.sqrt(dx*dx + dy*dy)
    
    if length < 1e-6:
        return None
    
    return (dx/length, dy/length)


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
        length = np.sqrt(dx*dx + dy*dy)
        if length < 1e-6:
            return None
        return (dx/length, dy/length)
    
    # 找最长的线段
    max_length = 0
    best_direction = None
    
    for i in range(len(coords) - 1):
        dx = coords[i+1][0] - coords[i][0]
        dy = coords[i+1][1] - coords[i][1]
        seg_length = np.sqrt(dx*dx + dy*dy)
        
        if seg_length > max_length:
            max_length = seg_length
            if seg_length > 1e-6:
                best_direction = (dx/seg_length, dy/seg_length)
    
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
    dot = v1[0]*v2[0] + v1[1]*v2[1]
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
                    seg_len = np.sqrt(dx*dx + dy*dy)
                    
                    if seg_len > 0.1:
                        pipe_dir = (dx/seg_len, dy/seg_len)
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


def split_pipelines(pipes_gdf: gpd.GeoDataFrame):
    """
    拆分管道（按真正的交点和端点）
    
    逻辑：
    1. 先把所有管线合并成连通的网络（忽略原始分段）
    2. 收集所有端点，合并邻近点
    3. 根据度数判断：度数=1是端点，度数>=3是交叉点，度数=2要看角度
    4. 过滤掉弯折点（度数=2但方向相近）
    5. 只在真正的节点处拆分
    
    返回：(split_pipes_gdf, pipe_nodes_gdf)
    """
    print("\n" + "=" * 80)
    print("步骤2.5：拆分管道（按真正交点和端点）")
    print("=" * 80)
    
    PIPE_MERGE_TOLERANCE = 2.0
    BEND_ANGLE_THRESHOLD = 30  # 度数=2时，方向变化小于此角度的是弯折点，过滤掉
    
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
        length = np.sqrt(dx*dx + dy*dy)
        if length < 1e-6:
            return None
        return (dx/length, dy/length)
    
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
    
    class UnionFind:
        def __init__(self, n):
            self.parent = list(range(n))
        def find(self, x):
            if self.parent[x] != x:
                self.parent[x] = self.find(self.parent[x])
            return self.parent[x]
        def union(self, x, y):
            px, py = self.find(x), self.find(y)
            if px != py:
                self.parent[py] = px
    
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
            dist = np.sqrt((pt[0]-pt2[0])**2 + (pt[1]-pt2[1])**2)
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
    
    def angle_between_vectors(v1, v2):
        """计算两个向量夹角（0-180度）"""
        if v1 is None or v2 is None:
            return 90
        dot = v1[0]*v2[0] + v1[1]*v2[1]
        dot = max(-1, min(1, dot))
        return np.arccos(dot) * 180 / np.pi
    
    def is_same_direction(v1, v2, threshold=BEND_ANGLE_THRESHOLD):
        """判断两个向量是否方向相近（考虑反向）"""
        angle = angle_between_vectors(v1, v2)
        return angle < threshold or angle > (180 - threshold)
    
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
    
    pipe_nodes_gdf = gpd.GeoDataFrame(pipe_nodes, crs=pipes_gdf.crs)
    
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
            line_bbox[0]-PIPE_MERGE_TOLERANCE*2:line_bbox[2]+PIPE_MERGE_TOLERANCE*2,
            line_bbox[1]-PIPE_MERGE_TOLERANCE*2:line_bbox[3]+PIPE_MERGE_TOLERANCE*2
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
        from shapely.ops import substring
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
    
    split_pipes_gdf = gpd.GeoDataFrame(split_pipes, crs=pipes_gdf.crs)
    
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
    print(f"  ✅ 步骤2.5完成")
    
    return split_pipes_gdf, pipe_nodes_gdf


def match_pipelines_to_road_segments(pipes_gdf: gpd.GeoDataFrame, split_roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    管线段匹配道路段（平行优先）
    
    核心逻辑：
    1. 计算管线段与每条候选道路的夹角
    2. 筛选出平行的道路（夹角<30度）
    3. 在平行的道路里选最近的
    4. 没有平行的才退回选最近的
    """
    print("\n" + "=" * 80)
    print("步骤3：管线段匹配道路段（平行优先）")
    print("=" * 80)
    print(f"  📋 平行阈值：夹角<{PARALLEL_THRESHOLD}度")
    print(f"  📋 逻辑：先筛平行 → 再选最近")

    # 过滤无效管线几何
    valid_mask = pipes_gdf.geometry.is_valid & ~pipes_gdf.geometry.is_empty
    invalid_count = (~valid_mask).sum()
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
    parallel_chosen_count = 0   # 因平行而选择非最近道路
    named_chosen_count = 0      # 因有名而选择非最近道路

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
        pipe_buffer = pipe_geom.buffer(SEARCH_BUFFER)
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
            dot = abs(pipe_dir[0]*road_dir[0] + pipe_dir[1]*road_dir[1])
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
        parallel_roads = candidate_roads[candidate_roads["angle_to_pipe"] < PARALLEL_THRESHOLD].copy()
        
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
        if final_distance > MAX_MATCH_DISTANCE:
            far_distance_count += 1
        
        # 计算管线长度
        if isinstance(pipe_geom, MultiLineString):
            pipe_length = sum(line.length for line in pipe_geom.geoms)
        else:
            pipe_length = pipe_geom.length
        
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
            "matched_end_poi_called": best_road.get("end_poi_called", "否")
        }
        
        matched_pipelines.append(matched_data)

    matched_pipes_gdf = gpd.GeoDataFrame(matched_pipelines, crs=pipes_gdf.crs)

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
        print(f"    - 距离>{MAX_MATCH_DISTANCE}米：{far_distance_count:,} 条")
    print(f"  ✅ 步骤3完成")

    return matched_pipes_gdf


def generate_risk_units_by_pipe_road(matched_pipes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    生成风险评估单元
    逻辑：匹配到同一路段的所有管线 → 合并为一个风险单元
    """
    print("\n" + "=" * 80)
    print("步骤4：生成风险评估单元")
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
    valid_mask = matched_pipes_gdf.geometry.apply(is_geom_valid)
    invalid_count = (~valid_mask).sum()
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
            start_poi_called = group["matched_start_poi_called"].iloc[0] if "matched_start_poi_called" in group.columns else "否"
            end_poi_called = group["matched_end_poi_called"].iloc[0] if "matched_end_poi_called" in group.columns else "否"
            
            # 判断是否有POI信息
            has_poi = "是" if (start_poi != "" or end_poi != "") else "否"
            
            # 管线ID列表
            pipe_ids = ";".join(group["pipe_id"].unique().tolist())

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
                "pipe_ids": pipe_ids[:500] if len(pipe_ids) > 500 else pipe_ids
            })
            risk_unit_id_counter += 1
        except Exception as e:
            skipped_count += 1
            continue

    risk_units_gdf = gpd.GeoDataFrame(risk_units, crs=matched_pipes_gdf.crs)

    print(f"\n  📊 风险单元统计：")
    print(f"    - 风险单元总数：{len(risk_units_gdf):,} 个")
    if skipped_count > 0:
        print(f"    - 跳过无效分组：{skipped_count} 个")
    if len(risk_units_gdf) > 0:
        print(f"    - 平均每个单元管线数：{risk_units_gdf['total_pipe_count'].mean():.1f} 条")
        print(f"    - 平均管线长度：{risk_units_gdf['total_pipe_length_m'].mean():.1f} 米")
    
    # 显示示例
    if len(risk_units_gdf) > 0:
        print(f"\n  📋 风险单元命名示例（前3条）：")
        for i, row in risk_units_gdf.head(3).iterrows():
            print(f"    {i+1}. {row['risk_unit_name'][:80]}")
    
    print(f"  ✅ 步骤4完成")

    return risk_units_gdf


def main():
    """主函数"""
    print("=" * 80)
    print("风险评估单元划分工具（管道拆分+平行优先版）")
    print("=" * 80)
    
    print("\n📋 当前配置参数：")
    print(f"  - 节点合并容差：{NODE_MERGE_TOLERANCE} 米")
    print(f"  - 弯折点判断角度：{ANGLE_THRESHOLD} 度")
    print(f"  - 平行阈值：{PARALLEL_THRESHOLD} 度（夹角小于此值才算平行）")
    print(f"  - 匹配逻辑：先筛平行 → 再选最近")
    print(f"\n📋 高德API配置：")
    print(f"  - 启用POI命名：{USE_POI_NAMING}")
    print(f"  - POI搜索半径：{POI_SEARCH_RADII} 米（最大200m）")
    print(f"  - 最大调用次数：{MAX_POI_CALLS} 次")
    print(f"  - API Key：{AMAP_API_KEY[:8]}...（已隐藏）")

    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(exist_ok=True)

    try:
        # 加载数据
        roads_gdf = load_data(INPUT_ROAD_SHP)
        pipes_gdf = load_data(INPUT_PIPELINE_SHP)
        
        # 转换坐标系
        print("\n" + "=" * 80)
        print("转换为投影坐标系")
        print("=" * 80)
        roads_proj_gdf = roads_gdf.to_crs(PROJECTED_CRS)
        pipes_proj_gdf = pipes_gdf.to_crs(PROJECTED_CRS)
        print(f"  ✅ 坐标系转换完成")

        # ==================== 核心流程 ====================
        # 步骤1: 提取节点
        nodes_gdf = extract_valid_intersections(roads_proj_gdf)
        
        # 步骤2: 拆分道路
        split_roads_gdf = split_roads_by_valid_nodes(roads_proj_gdf, nodes_gdf)
        
        # 步骤2.5: 拆分管道（按管线交点和端点）
        split_pipes_gdf, pipe_nodes_gdf = split_pipelines(pipes_proj_gdf)
        
        # 步骤3: 匹配管线段和道路段（平行优先）
        matched_pipes_gdf = match_pipelines_to_road_segments(split_pipes_gdf, split_roads_gdf)
        
        # 步骤3.5: 收集管线相关的节点ID，只对这些节点调用POI
        print("\n" + "=" * 80)
        print("步骤3.5：识别管线相关节点")
        print("=" * 80)
        
        # 从匹配结果中提取所有涉及的节点ID
        pipeline_related_node_ids = set()
        pipeline_related_node_ids.update(matched_pipes_gdf["matched_start_node_id"].unique())
        pipeline_related_node_ids.update(matched_pipes_gdf["matched_end_node_id"].unique())
        
        print(f"  - 管线相关的节点数：{len(pipeline_related_node_ids):,} 个")
        print(f"  - 总节点数：{len(nodes_gdf):,} 个")
        print(f"  - 过滤比例：{(1 - len(pipeline_related_node_ids)/len(nodes_gdf))*100:.1f}% 的节点被跳过")
        
        # 只对管线相关节点调用POI
        nodes_gdf = enhance_nodes_with_poi(nodes_gdf, target_node_ids=pipeline_related_node_ids)
        
        # 步骤3.6: 更新道路段和匹配结果的名称
        print("\n" + "=" * 80)
        print("步骤3.6：更新名称（含POI）")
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
        matched_pipes_gdf["matched_start_poi_called"] = matched_pipes_gdf["matched_start_node_id"].map(node_poi_called_map).fillna("否")
        matched_pipes_gdf["matched_end_poi_called"] = matched_pipes_gdf["matched_end_node_id"].map(node_poi_called_map).fillna("否")
        
        matched_pipes_gdf["matched_road_segment_name"] = matched_pipes_gdf.apply(
            lambda r: f"{r['matched_start_node_name']}到{r['matched_end_node_name']}", axis=1
        )
        print(f"  ✅ 匹配结果名称已更新")
        
        # 步骤4: 生成风险单元
        risk_units_gdf = generate_risk_units_by_pipe_road(matched_pipes_gdf)

        # 转回经纬度
        print("\n" + "=" * 80)
        print("保存结果")
        print("=" * 80)
        nodes_gdf = nodes_gdf.to_crs("EPSG:4326")
        split_roads_gdf = split_roads_gdf.to_crs("EPSG:4326")
        matched_pipes_gdf = matched_pipes_gdf.to_crs("EPSG:4326")
        risk_units_gdf = risk_units_gdf.to_crs("EPSG:4326")
        
        if len(risk_units_gdf) > 0:
            risk_units_gdf["center_lon"] = risk_units_gdf.geometry.centroid.x
            risk_units_gdf["center_lat"] = risk_units_gdf.geometry.centroid.y
        
        # 保存SHP
        nodes_gdf.to_file(output_dir / OUTPUT_INTERSECTIONS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_INTERSECTIONS}")
        
        split_roads_gdf.to_file(output_dir / OUTPUT_SPLIT_ROADS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_SPLIT_ROADS}")
        
        # 保存拆分后的管线段
        split_pipes_gdf.to_file(output_dir / OUTPUT_SPLIT_PIPES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_SPLIT_PIPES}")
        
        # 保存管线节点（交点和端点）
        if len(pipe_nodes_gdf) > 0:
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
        
        valid_pipe_mask = matched_pipes_gdf.geometry.apply(is_valid_geom_simple)
        invalid_pipe_save = (~valid_pipe_mask).sum()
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
        invalid_risk_count = (~valid_risk_mask).sum()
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
            "distance_to_road_m", "angle_to_road_deg"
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
            "center_lon": "中心经度",
            "center_lat": "中心纬度"
        }
        risk_export_df = risk_export_df.rename(columns=column_rename)
        risk_export_df.to_csv(output_dir / OUTPUT_RISK_UNIT_EXCEL, index=False, encoding='utf-8-sig')
        print(f"  ✅ 已保存：{OUTPUT_RISK_UNIT_EXCEL}")

        print("\n" + "=" * 80)
        print("🎉 全部步骤执行完成！")
        print("=" * 80)
        
        # POI统计
        if USE_POI_NAMING:
            has_poi_count = len(risk_units_gdf[risk_units_gdf["has_poi"] == "是"])
            print(f"\n📊 POI覆盖统计：")
            print(f"  - 总风险单元数：{len(risk_units_gdf):,} 个")
            print(f"  - 有POI信息的单元：{has_poi_count:,} 个 ({has_poi_count/len(risk_units_gdf)*100:.1f}%)")
            print(f"  - 无POI信息的单元：{len(risk_units_gdf) - has_poi_count:,} 个")

    except Exception as e:
        print(f"\n❌ 程序执行失败：{str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()