# -*- coding: utf-8 -*-
"""
管线预处理独立工具（完整版）
============================
包含主程序中的所有预处理功能，通过参数控制各功能开关

核心功能（默认开启）：
- 提取线段并在交叉处打断
- T型连接（端点延伸到最近的线上）
- 端点聚类（合并邻近端点）
- 合并连通线段
- 共线段连接（方向一致的断开线段连起来）
- 最终端点合并

可选功能（默认关闭）：
- 删除小环/小三角形
- 简化去除小角度弯折
- 删除短悬挂端（毛刺）
- 平行管线合并
- 删除短线段

输出：
- 原始管线shapefile
- 预处理后管线shapefile
- 可视化HTML
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString, MultiPoint, box, Polygon
from shapely.ops import substring, nearest_points, polygonize
import numpy as np
from pathlib import Path
import warnings
import json

warnings.filterwarnings('ignore')

# ==================== 配置参数 ====================
# === 输入输出 ===
INPUT_PIPE = r"C:\Users\28547\Desktop\曲靖燃气管线_所有信息.json"  # 输入管线文件
OUTPUT_DIR = r"C:\Users\28547\Desktop"  # 输出目录

# === 核心连接参数 ===
SNAP_TOLERANCE = 25.0  # 端点捕捉容差（米）
GAP_TOLERANCE = 35.0  # T型连接容差（米）
COLLINEAR_DIST = 120.0  # 共线连接距离（米）
COLLINEAR_ANGLE = 30.0  # 共线连接角度（度）
FINAL_SNAP = 30.0  # 最终端点合并距离（米）

# === 可选清理参数 ===
DANGLE_LENGTH = 80.0  # 悬挂端最大长度（米）
SMALL_LOOP_AREA = 800.0  # 小环面积阈值（平方米）
SIMPLIFY_TOLERANCE = 3.0  # 简化容差（米）
PARALLEL_DIST = 15.0  # 平行管线合并距离（米）
PARALLEL_ANGLE = 15.0  # 平行管线合并角度（度）
SHORT_LINE = 50.0  # 短线段阈值（米）

# === 功能开关 ===
# 核心功能（建议保持开启）
ENABLE_SPLIT_AT_INTERSECTION = True  # 在交叉点打断
ENABLE_T_CONNECTION = True  # T型连接
ENABLE_ENDPOINT_CLUSTER = True  # 端点聚类
ENABLE_MERGE_CONNECTED = True  # 合并连通线段
ENABLE_COLLINEAR_CONNECTION = True  # 共线段连接
ENABLE_FINAL_SNAP = True  # 最终端点合并

# 可选功能（默认关闭）
ENABLE_REMOVE_SMALL_LOOPS = True  # 删除小环/小三角形
ENABLE_SIMPLIFY = False  # 简化去除小角度弯折
ENABLE_REMOVE_DANGLES = False  # 删除短悬挂端（毛刺）
ENABLE_MERGE_PARALLEL = False  # 平行管线合并
ENABLE_REMOVE_SHORT = False  # 删除短线段

# 投影坐标系
PROJECTED_CRS = "EPSG:32648"

# 输出文件名
OUTPUT_ORIGINAL = "原始管线.shp"
OUTPUT_PROCESSED = "预处理后管线.shp"
OUTPUT_VISUALIZATION = "管线预处理可视化.html"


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


def angle_between_vectors(v1, v2):
    """计算两个向量之间的夹角（度）"""
    if v1 is None or v2 is None:
        return 90
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    dot = max(-1, min(1, dot))
    return np.degrees(np.arccos(dot))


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
    proj = line.project(point)
    delta = min(5.0, line.length * 0.1)

    p1_dist = max(0, proj - delta)
    p2_dist = min(line.length, proj + delta)

    p1 = line.interpolate(p1_dist)
    p2 = line.interpolate(p2_dist)

    dx = p2.x - p1.x
    dy = p2.y - p1.y
    length = np.sqrt(dx * dx + dy * dy)

    if length < 0.001:
        return None
    return (dx / length, dy / length)


def get_endpoint_degrees(lines):
    """获取所有端点的度数"""
    endpoint_count = {}
    for line in lines:
        coords = list(line.coords)
        start = (round(coords[0][0], 3), round(coords[0][1], 3))
        end = (round(coords[-1][0], 3), round(coords[-1][1], 3))
        endpoint_count[start] = endpoint_count.get(start, 0) + 1
        endpoint_count[end] = endpoint_count.get(end, 0) + 1
    return endpoint_count


def get_endpoint_direction(line, is_start):
    """获取端点处的方向向量（指向外部）"""
    coords = list(line.coords)
    if len(coords) < 2:
        return None
    if is_start:
        dx = coords[0][0] - coords[1][0]
        dy = coords[0][1] - coords[1][1]
    else:
        dx = coords[-1][0] - coords[-2][0]
        dy = coords[-1][1] - coords[-2][1]
    length = np.sqrt(dx * dx + dy * dy)
    if length < 0.001:
        return None
    return (dx / length, dy / length)


def manual_merge_lines(lines: list, tolerance: float) -> list:
    """合并端点相连的线段"""
    if len(lines) == 0:
        return lines

    def round_coord(c):
        return (round(c[0], 3), round(c[1], 3))

    endpoint_to_line = {}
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

    used = set()
    merged_lines = []

    for i, line in enumerate(lines):
        if i in used:
            continue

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
                    other_coords = other_coords[::-1]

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
                    other_coords = other_coords[::-1]

                current_coords = current_coords + list(other_coords[1:])
                used.add(other_idx)
                extended = True
                break

            if not extended:
                break

        if len(current_coords) >= 2:
            merged_line = LineString(current_coords)
            if merged_line.length > 0.5:
                merged_lines.append(merged_line)

    return merged_lines


# ==================== 公共工具类和函数结束 ====================


def preprocess_pipelines(pipes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    管线数据预处理/清洗（完整版）
    通过全局开关控制各功能
    """
    print("\n" + "=" * 70)
    print("管线数据预处理")
    print("=" * 70)

    # 显示功能开关状态
    print(f"  📋 功能开关：")
    print(f"    核心功能：")
    print(f"      - 交叉点打断：{'✓' if ENABLE_SPLIT_AT_INTERSECTION else '✗'}")
    print(f"      - T型连接：{'✓' if ENABLE_T_CONNECTION else '✗'}")
    print(f"      - 端点聚类：{'✓' if ENABLE_ENDPOINT_CLUSTER else '✗'}")
    print(f"      - 合并连通线段：{'✓' if ENABLE_MERGE_CONNECTED else '✗'}")
    print(f"      - 共线段连接：{'✓' if ENABLE_COLLINEAR_CONNECTION else '✗'}")
    print(f"      - 最终端点合并：{'✓' if ENABLE_FINAL_SNAP else '✗'}")
    print(f"    可选功能：")
    print(f"      - 删除小环：{'✓' if ENABLE_REMOVE_SMALL_LOOPS else '✗'}")
    print(f"      - 简化弯折：{'✓' if ENABLE_SIMPLIFY else '✗'}")
    print(f"      - 删除悬挂端：{'✓' if ENABLE_REMOVE_DANGLES else '✗'}")
    print(f"      - 平行管线合并：{'✓' if ENABLE_MERGE_PARALLEL else '✗'}")
    print(f"      - 删除短线段：{'✓' if ENABLE_REMOVE_SHORT else '✗'}")

    # 统计原始数据
    original_count = len(pipes_gdf)
    original_length = pipes_gdf.geometry.length.sum()
    print(f"\n  📊 原始数据：{original_count:,} 条，{original_length:,.1f} 米")

    # ==================== 1. 提取所有线段 ====================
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

    print(f"       提取了 {len(all_lines)} 条线段")

    # ==================== 2. 在线段交叉处打断 ====================
    if ENABLE_SPLIT_AT_INTERSECTION:
        print("    └─ 在线段交叉处打断...")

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

        print(f"       发现 {len(all_intersection_points)} 个交叉点")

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

            print(f"       打断后：{len(all_lines)} → {len(split_lines)} 条")
            all_lines = split_lines

    # ==================== 3. T型连接 ====================
    print(f"\n  [2/5] 连接修复...")

    if ENABLE_T_CONNECTION:
        print(f"    ├─ T型连接（容差：{GAP_TOLERANCE}米）...")

        lines_gdf_temp = gpd.GeoDataFrame({"idx": range(len(all_lines))}, geometry=all_lines, crs=pipes_gdf.crs)
        line_sindex = lines_gdf_temp.sindex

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

        t_connections = []
        for ep in endpoints:
            if endpoint_count[ep["coord"]] > 1:
                continue

            pt = ep["point"]
            line_idx = ep["line_idx"]
            my_line = all_lines[line_idx]
            my_dir = get_line_direction(my_line, at_start=ep["is_start"])

            query_box = box(pt.x - GAP_TOLERANCE, pt.y - GAP_TOLERANCE, pt.x + GAP_TOLERANCE, pt.y + GAP_TOLERANCE)
            candidates = list(line_sindex.query(query_box, predicate='intersects'))

            best_target = None
            best_dist = GAP_TOLERANCE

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
                        other_dir = get_line_direction_at_point(other_line, nearest_pt)
                        angle = angle_between_vectors(my_dir, other_dir)

                        if angle >= 45:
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

        print(f"       发现 {len(t_connections)} 个T型连接点")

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
            print(f"       T型连接后：{len(all_lines)} 条")

    # ==================== 4. 端点聚类 ====================
    if ENABLE_ENDPOINT_CLUSTER:
        print(f"    └─ 端点聚类（容差：{SNAP_TOLERANCE}米）...")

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
            query_box = box(ep[0] - SNAP_TOLERANCE, ep[1] - SNAP_TOLERANCE, ep[0] + SNAP_TOLERANCE,
                            ep[1] + SNAP_TOLERANCE)
            candidates = list(sindex.query(query_box, predicate='intersects'))

            for j in candidates:
                if j <= i:
                    continue
                other = unique_endpoints[j]
                dist = np.sqrt((ep[0] - other[0]) ** 2 + (ep[1] - other[1]) ** 2)
                if dist <= SNAP_TOLERANCE and dist > 0.001:
                    uf.union(i, j)
                    merge_count += 1

        print(f"       合并了 {merge_count} 对端点")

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

    # ==================== 5. 删除小环（可选） ====================
    print(f"\n  [3/5] 清理冗余...")

    if ENABLE_REMOVE_SMALL_LOOPS:
        print(f"    ├─ 删除小环/小三角形（面积<{SMALL_LOOP_AREA}平方米）...")

        endpoint_degrees = get_endpoint_degrees(all_lines)
        small_loops_removed = 0
        new_lines = []

        for line in all_lines:
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

            if start == end and len(coords) >= 4:
                try:
                    poly = Polygon(coords)
                    if poly.is_valid and poly.area < SMALL_LOOP_AREA:
                        small_loops_removed += 1
                        continue
                except:
                    pass
            new_lines.append(line)

        # 找小三角形
        endpoint_degrees = get_endpoint_degrees(new_lines)
        short_lines_idx = set()
        for i, line in enumerate(new_lines):
            if line.length < DANGLE_LENGTH:
                coords = list(line.coords)
                start = (round(coords[0][0], 3), round(coords[0][1], 3))
                end = (round(coords[-1][0], 3), round(coords[-1][1], 3))
                if endpoint_degrees.get(start, 0) >= 2 and endpoint_degrees.get(end, 0) >= 2:
                    short_lines_idx.add(i)

        if len(short_lines_idx) >= 3:
            try:
                short_lines = [new_lines[i] for i in short_lines_idx]
                polygons = list(polygonize(short_lines))
                small_poly_lines = set()
                for poly in polygons:
                    if poly.area < SMALL_LOOP_AREA:
                        for i in short_lines_idx:
                            line = new_lines[i]
                            if poly.exterior.distance(line) < 1.0:
                                small_poly_lines.add(i)

                if len(small_poly_lines) > 0:
                    new_lines = [line for i, line in enumerate(new_lines) if i not in small_poly_lines]
                    small_loops_removed += len(small_poly_lines)
            except:
                pass

        all_lines = new_lines
        print(f"       删除了 {small_loops_removed} 条")
    else:
        print(f"    ├─ 删除小环：跳过（未启用）")

    # ==================== 6. 简化弯折（可选） ====================
    if ENABLE_SIMPLIFY:
        print(f"    ├─ 简化去除小角度弯折（容差：{SIMPLIFY_TOLERANCE}米）...")

        simplified_count = 0
        new_lines = []
        for line in all_lines:
            simplified = line.simplify(SIMPLIFY_TOLERANCE, preserve_topology=True)
            if simplified.length > 0.5:
                if len(list(simplified.coords)) < len(list(line.coords)):
                    simplified_count += 1
                new_lines.append(simplified)

        all_lines = new_lines
        print(f"       简化了 {simplified_count} 条")
    else:
        print(f"    ├─ 简化弯折：跳过（未启用）")

    # ==================== 7. 删除悬挂端（可选） ====================
    if ENABLE_REMOVE_DANGLES:
        print(f"    └─ 删除短悬挂端（<{DANGLE_LENGTH}米）...")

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

                is_both_dangle = (start_degree == 1 and end_degree == 1)
                is_one_dangle = (start_degree == 1 or end_degree == 1)

                should_remove = False
                if is_both_dangle and line.length < DANGLE_LENGTH:
                    should_remove = True
                elif is_one_dangle and line.length < DANGLE_LENGTH / 2:
                    should_remove = True

                if should_remove:
                    removed_this_round += 1
                    continue
                new_lines.append(line)

            all_lines = new_lines
            removed_total += removed_this_round
            if removed_this_round == 0:
                break

        print(f"       删除了 {removed_total} 条")
    else:
        print(f"    └─ 删除悬挂端：跳过（未启用）")

    # ==================== 8. 合并连通线段 ====================
    print(f"\n  [4/5] 合并与连接...")

    if ENABLE_MERGE_CONNECTED:
        print("    ├─ 合并连通线段...")
        lines_before = len(all_lines)
        all_lines = manual_merge_lines(all_lines, SNAP_TOLERANCE)
        print(f"       {lines_before} → {len(all_lines)} 条")
    else:
        print("    ├─ 合并连通线段：跳过（未启用）")

    # ==================== 9. 共线段连接 ====================
    if ENABLE_COLLINEAR_CONNECTION:
        print(f"    ├─ 共线段连接（距离<{COLLINEAR_DIST}米，角度<{COLLINEAR_ANGLE}度）...")

        endpoint_degrees = get_endpoint_degrees(all_lines)

        dangle_endpoints = []
        for i, line in enumerate(all_lines):
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

            if endpoint_degrees.get(start, 0) == 1:
                dangle_endpoints.append({
                    "point": Point(coords[0]), "coord": start,
                    "line_idx": i, "is_start": True,
                    "direction": get_endpoint_direction(line, True)
                })
            if endpoint_degrees.get(end, 0) == 1:
                dangle_endpoints.append({
                    "point": Point(coords[-1]), "coord": end,
                    "line_idx": i, "is_start": False,
                    "direction": get_endpoint_direction(line, False)
                })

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

                dist = pt1.distance(pt2)
                if dist > COLLINEAR_DIST or dist < 0.1:
                    continue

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

                if angle1 < COLLINEAR_ANGLE and angle2 < COLLINEAR_ANGLE:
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

        print(f"       发现 {len(collinear_connections)} 对共线连接")

        if len(collinear_connections) > 0:
            for idx1, idx2 in collinear_connections:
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

            all_lines = manual_merge_lines(all_lines, SNAP_TOLERANCE)
            print(f"       连接后：{len(all_lines)} 条")
    else:
        print("    ├─ 共线段连接：跳过（未启用）")

    # ==================== 10. 平行管线合并（可选） ====================
    if ENABLE_MERGE_PARALLEL:
        print(f"    ├─ 平行管线合并（距离<{PARALLEL_DIST}米，角度<{PARALLEL_ANGLE}度）...")

        def get_line_main_direction(line):
            coords = list(line.coords)
            dx = coords[-1][0] - coords[0][0]
            dy = coords[-1][1] - coords[0][1]
            length = np.sqrt(dx * dx + dy * dy)
            if length < 0.001:
                return None
            return (dx / length, dy / length)

        def lines_are_parallel(line1, line2, angle_threshold, dist_threshold):
            dir1 = get_line_main_direction(line1)
            dir2 = get_line_main_direction(line2)
            if dir1 is None or dir2 is None:
                return False

            dot = abs(dir1[0] * dir2[0] + dir1[1] * dir2[1])
            angle = np.degrees(np.arccos(max(-1, min(1, dot))))
            if angle > angle_threshold:
                return False

            dist = line1.distance(line2)
            if dist > dist_threshold:
                return False
            return True

        n_lines = len(all_lines)
        uf = UnionFind(n_lines)

        lines_gdf_temp = gpd.GeoDataFrame({"idx": range(n_lines)}, geometry=all_lines, crs=pipes_gdf.crs)
        line_sindex = lines_gdf_temp.sindex

        parallel_pairs = 0
        for i, line in enumerate(all_lines):
            if line.length > 200:
                continue

            bounds = line.bounds
            query_box = box(bounds[0] - PARALLEL_DIST, bounds[1] - PARALLEL_DIST,
                            bounds[2] + PARALLEL_DIST, bounds[3] + PARALLEL_DIST)
            candidates = list(line_sindex.query(query_box, predicate='intersects'))

            for j in candidates:
                if j <= i:
                    continue
                other_line = all_lines[j]

                if lines_are_parallel(line, other_line, PARALLEL_ANGLE, PARALLEL_DIST):
                    len_ratio = min(line.length, other_line.length) / max(line.length, other_line.length)
                    if len_ratio > 0.3:
                        uf.union(i, j)
                        parallel_pairs += 1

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
                lines_in_group = [all_lines[i] for i in indices]
                longest = max(lines_in_group, key=lambda x: x.length)
                new_lines.append(longest)
                merged_parallel += len(indices) - 1

            for idx in indices:
                processed.add(idx)

        all_lines = new_lines
        print(f"       合并了 {merged_parallel} 条平行管线")
    else:
        print("    ├─ 平行管线合并：跳过（未启用）")

    # ==================== 11. 二次清理（可选） ====================
    if ENABLE_REMOVE_DANGLES or ENABLE_REMOVE_SMALL_LOOPS:
        print("    ├─ 二次清理...")

        # 删小环
        if ENABLE_REMOVE_SMALL_LOOPS:
            small_loops_removed = 0
            new_lines = []
            for line in all_lines:
                coords = list(line.coords)
                start = (round(coords[0][0], 3), round(coords[0][1], 3))
                end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

                if start == end and len(coords) >= 4:
                    try:
                        poly = Polygon(coords)
                        if poly.is_valid and poly.area < SMALL_LOOP_AREA:
                            small_loops_removed += 1
                            continue
                    except:
                        pass
                new_lines.append(line)
            all_lines = new_lines

        # 删悬挂端
        if ENABLE_REMOVE_DANGLES:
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
                    if is_both_dangle and line.length < DANGLE_LENGTH:
                        should_remove = True
                    elif is_one_dangle and line.length < DANGLE_LENGTH / 3:
                        should_remove = True

                    if should_remove:
                        removed += 1
                        continue
                    new_lines.append(line)
                all_lines = new_lines
                total_dangle_removed += removed
                if removed == 0:
                    break

        print(f"       清理完成")

    # ==================== 12. 二次共线连接 ====================
    if ENABLE_COLLINEAR_CONNECTION:
        print(f"    └─ 二次共线连接...")

        endpoint_degrees = get_endpoint_degrees(all_lines)

        dangle_endpoints = []
        for i, line in enumerate(all_lines):
            coords = list(line.coords)
            start = (round(coords[0][0], 3), round(coords[0][1], 3))
            end = (round(coords[-1][0], 3), round(coords[-1][1], 3))

            if endpoint_degrees.get(start, 0) == 1:
                dangle_endpoints.append({
                    "point": Point(coords[0]), "coord": start,
                    "line_idx": i, "is_start": True,
                    "direction": get_endpoint_direction(line, True)
                })
            if endpoint_degrees.get(end, 0) == 1:
                dangle_endpoints.append({
                    "point": Point(coords[-1]), "coord": end,
                    "line_idx": i, "is_start": False,
                    "direction": get_endpoint_direction(line, False)
                })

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
                if dist > COLLINEAR_DIST * 1.5 or dist < 0.1:
                    continue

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

                if angle1 < COLLINEAR_ANGLE * 1.2 and angle2 < COLLINEAR_ANGLE * 1.2:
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

        print(f"       发现 {len(final_collinear)} 对最终连接")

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

            all_lines = manual_merge_lines(all_lines, SNAP_TOLERANCE)
            print(f"       最终连接后：{len(all_lines)} 条")
    else:
        print("    └─ 二次共线连接：跳过（未启用）")

    # ==================== 13. 删除短线段（可选） ====================
    print(f"\n  [5/5] 最终优化...")

    if ENABLE_REMOVE_SHORT:
        print(f"    ├─ 删除短线段（<{SHORT_LINE}米）...")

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

                is_both_dangle = (start_degree == 1 and end_degree == 1)
                is_one_dangle = (start_degree == 1 or end_degree == 1)

                should_remove = False
                if is_both_dangle and line.length < SHORT_LINE:
                    should_remove = True
                elif is_one_dangle and line.length < SHORT_LINE / 2:
                    should_remove = True

                if should_remove:
                    removed += 1
                    continue
                new_lines.append(line)

            all_lines = new_lines
            total_short_removed += removed
            if removed == 0:
                break

        print(f"       删除了 {total_short_removed} 条短线段")
    else:
        print(f"    ├─ 删除短线段：跳过（未启用）")

    # ==================== 14. 最终端点合并 ====================
    if ENABLE_FINAL_SNAP:
        print(f"    └─ 最终端点合并（距离<{FINAL_SNAP}米）...")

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

        final_merge_count = 0
        for i, ep in enumerate(unique_endpoints):
            query_box = box(ep[0] - FINAL_SNAP, ep[1] - FINAL_SNAP, ep[0] + FINAL_SNAP, ep[1] + FINAL_SNAP)
            candidates = list(sindex.query(query_box, predicate='intersects'))

            for j in candidates:
                if j <= i:
                    continue
                other = unique_endpoints[j]
                dist = np.sqrt((ep[0] - other[0]) ** 2 + (ep[1] - other[1]) ** 2)
                if dist <= FINAL_SNAP and dist > 0.001:
                    uf.union(i, j)
                    final_merge_count += 1

        print(f"       合并了 {final_merge_count} 对端点")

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
        all_lines = manual_merge_lines(all_lines, FINAL_SNAP)
        print(f"       最终合并后：{len(all_lines)} 条")
    else:
        print(f"    └─ 最终端点合并：跳过（未启用）")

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
    print(f"  ✅ 预处理完成")

    return result_gdf


