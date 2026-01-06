# -*- coding: utf-8 -*-
"""
道路节点分割独立工具
====================
从道路原始数据生成节点，并分割道路

功能：
1. 提取路网有效节点（基于度数判断）
   - 度=1：端点（保留）
   - 度>=3：交叉点（保留）
   - 度=2：判断角度，方向差异大才是交叉点，否则是弯折点（过滤）
2. 按节点拆分道路，生成带唯一ID的道路段

输出：
- 原始道路shapefile
- 节点shapefile
- 分割后道路shapefile
- 可视化HTML
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString, box
from shapely.ops import linemerge
import numpy as np
from pathlib import Path
import warnings
import json

warnings.filterwarnings('ignore')

# ==================== 配置参数 ====================
# === 输入输出 ===
INPUT_ROAD = r"C:\Users\28547\Desktop\曲靖市道路信息\曲靖市道路信息.shp"  # 输入道路文件
OUTPUT_DIR = r"C:\Users\28547\Desktop"  # 输出目录

# === 节点提取参数 ===
NODE_MERGE_TOLERANCE = 2.0  # 节点合并容差（米）- 距离小于此值的端点合并为一个节点
ANGLE_THRESHOLD = 30  # 弯折点判断角度阈值（度）- 方向变化小于此角度的是弯折点，过滤掉
SIMPLIFY_TOLERANCE = 2.0  # 道路简化容差（米）- 用于预处理道路几何

# 投影坐标系
PROJECTED_CRS = "EPSG:32648"

# 输出文件名
OUTPUT_ORIGINAL = "原始道路.shp"
OUTPUT_NODES = "道路节点.shp"
OUTPUT_SPLIT_ROADS = "分割后道路.shp"
OUTPUT_VISUALIZATION = "道路节点分割可视化.html"


# ==================== 配置参数结束 ====================


# ==================== 公共工具类和函数 ====================
class UnionFind:
    """并查集，用于聚类"""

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


def is_same_direction(v1, v2, threshold=30):
    """判断两个向量是否同向（考虑正反方向）"""
    if v1 is None or v2 is None:
        return False
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    dot = max(-1, min(1, dot))
    angle = np.degrees(np.arccos(abs(dot)))
    return angle < threshold


def get_valid_string(row, field):
    """从行中获取有效的字符串值"""
    if field not in row.index:
        return None
    val = row[field]
    if pd.isna(val):
        return None
    val = str(val).strip()
    if val in ['', 'None', 'nan', 'null', 'NULL', 'NaN']:
        return None
    return val


# ==================== 公共工具类和函数结束 ====================


def extract_valid_intersections(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    精确提取节点（基于度数判断）：
    - 度=1：端点（保留）
    - 度>=3：交叉点（保留）
    - 度=2：判断角度，方向差异大才是交叉点，否则是弯折点（过滤）
    """
    print("\n" + "=" * 70)
    print("步骤1：提取节点（基于度数判断，精确过滤弯折点）")
    print("=" * 70)

    # ==================== 辅助函数 ====================
    def simplify_road(geom, tolerance=SIMPLIFY_TOLERANCE):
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
    print(f"    - 有名道路：{named_count:,} 条 ({named_count / len(roads_gdf) * 100:.1f}%)")
    print(f"    - 无名道路：{unnamed_count:,} 条 ({unnamed_count / len(roads_gdf) * 100:.1f}%)")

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
            dist = np.sqrt((pt[0] - pt2[0]) ** 2 + (pt[1] - pt2[1]) ** 2)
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

        # 生成节点名称
        if node_type == "交叉点":
            if len(real_road_names) >= 2:
                node_name = f"{real_road_names[0]}与{real_road_names[1]}交叉口"
            elif len(real_road_names) == 1:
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
    nodes_gdf["node_id"] = [f"{row['node_type'][:2]}{i + 1:04d}" for i, row in nodes_gdf.iterrows()]

    print(f"  ✅ 步骤1完成：提取到 {len(nodes_gdf):,} 个有效节点")
    return nodes_gdf


