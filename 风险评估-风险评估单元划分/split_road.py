# -*- coding: utf-8 -*-
"""
道路管线采样分割工具
====================
只处理管线附近的道路，进行采样、提取节点、分割

流程：
1. 读取管线和道路数据
2. 对管线进行采样
3. 筛选管线采样点200m范围内的道路
4. 对筛选出的道路进行：
   - 在交叉点处打断
   - 提取节点（端点、交叉点）
   - 沿道路采样
   - 分割道路段
5. 输出结果和可视化

输出：
- 管线采样点.shp
- 相关道路.shp（管线附近的道路）
- 道路节点.shp
- 道路采样点.shp
- 分割后道路.shp
- 可视化HTML
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString, MultiPoint, box
from shapely.ops import linemerge, substring
from shapely import STRtree
import numpy as np
from pathlib import Path
import warnings
import json

warnings.filterwarnings('ignore')

# ==================== 配置参数 ====================
# === 输入输出 ===
INPUT_ROAD_SHP = r"C:\Users\28547\Desktop\曲靖市道路信息\曲靖市道路信息.shp"
INPUT_PIPELINE_SHP = r"C:\Users\28547\Desktop\曲靖燃气管线_所有信息.json"
OUTPUT_DIR = r"C:\Users\28547\Desktop"

# === 管线采样参数 ===
PIPELINE_SAMPLE_INTERVAL = 50.0  # 管线采样间隔（米）
PIPELINE_BUFFER_DIST = 200.0  # 管线缓冲区距离（米），只处理此范围内的道路

# === 道路采样参数 ===
ROAD_SAMPLE_INTERVAL = 30.0  # 道路采样间隔（米）
MIN_ROAD_SAMPLE_INTERVAL = 10.0  # 最小采样间隔（米）

# === 节点参数 ===
NODE_MERGE_TOLERANCE = 2.0  # 节点合并容差（米）
ANGLE_THRESHOLD = 30  # 弯折点判断角度（度）

# 投影坐标系
PROJECTED_CRS = "EPSG:32648"

# 输出文件名
OUTPUT_PIPELINE_SAMPLES = "管线采样点.shp"
OUTPUT_RELATED_ROADS = "相关道路.shp"
OUTPUT_BROKEN_ROADS = "打断后道路.shp"
OUTPUT_ROAD_NODES = "道路节点.shp"
OUTPUT_ROAD_SAMPLES = "道路采样点.shp"
OUTPUT_SPLIT_ROADS = "分割后道路.shp"
OUTPUT_VISUALIZATION = "道路管线采样可视化.html"


# ==================== 配置参数结束 ====================


# ==================== 公共工具函数 ====================
class UnionFind:
    """并查集"""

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


def get_valid_string(row, field):
    """获取有效字符串"""
    if field not in row.index:
        return None
    val = row[field]
    if pd.isna(val):
        return None
    val = str(val).strip()
    if val in ['', 'None', 'nan', 'null', 'NULL', 'NaN']:
        return None
    return val


def get_direction_vector(line, at_start=True):
    """获取线段方向向量"""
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


def is_same_direction(v1, v2, threshold=30):
    """判断两向量是否同向"""
    if v1 is None or v2 is None:
        return False
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    dot = max(-1, min(1, dot))
    angle = np.degrees(np.arccos(abs(dot)))
    return angle < threshold


NAME_FIELDS = ['road_name', 'NAME', 'name', 'Name', '道路名称', '道路名', '路名',
               'NAME_CHN', 'ROAD_NAME', 'RoadName', 'street', 'STREET',
               'FNAME', 'fname', 'ENTINAME', 'display_name', 'mc', 'MC', 'road']


def get_road_name(row, idx):
    """获取道路名称"""
    for field in NAME_FIELDS:
        val = get_valid_string(row, field)
        if val and not val.startswith("无名道路_"):
            return val
    return f"无名道路_{idx:06d}"


# ==================== 公共工具函数结束 ====================


def sample_pipelines(pipes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    对管线进行采样
    """
    print("\n" + "=" * 70)
    print("步骤1：管线采样")
    print("=" * 70)

    sample_points = []
    point_id = 1

    print(f"  采样间隔：{PIPELINE_SAMPLE_INTERVAL} 米")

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
            n_samples = max(1, int(length / PIPELINE_SAMPLE_INTERVAL))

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

    sample_gdf = gpd.GeoDataFrame(sample_points, crs=pipes_gdf.crs)

    print(f"  ✅ 生成 {len(sample_gdf):,} 个管线采样点")
    return sample_gdf