def generate_visualization_html(output_path, original_gdf, processed_gdf):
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

    if original_gdf is not None and len(original_gdf) > 0:
        original_json = gdf_to_geojson(original_gdf)
        if original_json:
            layers_data["original"] = original_json
            bounds = original_gdf.to_crs("EPSG:4326").total_bounds
            center_lon = (bounds[0] + bounds[2]) / 2
            center_lat = (bounds[1] + bounds[3]) / 2
        print(f"  ✓ 原始管线：{len(original_gdf):,} 条")

    if processed_gdf is not None and len(processed_gdf) > 0:
        processed_json = gdf_to_geojson(processed_gdf)
        if processed_json:
            layers_data["processed"] = processed_json
        print(f"  ✓ 预处理后：{len(processed_gdf):,} 条")

    stats_info = {
        "original_count": len(original_gdf) if original_gdf is not None else 0,
        "processed_count": len(processed_gdf) if processed_gdf is not None else 0,
        "original_length": original_gdf.geometry.length.sum() if original_gdf is not None else 0,
        "processed_length": processed_gdf[
            "length_m"].sum() if processed_gdf is not None and "length_m" in processed_gdf.columns else 0
    }

    html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>管线预处理可视化</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", sans-serif; }}
        #map {{ width: 100%; height: 100vh; }}
        .info-panel {{
            position: absolute; top: 10px; right: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 350px;
        }}
        .info-panel h3 {{ margin-bottom: 10px; color: #333; }}
        .stats {{ font-size: 13px; color: #666; margin-bottom: 15px; }}
        .stats div {{ margin: 5px 0; }}
        .stats .highlight {{ color: #27ae60; font-weight: bold; }}
        .filter-section {{ margin-top: 15px; padding-top: 15px; border-top: 1px solid #eee; }}
        .filter-section label {{ display: block; margin: 8px 0; font-size: 13px; cursor: pointer; }}
        .legend {{ margin-top: 15px; }}
        .legend-item {{ display: flex; align-items: center; margin: 5px 0; font-size: 12px; }}
        .legend-color {{ width: 25px; height: 4px; margin-right: 8px; }}
        .detail-panel {{
            position: absolute; top: 10px; left: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 350px; display: none;
        }}
        .detail-panel h4 {{ margin-bottom: 10px; display: flex; justify-content: space-between; }}
        .detail-panel .close-btn {{ cursor: pointer; color: #999; }}
        .detail-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        .detail-table td {{ padding: 5px 8px; border-bottom: 1px solid #eee; }}
        .detail-table td:first-child {{ font-weight: bold; color: #666; }}
    </style>
</head>
<body>
    <div id="map"></div>
    <div class="info-panel">
        <h3>🔧 管线预处理可视化</h3>
        <div class="stats">
            <div>📊 <strong>处理统计</strong></div>
            <div>原始管线：{stats_info["original_count"]:,} 条 / {stats_info["original_length"]:,.0f} 米</div>
            <div>处理后：<span class="highlight">{stats_info["processed_count"]:,} 条</span> / {stats_info["processed_length"]:,.0f} 米</div>
            <div>变化：{stats_info["processed_count"] - stats_info["original_count"]:+,} 条 / {stats_info["processed_length"] - stats_info["original_length"]:+,.0f} 米</div>
        </div>
        <div class="filter-section">
            <strong>图层控制</strong>
            <label><input type="checkbox" id="layer-original"> 🔴 原始管线（红色）</label>
            <label><input type="checkbox" id="layer-processed" checked> 🟢 预处理后（绿色）</label>
        </div>
        <div class="legend">
            <strong>图例</strong>
            <div class="legend-item"><div class="legend-color" style="background:#e74c3c"></div>原始管线</div>
            <div class="legend-item"><div class="legend-color" style="background:#27ae60"></div>预处理后管线</div>
            <div class="legend-item"><div class="legend-color" style="background:#00ff00; height:6px"></div>选中高亮</div>
        </div>
        <div style="margin-top:15px; font-size:11px; color:#999;">💡 点击管线查看详情</div>
    </div>
    <div class="detail-panel" id="detailPanel">
        <h4><span>📋 管线详情</span><span class="close-btn" onclick="closeDetail()">✕</span></h4>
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
            if (geom.type === 'LineString') {{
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
            if (selectedLayer) {{ selectedLayer.setStyle(selectedLayer._originalStyle); selectedLayer = null; }}
        }}
        function showDetail(props, type) {{
            var html = '<table class="detail-table">';
            if (type === 'original') {{
                html += '<tr><td colspan="2" style="background:#fee; color:#c0392b;">原始管线</td></tr>';
            }} else {{
                html += '<tr><td colspan="2" style="background:#efe; color:#27ae60;">预处理后管线</td></tr>';
            }}
            if (props.pipe_id) html += '<tr><td>管线ID</td><td>' + props.pipe_id + '</td></tr>';
            if (props.length_m) html += '<tr><td>长度</td><td>' + props.length_m.toFixed(1) + ' 米</td></tr>';
            for (var key in props) {{
                if (['pipe_id', 'length_m'].indexOf(key) === -1 && props[key]) {{
                    html += '<tr><td>' + key + '</td><td>' + props[key] + '</td></tr>';
                }}
            }}
            html += '</table>';
            document.getElementById('detailContent').innerHTML = html;
            document.getElementById('detailPanel').style.display = 'block';
        }}
        function onLineClick(e, type, originalStyle) {{
            var layer = e.target;
            if (selectedLayer) {{ selectedLayer.setStyle(selectedLayer._originalStyle); }}
            layer._originalStyle = originalStyle;
            layer.setStyle({{ color: '#00ff00', weight: 6, opacity: 1 }});
            selectedLayer = layer;
            showDetail(layer.feature.properties, type);
        }}
        if (layersData.original) {{
            var originalData = convertGeoJSON(JSON.parse(layersData.original));
            var originalStyle = {{ color: '#e74c3c', weight: 3, opacity: 0.8 }};
            layers.original = L.geoJSON(originalData, {{
                style: originalStyle,
                onEachFeature: function(f, l) {{
                    l.on('click', function(e) {{ onLineClick(e, 'original', originalStyle); }});
                    l.on('mouseover', function() {{ if (l !== selectedLayer) l.setStyle({{weight: 5}}); }});
                    l.on('mouseout', function() {{ if (l !== selectedLayer) l.setStyle(originalStyle); }});
                }}
            }});
        }}
        if (layersData.processed) {{
            var processedData = convertGeoJSON(JSON.parse(layersData.processed));
            var processedStyle = {{ color: '#27ae60', weight: 3, opacity: 0.9 }};
            layers.processed = L.geoJSON(processedData, {{
                style: processedStyle,
                onEachFeature: function(f, l) {{
                    l.on('click', function(e) {{ onLineClick(e, 'processed', processedStyle); }});
                    l.on('mouseover', function() {{ if (l !== selectedLayer) l.setStyle({{weight: 5}}); }});
                    l.on('mouseout', function() {{ if (l !== selectedLayer) l.setStyle(processedStyle); }});
                }}
            }});
            layers.processed.addTo(map);
        }}
        document.getElementById('layer-original').onchange = function() {{
            if (this.checked && layers.original) map.addLayer(layers.original);
            else if (layers.original) map.removeLayer(layers.original);
        }};
        document.getElementById('layer-processed').onchange = function() {{
            if (this.checked && layers.processed) map.addLayer(layers.processed);
            else if (layers.processed) map.removeLayer(layers.processed);
        }};
        map.on('click', function(e) {{
            if (!e.originalEvent.target.closest('.leaflet-interactive')) {{ closeDetail(); }}
        }});
        if (layers.processed) {{ map.fitBounds(layers.processed.getBounds().pad(0.1)); }}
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
    print("管线预处理独立工具（完整版）")
    print("=" * 70)

    print(f"\n📂 输入文件：{INPUT_PIPE}")
    print(f"📂 输出目录：{OUTPUT_DIR}")

    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        print("\n" + "=" * 70)
        print("读取管线数据")
        print("=" * 70)

        pipes_gdf = gpd.read_file(INPUT_PIPE)
        print(f"  读取了 {len(pipes_gdf):,} 条管线")
        print(f"  原始坐标系：{pipes_gdf.crs}")

        if pipes_gdf.crs is None:
            pipes_gdf.set_crs("EPSG:4326", inplace=True)

        pipes_proj = pipes_gdf.to_crs(PROJECTED_CRS)
        print(f"  投影坐标系：{PROJECTED_CRS}")

        processed_gdf = preprocess_pipelines(pipes_proj)

        print("\n" + "=" * 70)
        print("保存结果")
        print("=" * 70)

        pipes_proj.to_file(output_dir / OUTPUT_ORIGINAL, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_ORIGINAL}")

        processed_gdf.to_file(output_dir / OUTPUT_PROCESSED, encoding='utf-8')
        print(f"  ✅ 已保存：{OUTPUT_PROCESSED}")

        generate_visualization_html(output_dir / OUTPUT_VISUALIZATION, pipes_proj, processed_gdf)

        print("\n" + "=" * 70)
        print("✅ 全部完成！")
        print("=" * 70)

    except Exception as e:
        print(f"\n❌ 程序执行失败：{str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()