def split_roads_by_valid_nodes(roads_gdf: gpd.GeoDataFrame, nodes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """按有效节点拆分道路"""
    print("\n" + "=" * 70)
    print("步骤2：按有效节点拆分道路")
    print("=" * 70)

    # 构建节点坐标映射
    node_info_map = {}
    for _, row in nodes_gdf.iterrows():
        coord_key = (round(row.geometry.x, 3), round(row.geometry.y, 3))
        node_info_map[coord_key] = {
            "node_id": row["node_id"],
            "node_name": row["node_name"]
        }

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
            line_bbox[0] - NODE_MERGE_TOLERANCE:line_bbox[2] + NODE_MERGE_TOLERANCE,
            line_bbox[1] - NODE_MERGE_TOLERANCE:line_bbox[3] + NODE_MERGE_TOLERANCE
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

            segment_data = {
                "geometry": segment_geom,
                "road_segment_id": f"ROAD_SEG_{segment_id_counter:06d}",
                "original_road_name": road_name,
                "segment_name": segment_name,
                "start_node_id": start_node["node_id"],
                "end_node_id": end_node["node_id"],
                "start_node_name": start_node["node_name"],
                "end_node_name": end_node["node_name"],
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


def generate_visualization_html(output_path, original_roads_gdf, nodes_gdf, split_roads_gdf):
    """生成可视化HTML"""
    print("\n" + "=" * 70)
    print("生成可视化界面")
    print("=" * 70)

    layers_data = {}
    center_lat, center_lon = 25.5, 103.8

    def gdf_to_geojson(gdf, max_features=5000):
        if gdf is None or len(gdf) == 0:
            return None

        gdf_wgs84 = gdf.to_crs("EPSG:4326")
        if len(gdf_wgs84) > max_features:
            gdf_wgs84 = gdf_wgs84.head(max_features)
        gdf_wgs84 = gdf_wgs84[gdf_wgs84.geometry.notna() & ~gdf_wgs84.geometry.is_empty]

        if len(gdf_wgs84) == 0:
            return None

        features = []
        for idx, row in gdf_wgs84.iterrows():
            try:
                geom = row.geometry
                if geom is None or geom.is_empty:
                    continue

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

    if original_roads_gdf is not None and len(original_roads_gdf) > 0:
        original_json = gdf_to_geojson(original_roads_gdf)
        if original_json:
            layers_data["original"] = original_json
            bounds = original_roads_gdf.to_crs("EPSG:4326").total_bounds
            center_lon = (bounds[0] + bounds[2]) / 2
            center_lat = (bounds[1] + bounds[3]) / 2
        print(f"  ✓ 原始道路：{len(original_roads_gdf):,} 条")

    if nodes_gdf is not None and len(nodes_gdf) > 0:
        nodes_json = gdf_to_geojson(nodes_gdf)
        if nodes_json:
            layers_data["nodes"] = nodes_json
        print(f"  ✓ 道路节点：{len(nodes_gdf):,} 个")

    if split_roads_gdf is not None and len(split_roads_gdf) > 0:
        split_json = gdf_to_geojson(split_roads_gdf)
        if split_json:
            layers_data["split"] = split_json
        print(f"  ✓ 分割后道路：{len(split_roads_gdf):,} 条")

    # 统计信息
    endpoint_count = len(nodes_gdf[nodes_gdf["node_type"] == "端点"]) if nodes_gdf is not None else 0
    intersection_count = len(nodes_gdf[nodes_gdf["node_type"] == "交叉点"]) if nodes_gdf is not None else 0

    stats_info = {
        "original_count": len(original_roads_gdf) if original_roads_gdf is not None else 0,
        "node_count": len(nodes_gdf) if nodes_gdf is not None else 0,
        "endpoint_count": endpoint_count,
        "intersection_count": intersection_count,
        "split_count": len(split_roads_gdf) if split_roads_gdf is not None else 0,
        "total_length": split_roads_gdf[
            "segment_length_m"].sum() if split_roads_gdf is not None and "segment_length_m" in split_roads_gdf.columns else 0
    }

    html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>道路节点分割可视化</title>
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
        }}
        .info-panel h3 {{ margin-bottom: 10px; color: #333; }}
        .stats {{ font-size: 13px; color: #666; margin-bottom: 15px; }}
        .stats div {{ margin: 5px 0; }}
        .stats .highlight {{ color: #2980b9; font-weight: bold; }}
        .filter-section {{ margin-top: 15px; padding-top: 15px; border-top: 1px solid #eee; }}
        .filter-section label {{ display: block; margin: 8px 0; font-size: 13px; cursor: pointer; }}
        .legend {{ margin-top: 15px; }}
        .legend-item {{ display: flex; align-items: center; margin: 5px 0; font-size: 12px; }}
        .legend-color {{ width: 25px; height: 4px; margin-right: 8px; }}
        .legend-circle {{ width: 12px; height: 12px; border-radius: 50%; margin-right: 8px; }}
        .detail-panel {{
            position: absolute; top: 10px; left: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 380px; display: none;
        }}
        .detail-panel h4 {{ margin-bottom: 10px; display: flex; justify-content: space-between; }}
        .detail-panel .close-btn {{ cursor: pointer; color: #999; }}
        .detail-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        .detail-table td {{ padding: 5px 8px; border-bottom: 1px solid #eee; }}
        .detail-table td:first-child {{ font-weight: bold; color: #666; width: 100px; }}
    </style>
</head>
<body>
    <div id="map"></div>
    <div class="info-panel">
        <h3>🛣️ 道路节点分割可视化</h3>
        <div class="stats">
            <div>📊 <strong>统计信息</strong></div>
            <div>原始道路：{stats_info["original_count"]:,} 条</div>
            <div>节点总数：<span class="highlight">{stats_info["node_count"]:,} 个</span></div>
            <div style="padding-left:20px;">- 端点：{stats_info["endpoint_count"]:,} 个</div>
            <div style="padding-left:20px;">- 交叉点：{stats_info["intersection_count"]:,} 个</div>
            <div>分割后道路：<span class="highlight">{stats_info["split_count"]:,} 条</span></div>
            <div>总长度：{stats_info["total_length"]:,.0f} 米</div>
        </div>
        <div class="filter-section">
            <strong>图层控制</strong>
            <label><input type="checkbox" id="layer-original"> 🔵 原始道路（蓝色）</label>
            <label><input type="checkbox" id="layer-split" checked> 🟢 分割后道路（绿色）</label>
            <label><input type="checkbox" id="layer-nodes" checked> 🔴 道路节点</label>
        </div>
        <div class="legend">
            <strong>图例</strong>
            <div class="legend-item"><div class="legend-color" style="background:#3498db"></div>原始道路</div>
            <div class="legend-item"><div class="legend-color" style="background:#27ae60"></div>分割后道路</div>
            <div class="legend-item"><div class="legend-circle" style="background:#e74c3c"></div>端点</div>
            <div class="legend-item"><div class="legend-circle" style="background:#9b59b6"></div>交叉点</div>
            <div class="legend-item"><div class="legend-color" style="background:#00ff00; height:6px"></div>选中高亮</div>
        </div>
        <div style="margin-top:15px; font-size:11px; color:#999;">💡 点击道路或节点查看详情</div>
    </div>
    <div class="detail-panel" id="detailPanel">
        <h4><span>📋 详细信息</span><span class="close-btn" onclick="closeDetail()">✕</span></h4>
        <div id="detailContent"></div>
    </div>
    <script>
        var PI = 3.1415926535897932384626;
        var a = 6378245.0;
        var ee = 0.00669342162296594323;
        function outOfChina(lng, lat) {{ return (lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271); }}
        function transformLat(x, y) {{
            var ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x));
            ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
            ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0;
            ret += (160.0 * Math.sin(y / 12.0 * PI) + 320 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0;
            return ret;
        }}
        function transformLng(x, y) {{
            var ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x));
            ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
            ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0;
            ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0;
            return ret;
        }}
        function wgs84ToGcj02(lng, lat) {{
            if (outOfChina(lng, lat)) return [lng, lat];
            var dLat = transformLat(lng - 105.0, lat - 35.0);
            var dLng = transformLng(lng - 105.0, lat - 35.0);
            var radLat = lat / 180.0 * PI;
            var magic = Math.sin(radLat);
            magic = 1 - ee * magic * magic;
            var sqrtMagic = Math.sqrt(magic);
            dLat = (dLat * 180.0) / ((a * (1 - ee)) / (magic * sqrtMagic) * PI);
            dLng = (dLng * 180.0) / (a / sqrtMagic * Math.cos(radLat) * PI);
            return [lng + dLng, lat + dLat];
        }}
        function convertGeoJSON(geojson) {{
            if (!geojson || !geojson.features) return geojson;
            geojson.features.forEach(function(feature) {{
                if (feature.geometry) convertGeometry(feature.geometry);
            }});
            return geojson;
        }}
        function convertGeometry(geom) {{
            if (geom.type === 'Point') {{
                var converted = wgs84ToGcj02(geom.coordinates[0], geom.coordinates[1]);
                geom.coordinates = converted;
            }} else if (geom.type === 'LineString') {{
                geom.coordinates = geom.coordinates.map(function(coord) {{
                    return wgs84ToGcj02(coord[0], coord[1]);
                }});
            }} else if (geom.type === 'MultiLineString') {{
                geom.coordinates = geom.coordinates.map(function(ring) {{
                    return ring.map(function(coord) {{
                        return wgs84ToGcj02(coord[0], coord[1]);
                    }});
                }});
            }}
        }}
        var centerConverted = wgs84ToGcj02({center_lon}, {center_lat});
        var map = L.map('map').setView([centerConverted[1], centerConverted[0]], 14);
        L.tileLayer('https://webrd0{{s}}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={{x}}&y={{y}}&z={{z}}', {{
            subdomains: ['1', '2', '3', '4'], attribution: '© 高德地图'
        }}).addTo(map);
        var layersData = {json.dumps(layers_data)};
        var layers = {{}};
        var selectedLayer = null;

        function closeDetail() {{
            document.getElementById('detailPanel').style.display = 'none';
            if (selectedLayer) {{
                if (selectedLayer._originalStyle) selectedLayer.setStyle(selectedLayer._originalStyle);
                else if (selectedLayer._originalRadius) {{
                    selectedLayer.setRadius(selectedLayer._originalRadius);
                    selectedLayer.setStyle({{fillColor: selectedLayer._originalColor, color: selectedLayer._originalColor}});
                }}
                selectedLayer = null;
            }}
        }}

        function showDetail(props, type) {{
            var html = '<table class="detail-table">';

            if (type === 'original') {{
                html += '<tr><td colspan="2" style="background:#eef; color:#2980b9;">原始道路</td></tr>';
            }} else if (type === 'split') {{
                html += '<tr><td colspan="2" style="background:#efe; color:#27ae60;">分割后道路</td></tr>';
                if (props.road_segment_id) html += '<tr><td>路段ID</td><td>' + props.road_segment_id + '</td></tr>';
                if (props.original_road_name) html += '<tr><td>原道路名</td><td>' + props.original_road_name + '</td></tr>';
                if (props.segment_name) html += '<tr><td>路段名称</td><td>' + props.segment_name + '</td></tr>';
                if (props.start_node_name) html += '<tr><td>起点</td><td>' + props.start_node_name + '</td></tr>';
                if (props.end_node_name) html += '<tr><td>终点</td><td>' + props.end_node_name + '</td></tr>';
                if (props.segment_length_m) html += '<tr><td>长度</td><td>' + props.segment_length_m.toFixed(1) + ' 米</td></tr>';
            }} else if (type === 'node') {{
                var nodeColor = props.node_type === '端点' ? '#c0392b' : '#8e44ad';
                html += '<tr><td colspan="2" style="background:' + (props.node_type === '端点' ? '#fee' : '#fef') + '; color:' + nodeColor + ';">道路节点 - ' + props.node_type + '</td></tr>';
                if (props.node_id) html += '<tr><td>节点ID</td><td>' + props.node_id + '</td></tr>';
                if (props.node_name) html += '<tr><td>节点名称</td><td>' + props.node_name + '</td></tr>';
                if (props.node_type) html += '<tr><td>节点类型</td><td>' + props.node_type + '</td></tr>';
                if (props.degree) html += '<tr><td>度数</td><td>' + props.degree + '</td></tr>';
                if (props.real_road_names) html += '<tr><td>相关道路</td><td>' + props.real_road_names + '</td></tr>';
            }}

            html += '</table>';
            document.getElementById('detailContent').innerHTML = html;
            document.getElementById('detailPanel').style.display = 'block';
        }}

        function onLineClick(e, type, originalStyle) {{
            var layer = e.target;
            if (selectedLayer) {{
                if (selectedLayer._originalStyle) selectedLayer.setStyle(selectedLayer._originalStyle);
                else if (selectedLayer._originalRadius) {{
                    selectedLayer.setRadius(selectedLayer._originalRadius);
                    selectedLayer.setStyle({{fillColor: selectedLayer._originalColor, color: selectedLayer._originalColor}});
                }}
            }}
            layer._originalStyle = originalStyle;
            layer.setStyle({{ color: '#00ff00', weight: 6, opacity: 1 }});
            selectedLayer = layer;
            showDetail(layer.feature.properties, type);
        }}

        function onNodeClick(e, originalColor, originalRadius) {{
            var layer = e.target;
            if (selectedLayer) {{
                if (selectedLayer._originalStyle) selectedLayer.setStyle(selectedLayer._originalStyle);
                else if (selectedLayer._originalRadius) {{
                    selectedLayer.setRadius(selectedLayer._originalRadius);
                    selectedLayer.setStyle({{fillColor: selectedLayer._originalColor, color: selectedLayer._originalColor}});
                }}
            }}
            layer._originalColor = originalColor;
            layer._originalRadius = originalRadius;
            layer.setRadius(12);
            layer.setStyle({{ fillColor: '#00ff00', color: '#00ff00' }});
            selectedLayer = layer;
            showDetail(layer.feature.properties, 'node');
        }}

        // 原始道路
        if (layersData.original) {{
            var originalData = convertGeoJSON(JSON.parse(layersData.original));
            var originalStyle = {{ color: '#3498db', weight: 3, opacity: 0.7 }};
            layers.original = L.geoJSON(originalData, {{
                style: originalStyle,
                onEachFeature: function(f, l) {{
                    l.on('click', function(e) {{ onLineClick(e, 'original', originalStyle); }});
                    l.on('mouseover', function() {{ if (l !== selectedLayer) l.setStyle({{weight: 5}}); }});
                    l.on('mouseout', function() {{ if (l !== selectedLayer) l.setStyle(originalStyle); }});
                }}
            }});
        }}

        // 分割后道路
        if (layersData.split) {{
            var splitData = convertGeoJSON(JSON.parse(layersData.split));
            var splitStyle = {{ color: '#27ae60', weight: 3, opacity: 0.9 }};
            layers.split = L.geoJSON(splitData, {{
                style: splitStyle,
                onEachFeature: function(f, l) {{
                    l.on('click', function(e) {{ onLineClick(e, 'split', splitStyle); }});
                    l.on('mouseover', function() {{ if (l !== selectedLayer) l.setStyle({{weight: 5}}); }});
                    l.on('mouseout', function() {{ if (l !== selectedLayer) l.setStyle(splitStyle); }});
                }}
            }});
            layers.split.addTo(map);
        }}

        // 节点
        if (layersData.nodes) {{
            var nodesData = convertGeoJSON(JSON.parse(layersData.nodes));
            layers.nodes = L.geoJSON(nodesData, {{
                pointToLayer: function(feature, latlng) {{
                    var color = feature.properties.node_type === '端点' ? '#e74c3c' : '#9b59b6';
                    var radius = feature.properties.node_type === '端点' ? 6 : 8;
                    return L.circleMarker(latlng, {{
                        radius: radius,
                        fillColor: color,
                        color: color,
                        weight: 2,
                        opacity: 1,
                        fillOpacity: 0.8
                    }});
                }},
                onEachFeature: function(f, l) {{
                    var color = f.properties.node_type === '端点' ? '#e74c3c' : '#9b59b6';
                    var radius = f.properties.node_type === '端点' ? 6 : 8;
                    l.on('click', function(e) {{ onNodeClick(e, color, radius); }});
                    l.on('mouseover', function() {{ if (l !== selectedLayer) l.setRadius(radius + 3); }});
                    l.on('mouseout', function() {{ if (l !== selectedLayer) l.setRadius(radius); }});
                }}
            }});
            layers.nodes.addTo(map);
        }}

        // 图层控制
        document.getElementById('layer-original').onchange = function() {{
            if (this.checked && layers.original) map.addLayer(layers.original);
            else if (layers.original) map.removeLayer(layers.original);
        }};
        document.getElementById('layer-split').onchange = function() {{
            if (this.checked && layers.split) map.addLayer(layers.split);
            else if (layers.split) map.removeLayer(layers.split);
        }};
        document.getElementById('layer-nodes').onchange = function() {{
            if (this.checked && layers.nodes) map.addLayer(layers.nodes);
            else if (layers.nodes) map.removeLayer(layers.nodes);
        }};

        map.on('click', function(e) {{
            if (!e.originalEvent.target.closest('.leaflet-interactive')) {{ closeDetail(); }}
        }});

        if (layers.split) {{ map.fitBounds(layers.split.getBounds().pad(0.1)); }}
        else if (layers.original) {{ map.fitBounds(layers.original.getBounds().pad(0.1)); }}
    </script>
</body>
</html>
'''

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"\n  ✅ 可视化文件已生成：{output_path}")
    print(f"  💡 双击打开即可在浏览器中查看")


def main():
    """主函数"""
    print("=" * 70)
    print("道路节点分割独立工具")
    print("=" * 70)

    print(f"\n📂 输入文件：{INPUT_ROAD}")
    print(f"📂 输出目录：{OUTPUT_DIR}")
    print(f"\n📋 配置参数：")
    print(f"  - 节点合并容差：{NODE_MERGE_TOLERANCE} 米")
    print(f"  - 弯折点判断角度：{ANGLE_THRESHOLD} 度")
    print(f"  - 道路简化容差：{SIMPLIFY_TOLERANCE} 米")

    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 1. 读取数据
        print("\n" + "=" * 70)
        print("读取道路数据")
        print("=" * 70)

        roads_gdf = gpd.read_file(INPUT_ROAD)
        print(f"  读取了 {len(roads_gdf):,} 条道路")
        print(f"  原始坐标系：{roads_gdf.crs}")

        if roads_gdf.crs is None:
            roads_gdf.set_crs("EPSG:4326", inplace=True)

        roads_proj = roads_gdf.to_crs(PROJECTED_CRS)
        print(f"  投影坐标系：{PROJECTED_CRS}")

        # 2. 提取节点
        nodes_gdf = extract_valid_intersections(roads_proj)

        # 3. 分割道路
        split_roads_gdf = split_roads_by_valid_nodes(roads_proj, nodes_gdf)

        # 4. 保存结果
        print("\n" + "=" * 70)
        print("保存结果")
        print("=" * 70)

        roads_proj.to_file(output_dir / OUTPUT_ORIGINAL, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_ORIGINAL}")

        nodes_gdf.to_file(output_dir / OUTPUT_NODES, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_NODES}")

        split_roads_gdf.to_file(output_dir / OUTPUT_SPLIT_ROADS, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_SPLIT_ROADS}")

        # 5. 生成可视化
        generate_visualization_html(
            output_dir / OUTPUT_VISUALIZATION,
            roads_proj,
            nodes_gdf,
            split_roads_gdf
        )

        print("\n" + "=" * 70)
        print("✅ 全部完成！")
        print("=" * 70)

    except Exception as e:
        print(f"\n❌ 程序执行失败：{str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()