def filter_roads_near_pipelines(roads_gdf: gpd.GeoDataFrame, pipe_samples_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    筛选管线采样点附近的道路
    """
    print("\n" + "=" * 70)
    print("步骤2：筛选管线附近的道路")
    print("=" * 70)

    print(f"  缓冲区距离：{PIPELINE_BUFFER_DIST} 米")
    print(f"  原始道路数：{len(roads_gdf):,} 条")

    # 创建管线采样点的联合缓冲区
    print("  正在创建缓冲区...")
    buffer_union = pipe_samples_gdf.geometry.buffer(PIPELINE_BUFFER_DIST).unary_union

    # 筛选与缓冲区相交的道路
    print("  正在筛选道路...")
    related_roads = roads_gdf[roads_gdf.geometry.intersects(buffer_union)].copy()

    print(f"  ✅ 筛选出 {len(related_roads):,} 条相关道路 ({len(related_roads) / len(roads_gdf) * 100:.1f}%)")

    return related_roads


def break_roads_at_intersections(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    在道路交叉点处打断道路（优化版）
    """
    print("\n" + "=" * 70)
    print("步骤3：在道路交叉点处打断")
    print("=" * 70)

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


def extract_road_nodes(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    提取道路节点并命名
    节点命名规则：
    - 交叉点：XX路与YY路交叉口
    - 端点：XX路端点
    - 拐点：XX路拐点
    """
    print("\n" + "=" * 70)
    print("步骤4：提取道路节点")
    print("=" * 70)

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

        # 过滤掉自动生成的无名道路名
        if road_name.startswith("无名道路_"):
            road_name = ""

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
    print(f"  正在合并邻近端点（容差：{NODE_MERGE_TOLERANCE}米）...")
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
        query_box = box(pt[0] - NODE_MERGE_TOLERANCE, pt[1] - NODE_MERGE_TOLERANCE,
                        pt[0] + NODE_MERGE_TOLERANCE, pt[1] + NODE_MERGE_TOLERANCE)
        candidates = list(sindex.query(query_box, predicate='intersects'))

        for j in candidates:
            if j <= i:
                continue
            pt2 = point_list[j]
            dist = np.sqrt((pt[0] - pt2[0]) ** 2 + (pt[1] - pt2[1]) ** 2)
            if dist <= NODE_MERGE_TOLERANCE:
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
    counters = {"交叉": 1, "端点": 1, "拐点": 1}

    for root_idx, data in merged_points.items():
        connections = data["connections"]
        coords = data["coords"]
        degree = len(connections)

        center_x = np.mean([c[0] for c in coords])
        center_y = np.mean([c[1] for c in coords])
        center_point = Point(center_x, center_y)

        # 收集有效道路名（不含无名道路）
        road_names_list = []
        for c in connections:
            rn = c.get('road_name', '')
            if rn and rn not in road_names_list:
                road_names_list.append(rn)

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

            if is_same_direction(dir1, dir2, ANGLE_THRESHOLD):
                node_type = "弯折点"
                stats["弯折点"] += 1
                continue  # 跳过弯折点，不保存
            else:
                node_type = "拐点"
                stats["拐点"] += 1

        # 生成节点名称
        if node_type == "交叉点":
            if len(road_names_list) >= 2:
                # 取前两个道路名
                node_name = f"{road_names_list[0]}与{road_names_list[1]}交叉口"
            elif len(road_names_list) == 1:
                node_name = f"{road_names_list[0]}交叉口"
            else:
                node_name = f"交叉口{counters['交叉']:04d}"
                counters['交叉'] += 1
        elif node_type == "端点":
            if road_names_list:
                node_name = f"{road_names_list[0]}端点"
            else:
                node_name = f"端点{counters['端点']:04d}"
                counters['端点'] += 1
        else:  # 拐点
            if road_names_list:
                node_name = f"{road_names_list[0]}拐点"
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
        return gpd.GeoDataFrame(columns=["geometry", "node_name", "node_type"], crs=roads_gdf.crs)

    nodes_gdf = gpd.GeoDataFrame(nodes, crs=roads_gdf.crs)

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


def sample_roads(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    对道路进行采样（在原始相关道路上采样，不是打断后的）
    """
    print("\n" + "=" * 70)
    print("步骤5：道路采样")
    print("=" * 70)

    sample_points = []
    point_id = 1

    print(f"  基础采样间隔：{ROAD_SAMPLE_INTERVAL} 米")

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
                interval = max(MIN_ROAD_SAMPLE_INTERVAL, length / 3)
            elif length < 100:
                interval = 20
            elif length < 300:
                interval = 30
            else:
                interval = ROAD_SAMPLE_INTERVAL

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
        return gpd.GeoDataFrame(columns=["geometry", "sample_id"], crs=roads_gdf.crs)

    sample_gdf = gpd.GeoDataFrame(sample_points, crs=roads_gdf.crs)

    print(f"  ✅ 步骤5完成：{len(sample_gdf):,} 个道路采样点")
    return sample_gdf


def create_road_segments(broken_roads_gdf: gpd.GeoDataFrame, nodes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    创建道路段，连接节点，并命名为"XX节点到YY节点"
    """
    print("\n" + "=" * 70)
    print("步骤6：创建道路段并命名")
    print("=" * 70)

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
    search_tol = NODE_MERGE_TOLERANCE * 3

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
            "segment_id": f"SEG_{segment_id:06d}",
            "segment_name": segment_name,  # 关键：段命名
            "road_id": road_id,
            "road_name": road_name,
            "start_node_id": start_node["node_id"] if start_node else "",
            "end_node_id": end_node["node_id"] if end_node else "",
            "start_node_name": start_name,
            "end_node_name": end_name,
            "length_m": round(geom.length, 1),
            "match_status": match_status
        })
        segment_id += 1

    if not segments:
        return gpd.GeoDataFrame(columns=["geometry", "segment_id", "segment_name"], crs=broken_roads_gdf.crs)

    segments_gdf = gpd.GeoDataFrame(segments, crs=broken_roads_gdf.crs)

    print(f"\n  📊 匹配统计：")
    print(f"    完全匹配：{matched:,} 条 ({matched / len(segments) * 100:.1f}%)")
    print(f"    部分匹配：{partial:,} 条")
    print(f"    未匹配：{unmatched:,} 条")
    print(f"    总长度：{segments_gdf['length_m'].sum():,.0f} 米")
    print(f"  ✅ 步骤6完成：{len(segments_gdf):,} 条道路段")
    return segments_gdf


def generate_visualization_html(output_path, pipe_samples_gdf, road_samples_gdf, nodes_gdf, segments_gdf,
                                related_roads_gdf):
    """生成可视化HTML"""
    print("\n" + "=" * 70)
    print("生成可视化")
    print("=" * 70)

    layers_data = {}
    center_lat, center_lon = 25.5, 103.8

    def gdf_to_geojson(gdf, max_features=8000):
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

    # 管线采样点
    if pipe_samples_gdf is not None and len(pipe_samples_gdf) > 0:
        data = gdf_to_geojson(pipe_samples_gdf)
        if data:
            layers_data["pipe_samples"] = data
            bounds = pipe_samples_gdf.to_crs("EPSG:4326").total_bounds
            center_lon = (bounds[0] + bounds[2]) / 2
            center_lat = (bounds[1] + bounds[3]) / 2
        print(f"  ✓ 管线采样点：{len(pipe_samples_gdf):,}")

    # 道路采样点
    if road_samples_gdf is not None and len(road_samples_gdf) > 0:
        data = gdf_to_geojson(road_samples_gdf, max_features=15000)
        if data:
            layers_data["road_samples"] = data
        print(f"  ✓ 道路采样点：{len(road_samples_gdf):,}")

    # 节点
    if nodes_gdf is not None and len(nodes_gdf) > 0:
        data = gdf_to_geojson(nodes_gdf)
        if data:
            layers_data["nodes"] = data
        print(f"  ✓ 道路节点：{len(nodes_gdf):,}")

    # 道路段
    if segments_gdf is not None and len(segments_gdf) > 0:
        data = gdf_to_geojson(segments_gdf)
        if data:
            layers_data["segments"] = data
        print(f"  ✓ 道路段：{len(segments_gdf):,}")

    # 相关道路
    if related_roads_gdf is not None and len(related_roads_gdf) > 0:
        data = gdf_to_geojson(related_roads_gdf)
        if data:
            layers_data["related_roads"] = data
        print(f"  ✓ 相关道路：{len(related_roads_gdf):,}")

    stats = {
        "pipe_samples": len(pipe_samples_gdf) if pipe_samples_gdf is not None else 0,
        "road_samples": len(road_samples_gdf) if road_samples_gdf is not None else 0,
        "nodes": len(nodes_gdf) if nodes_gdf is not None else 0,
        "segments": len(segments_gdf) if segments_gdf is not None else 0,
        "related_roads": len(related_roads_gdf) if related_roads_gdf is not None else 0,
    }

    html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>道路管线采样可视化</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", sans-serif; }}
        #map {{ width: 100%; height: 100vh; }}
        .panel {{
            position: absolute; top: 10px; right: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 380px;
            max-height: 90vh; overflow-y: auto;
        }}
        .panel h3 {{ margin-bottom: 10px; color: #333; }}
        .stats {{ font-size: 13px; color: #666; margin-bottom: 15px; }}
        .stats div {{ margin: 4px 0; }}
        .filter-section {{ margin-top: 10px; padding-top: 10px; border-top: 1px solid #eee; }}
        .filter-section label {{ display: block; margin: 5px 0; font-size: 13px; cursor: pointer; }}
        .legend {{ margin-top: 10px; }}
        .legend-item {{ display: flex; align-items: center; margin: 4px 0; font-size: 12px; }}
        .legend-color {{ width: 20px; height: 4px; margin-right: 8px; }}
        .legend-circle {{ width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; }}
        .detail-panel {{
            position: absolute; top: 10px; left: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 350px; display: none;
        }}
        .detail-panel h4 {{ margin-bottom: 10px; display: flex; justify-content: space-between; }}
        .close-btn {{ cursor: pointer; color: #999; }}
        .detail-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        .detail-table td {{ padding: 4px 6px; border-bottom: 1px solid #eee; }}
        .detail-table td:first-child {{ font-weight: bold; color: #666; width: 80px; }}
    </style>
</head>
<body>
    <div id="map"></div>
    <div class="panel">
        <h3>🛣️ 道路管线采样</h3>
        <div class="stats">
            <div>📊 <strong>统计</strong></div>
            <div>管线采样点：{stats["pipe_samples"]:,}</div>
            <div>相关道路：{stats["related_roads"]:,} 条</div>
            <div>道路节点：{stats["nodes"]:,}</div>
            <div>道路采样点：{stats["road_samples"]:,}</div>
            <div>道路段：{stats["segments"]:,}</div>
        </div>
        <div class="filter-section">
            <strong>图层</strong>
            <label><input type="checkbox" id="layer-pipe-samples" checked> 🔴 管线采样点</label>
            <label><input type="checkbox" id="layer-road-samples" checked> 🟡 道路采样点</label>
            <label><input type="checkbox" id="layer-nodes" checked> 🟣 道路节点</label>
            <label><input type="checkbox" id="layer-segments" checked> 🟢 道路段</label>
            <label><input type="checkbox" id="layer-related-roads"> 🔵 相关道路(原始)</label>
        </div>
        <div class="legend">
            <strong>图例</strong>
            <div class="legend-item"><div class="legend-circle" style="background:#e74c3c"></div>管线采样点</div>
            <div class="legend-item"><div class="legend-circle" style="background:#f1c40f"></div>道路采样点</div>
            <div class="legend-item"><div class="legend-circle" style="background:#9b59b6"></div>道路节点</div>
            <div class="legend-item"><div class="legend-color" style="background:#27ae60"></div>道路段</div>
            <div class="legend-item"><div class="legend-color" style="background:#3498db"></div>相关道路</div>
        </div>
    </div>
    <div class="detail-panel" id="detailPanel">
        <h4><span>详情</span><span class="close-btn" onclick="closeDetail()">✕</span></h4>
        <div id="detailContent"></div>
    </div>
    <script>
        var PI = 3.1415926535897932384626, a = 6378245.0, ee = 0.00669342162296594323;
        function outOfChina(lng,lat){{return lng<72.004||lng>137.8347||lat<0.8293||lat>55.8271;}}
        function transformLat(x,y){{var r=-100+2*x+3*y+.2*y*y+.1*x*y+.2*Math.sqrt(Math.abs(x));r+=(20*Math.sin(6*x*PI)+20*Math.sin(2*x*PI))*2/3;r+=(20*Math.sin(y*PI)+40*Math.sin(y/3*PI))*2/3;r+=(160*Math.sin(y/12*PI)+320*Math.sin(y*PI/30))*2/3;return r;}}
        function transformLng(x,y){{var r=300+x+2*y+.1*x*x+.1*x*y+.1*Math.sqrt(Math.abs(x));r+=(20*Math.sin(6*x*PI)+20*Math.sin(2*x*PI))*2/3;r+=(20*Math.sin(x*PI)+40*Math.sin(x/3*PI))*2/3;r+=(150*Math.sin(x/12*PI)+300*Math.sin(x/30*PI))*2/3;return r;}}
        function wgs84ToGcj02(lng,lat){{if(outOfChina(lng,lat))return[lng,lat];var dLat=transformLat(lng-105,lat-35),dLng=transformLng(lng-105,lat-35),radLat=lat/180*PI,magic=Math.sin(radLat);magic=1-ee*magic*magic;var sqrtMagic=Math.sqrt(magic);dLat=dLat*180/((a*(1-ee))/(magic*sqrtMagic)*PI);dLng=dLng*180/(a/sqrtMagic*Math.cos(radLat)*PI);return[lng+dLng,lat+dLat];}}
        function convertGeoJSON(g){{if(!g||!g.features)return g;g.features.forEach(function(f){{if(f.geometry)convertGeom(f.geometry);}});return g;}}
        function convertGeom(g){{if(g.type==='Point'){{var c=wgs84ToGcj02(g.coordinates[0],g.coordinates[1]);g.coordinates=c;}}else if(g.type==='LineString'){{g.coordinates=g.coordinates.map(function(c){{return wgs84ToGcj02(c[0],c[1]);}});}}else if(g.type==='MultiLineString'){{g.coordinates=g.coordinates.map(function(r){{return r.map(function(c){{return wgs84ToGcj02(c[0],c[1]);}});}});}}}}

        var center=wgs84ToGcj02({center_lon},{center_lat});
        var map=L.map('map').setView([center[1],center[0]],13);
        L.tileLayer('https://webrd0{{s}}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={{x}}&y={{y}}&z={{z}}',{{subdomains:['1','2','3','4'],attribution:'高德'}}).addTo(map);

        var layersData={json.dumps(layers_data)};
        var layers={{}};
        var selectedLayer=null;

        function closeDetail(){{document.getElementById('detailPanel').style.display='none';if(selectedLayer&&selectedLayer._reset)selectedLayer._reset();selectedLayer=null;}}
        function showDetail(p,t){{
            var h='<table class="detail-table">';
            for(var k in p){{if(p[k]!=='')h+='<tr><td>'+k+'</td><td>'+p[k]+'</td></tr>';}}
            h+='</table>';
            document.getElementById('detailContent').innerHTML=h;
            document.getElementById('detailPanel').style.display='block';
        }}

        // 相关道路
        if(layersData.related_roads){{
            var d=convertGeoJSON(JSON.parse(layersData.related_roads));
            var st={{color:'#3498db',weight:2,opacity:0.6}};
            layers.related_roads=L.geoJSON(d,{{style:st,onEachFeature:function(f,l){{l._reset=function(){{l.setStyle(st);}};l.on('click',function(){{if(selectedLayer&&selectedLayer._reset)selectedLayer._reset();l.setStyle({{color:'#00ff00',weight:5}});selectedLayer=l;showDetail(f.properties,'road');}});}}}});
        }}

        // 道路段
        if(layersData.segments){{
            var d=convertGeoJSON(JSON.parse(layersData.segments));
            var st={{color:'#27ae60',weight:3,opacity:0.9}};
            layers.segments=L.geoJSON(d,{{style:st,onEachFeature:function(f,l){{l._reset=function(){{l.setStyle(st);}};l.on('click',function(){{if(selectedLayer&&selectedLayer._reset)selectedLayer._reset();l.setStyle({{color:'#00ff00',weight:6}});selectedLayer=l;showDetail(f.properties,'segment');}});}}}});
            layers.segments.addTo(map);
        }}

        // 道路节点
        if(layersData.nodes){{
            var d=convertGeoJSON(JSON.parse(layersData.nodes));
            layers.nodes=L.geoJSON(d,{{pointToLayer:function(f,ll){{return L.circleMarker(ll,{{radius:6,fillColor:'#9b59b6',color:'#9b59b6',weight:2,fillOpacity:0.8}});}},onEachFeature:function(f,l){{l._reset=function(){{l.setRadius(6);l.setStyle({{fillColor:'#9b59b6',color:'#9b59b6'}});}};l.on('click',function(){{if(selectedLayer&&selectedLayer._reset)selectedLayer._reset();l.setRadius(10);l.setStyle({{fillColor:'#00ff00',color:'#00ff00'}});selectedLayer=l;showDetail(f.properties,'node');}});}}}});
            layers.nodes.addTo(map);
        }}

        // 道路采样点
        if(layersData.road_samples){{
            var d=convertGeoJSON(JSON.parse(layersData.road_samples));
            layers.road_samples=L.geoJSON(d,{{pointToLayer:function(f,ll){{return L.circleMarker(ll,{{radius:4,fillColor:'#f1c40f',color:'#f39c12',weight:1,fillOpacity:0.7}});}},onEachFeature:function(f,l){{l._reset=function(){{l.setRadius(4);l.setStyle({{fillColor:'#f1c40f',color:'#f39c12'}});}};l.on('click',function(){{if(selectedLayer&&selectedLayer._reset)selectedLayer._reset();l.setRadius(8);l.setStyle({{fillColor:'#00ff00',color:'#00ff00'}});selectedLayer=l;showDetail(f.properties,'sample');}});}}}});
            layers.road_samples.addTo(map);
        }}

        // 管线采样点
        if(layersData.pipe_samples){{
            var d=convertGeoJSON(JSON.parse(layersData.pipe_samples));
            layers.pipe_samples=L.geoJSON(d,{{pointToLayer:function(f,ll){{return L.circleMarker(ll,{{radius:5,fillColor:'#e74c3c',color:'#c0392b',weight:2,fillOpacity:0.9}});}},onEachFeature:function(f,l){{l._reset=function(){{l.setRadius(5);l.setStyle({{fillColor:'#e74c3c',color:'#c0392b'}});}};l.on('click',function(){{if(selectedLayer&&selectedLayer._reset)selectedLayer._reset();l.setRadius(10);l.setStyle({{fillColor:'#00ff00',color:'#00ff00'}});selectedLayer=l;showDetail(f.properties,'pipe_sample');}});}}}});
            layers.pipe_samples.addTo(map);
        }}

        document.getElementById('layer-pipe-samples').onchange=function(){{if(this.checked&&layers.pipe_samples)map.addLayer(layers.pipe_samples);else if(layers.pipe_samples)map.removeLayer(layers.pipe_samples);}};
        document.getElementById('layer-road-samples').onchange=function(){{if(this.checked&&layers.road_samples)map.addLayer(layers.road_samples);else if(layers.road_samples)map.removeLayer(layers.road_samples);}};
        document.getElementById('layer-nodes').onchange=function(){{if(this.checked&&layers.nodes)map.addLayer(layers.nodes);else if(layers.nodes)map.removeLayer(layers.nodes);}};
        document.getElementById('layer-segments').onchange=function(){{if(this.checked&&layers.segments)map.addLayer(layers.segments);else if(layers.segments)map.removeLayer(layers.segments);}};
        document.getElementById('layer-related-roads').onchange=function(){{if(this.checked&&layers.related_roads)map.addLayer(layers.related_roads);else if(layers.related_roads)map.removeLayer(layers.related_roads);}};

        map.on('click',function(e){{if(!e.originalEvent.target.closest('.leaflet-interactive'))closeDetail();}});
        if(layers.segments)map.fitBounds(layers.segments.getBounds().pad(0.1));
        else if(layers.pipe_samples)map.fitBounds(layers.pipe_samples.getBounds().pad(0.1));
    </script>
</body>
</html>'''

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"\n  ✅ 可视化已生成：{output_path}")


def main():
    """主函数"""
    print("=" * 70)
    print("道路管线采样分割工具")
    print("=" * 70)

    print(f"\n📂 输入：")
    print(f"  道路：{INPUT_ROAD_SHP}")
    print(f"  管线：{INPUT_PIPELINE_SHP}")
    print(f"📂 输出：{OUTPUT_DIR}")

    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 1. 读取数据
        print("\n" + "=" * 70)
        print("读取数据")
        print("=" * 70)

        # 读取道路
        roads_gdf = gpd.read_file(INPUT_ROAD_SHP)
        print(f"  道路：{len(roads_gdf):,} 条")
        if roads_gdf.crs is None:
            roads_gdf.set_crs("EPSG:4326", inplace=True)
        roads_proj = roads_gdf.to_crs(PROJECTED_CRS)

        # 读取管线
        if INPUT_PIPELINE_SHP.endswith('.json'):
            pipes_gdf = gpd.read_file(INPUT_PIPELINE_SHP)
        else:
            pipes_gdf = gpd.read_file(INPUT_PIPELINE_SHP)
        print(f"  管线：{len(pipes_gdf):,} 条")
        if pipes_gdf.crs is None:
            pipes_gdf.set_crs("EPSG:4326", inplace=True)
        pipes_proj = pipes_gdf.to_crs(PROJECTED_CRS)

        print(f"  投影：{PROJECTED_CRS}")

        # 2. 管线采样
        pipe_samples_gdf = sample_pipelines(pipes_proj)

        # 3. 筛选相关道路
        related_roads_gdf = filter_roads_near_pipelines(roads_proj, pipe_samples_gdf)

        # 4. 道路采样（在原始相关道路上）
        road_samples_gdf = sample_roads(related_roads_gdf)

        # 5. 打断道路
        broken_roads_gdf = break_roads_at_intersections(related_roads_gdf)

        # 6. 提取节点
        nodes_gdf = extract_road_nodes(broken_roads_gdf)

        # 7. 创建道路段
        segments_gdf = create_road_segments(broken_roads_gdf, nodes_gdf)

        # 8. 保存结果
        print("\n" + "=" * 70)
        print("保存结果")
        print("=" * 70)

        pipe_samples_gdf.to_file(output_dir / OUTPUT_PIPELINE_SAMPLES, encoding='utf-8')
        print(f"  ✅ {OUTPUT_PIPELINE_SAMPLES}")

        related_roads_gdf.to_file(output_dir / OUTPUT_RELATED_ROADS, encoding='utf-8')
        print(f"  ✅ {OUTPUT_RELATED_ROADS}")

        broken_roads_gdf.to_file(output_dir / OUTPUT_BROKEN_ROADS, encoding='utf-8')
        print(f"  ✅ {OUTPUT_BROKEN_ROADS}")

        nodes_gdf.to_file(output_dir / OUTPUT_ROAD_NODES, encoding='utf-8')
        print(f"  ✅ {OUTPUT_ROAD_NODES}")

        road_samples_gdf.to_file(output_dir / OUTPUT_ROAD_SAMPLES, encoding='utf-8')
        print(f"  ✅ {OUTPUT_ROAD_SAMPLES}")

        segments_gdf.to_file(output_dir / OUTPUT_SPLIT_ROADS, encoding='utf-8')
        print(f"  ✅ {OUTPUT_SPLIT_ROADS}")

        # 9. 可视化
        generate_visualization_html(
            output_dir / OUTPUT_VISUALIZATION,
            pipe_samples_gdf,
            road_samples_gdf,
            nodes_gdf,
            segments_gdf,
            related_roads_gdf
        )

        print("\n" + "=" * 70)
        print("✅ 全部完成！")
        print("=" * 70)

    except Exception as e:
        print(f"\n❌ 错误：{str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()