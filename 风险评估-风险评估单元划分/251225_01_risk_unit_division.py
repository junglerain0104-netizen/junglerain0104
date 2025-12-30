#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险评估单元划分工具
核心功能：
1. 提取路网有效节点（交叉点+端点，避免过度拆分）
2. 按节点拆分道路，生成带唯一ID的道路段
3. 强制10m拆分管线，保留原始管道ID和分段序号
4. 10m管道段匹配最近道路段（过滤无效匹配）
5. 按「原始管道ID + 匹配道路段ID」生成风险单元（同一管道在同路段的10m段合并）
6. 导出Excel可直接打开的管道-道路关联表
7. 全程语义化命名、详细日志输出、结果文件分类标识
"""

# 导入依赖库（确保全量导入，无遗漏）
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString, box
from shapely.ops import unary_union
import numpy as np
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')  # 屏蔽无关警告，避免干扰日志


# ==================== 配置区域（可根据实际需求修改）====================
INPUT_ROAD_SHP = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\output_roads_by_YunNan_province\曲靖市道路信息\曲靖市道路信息.shp"           # 道路网络数据
INPUT_PIPELINE_SHP = r"E:\0_inspur\1008YunNan\0000最终输出\Gas\马龙区merge带管径4490偏移后修改后标定后zlzw.shp"       # 管线数据（可以是JSON）
OUTPUT_DIR = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\251223风险单元划分02"


# 核心参数（可根据实际情况调整）
PIPELINE_SPLIT_LENGTH = 10.0  # 管线强制拆分长度（固定10m，符合需求）
NODE_TOLERANCE = 1.0          # 节点合并容差（米），避免重复节点导致过度拆分
MAX_MATCH_DISTANCE = 50.0     # 管线-道路最大匹配距离（米），过滤距离过远的无效匹配（已从10m增大到50m）
SEARCH_BUFFER = 100.0         # 空间索引搜索缓冲区（米），用于扩大候选道路查找范围

# 输出文件名（带"精准版"标识，避免与旧文件混淆）
OUTPUT_INTERSECTIONS = "精准版_交叉点_端点.shp"          # 有效节点结果
OUTPUT_SPLIT_ROADS = "精准版_拆分后道路段.shp"          # 拆分后道路段（带唯一ID）
OUTPUT_SPLIT_PIPELINES = "精准版_10m拆分管线段.shp"     # 10m拆分管线结果
OUTPUT_MATCHED_PIPELINES = "精准版_管线匹配道路结果.shp" # 管线-道路匹配结果
OUTPUT_RISK_UNITS = "精准版_风险评估单元.shp"           # 最终风险单元结果
OUTPUT_RELATION_CSV = "精准版_管道-道路关联表.csv"       # 管道-道路关联表（Excel可打开）
OUTPUT_RISK_UNIT_EXCEL = "精准版_风险评估单元详细表.csv"  # 风险单元详细表（新增）
# 投影坐标系（曲靖适用：EPSG:32648，UTM zone 48N，单位：米）
PROJECTED_CRS = "EPSG:32648"
# ==================== 配置区域结束 ====================


def load_data(file_path: str) -> gpd.GeoDataFrame:
    """
    加载空间数据（兼容SHP/JSON/GEOJSON格式）
    功能细节：
    - 自动识别文件格式，适配不同编码（utf-8/gbk）
    - 过滤空几何数据，避免后续处理报错
    - 输出详细加载日志（要素数、坐标系、几何类型）
    """
    print(f"\n正在加载数据：{file_path}")
    try:
        # 区分JSON/GEOJSON和SHP格式
        if file_path.endswith(('.json', '.geojson')):
            gdf = gpd.read_file(file_path)
        else:
            # 优先用utf-8编码，失败则用gbk（适配中文路径/属性）
            try:
                gdf = gpd.read_file(file_path, encoding='utf-8')
            except:
                gdf = gpd.read_file(file_path, encoding='gbk')
        
        # 过滤空几何数据（避免后续计算报错）
        gdf = gdf.dropna(subset=['geometry']).reset_index(drop=True)
        
        # 输出加载成功日志
        print(f"  ✅ 加载成功")
        print(f"    - 要素数量：{len(gdf):,} 条")
        print(f"    - 坐标系：{gdf.crs}")
        print(f"    - 几何类型：{', '.join(gdf.geometry.type.unique())}")
        return gdf
    
    except Exception as e:
        print(f"  ❌ 加载失败：{str(e)}")
        print(f"  请检查：1.文件路径是否正确 2.文件是否损坏 3.是否安装对应依赖库")
        raise  # 抛出异常，终止程序（避免后续无效执行）


def extract_valid_intersections(roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    仅提取2类节点：
    1. 道路整体端点：整条道路的起点+终点（不管原始是否是MultiLineString）
    2. 交叉点：≥2条道路交汇的点
    彻底解决直线上多余点的问题
    """
    print("\n" + "=" * 80)
    print("步骤1：提取节点（仅道路整体端点+交叉点）")
    print("=" * 80)

    # 辅助函数：合并道路为单个线段+简化，只保留整体起点/终点
    def merge_and_simplify_road(geom, tolerance=2.0):
        # 1. 合并MultiLineString为单个LineString（去掉子线段的中间端点）
        if isinstance(geom, MultiLineString):
            all_coords = []
            for line in geom.geoms:
                all_coords.extend(list(line.coords))
            # 去重相邻重复坐标
            unique_coords = [all_coords[0]]
            for c in all_coords[1:]:
                if c != unique_coords[-1]:
                    unique_coords.append(c)
            geom = LineString(unique_coords)
        # 2. 简化几何（只保留整体形状，不产生新顶点）
        return geom.simplify(tolerance, preserve_topology=True)

    # 1. 预处理：合并道路为单个线段+简化
    print("  正在合并道路为单个线段（仅起点/终点）...")
    roads_gdf["merged_geom"] = roads_gdf["geometry"].apply(lambda g: merge_and_simplify_road(g))

    # 2. 收集节点：仅收集【整条道路的整体起点+整体终点】
    node_map = {}  # {坐标: [道路名列表]}
    print("  正在提取道路整体端点...")
    
    # 先读取所有道路的真实名称
    road_name_map = {}  # {idx: 道路名称}
    unnamed_count = 0
    
    for idx, row in roads_gdf.iterrows():
        # 尝试获取真实道路名称（多个可能的字段）
        road_name = (row.get('NAME') or row.get('name') or row.get('道路名称') or 
                     row.get('NAME_CHN') or row.get('ROAD_NAME') or row.get('RoadName') or
                     row.get('路名') or row.get('street') or row.get('STREET'))
        
        if road_name is None or str(road_name).strip() == '' or str(road_name).lower() == 'none':
            road_name = f"无名道路_{idx:06d}"
            unnamed_count += 1
        else:
            road_name = str(road_name)
        
        road_name_map[idx] = road_name
        
        geom = row["merged_geom"]
        # 仅取整条道路的起点和终点（无中间顶点）
        coords = list(geom.coords)
        if len(coords) < 2:
            continue
        # 只收集整体起点、整体终点
        for coord in [coords[0], coords[-1]]:
            coord_key = (round(coord[0], 6), round(coord[1], 6))
            if coord_key not in node_map:
                node_map[coord_key] = []
            if road_name not in node_map[coord_key]:
                node_map[coord_key].append(road_name)
    
    print(f"  道路名称统计：有名称 {len(road_name_map)-unnamed_count} 条，无名称 {unnamed_count} 条")

    # 3. 提取节点：仅提取【交叉点】（≥2条道路交汇的点）
    print("  正在提取道路交叉点...")
    road_sindex = roads_gdf.sindex
    processed_pairs = set()

    for idx1, row1 in roads_gdf.iterrows():
        if idx1 % 1000 == 0 and idx1 > 0:
            print(f"    进度：{idx1:,}/{len(roads_gdf):,} 条道路")
        
        geom1 = row1["merged_geom"]
        road1_name = road_name_map[idx1]  # 使用真实道路名称
        bbox1 = geom1.bounds
        candidate_idx = list(road_sindex.query(box(*bbox1), predicate='intersects'))
        
        for idx2 in candidate_idx:
            if idx2 <= idx1 or (idx1, idx2) in processed_pairs:
                continue
            processed_pairs.add((idx1, idx2))
            
            row2 = roads_gdf.loc[idx2]
            geom2 = row2["merged_geom"]
            road2_name = road_name_map[idx2]  # 使用真实道路名称
            intersect = geom1.intersection(geom2)
            
            # 仅保留"点类型"的交叉点（排除线重叠）
            if isinstance(intersect, Point):
                coord_key = (round(intersect.x, 6), round(intersect.y, 6))
                if coord_key not in node_map:
                    node_map[coord_key] = []
                for name in [road1_name, road2_name]:
                    if name not in node_map[coord_key]:
                        node_map[coord_key].append(name)

    # 4. 生成节点数据
    print("  正在生成节点标识...")
    all_nodes = []
    node_id_counter = 1

    for coord_key, road_list in node_map.items():
        node_type = "交叉点" if len(road_list) >= 2 else "端点"
        node_name = f"{road_list[0]}与{road_list[1]}交叉点" if node_type == "交叉点" else f"{road_list[0]}_端点"
        node_id = f"{node_type[:2]}{node_id_counter:04d}"
        
        all_nodes.append({
            "geometry": Point(coord_key),
            "node_id": node_id,
            "node_name": node_name,
            "node_type": node_type,
            "related_roads": ";".join(road_list),
            "road_count": len(road_list)
        })
        node_id_counter += 1

    # 5. 合并重复节点（容差2米）
    nodes_gdf = gpd.GeoDataFrame(all_nodes, crs=roads_gdf.crs)
    nodes_gdf = nodes_gdf.dissolve(
        by=nodes_gdf.geometry.buffer(2.0),
        aggfunc={
            "node_id": "first",
            "node_name": "first",
            "node_type": "first",
            "related_roads": lambda x: ";".join(set(x.str.cat(sep=";").split(";"))),
            "road_count": "max"
        }
    ).reset_index(drop=True)

    # 重新生成连续ID
    nodes_gdf["node_id"] = [f"{row['node_type'][:2]}{i+1:04d}" for i, row in nodes_gdf.iterrows()]

    # 统计输出
    print(f"\n  📊 节点统计：")
    print(f"    - 总节点数：{len(nodes_gdf):,} 个")
    print(f"    - 交叉点：{len(nodes_gdf[nodes_gdf['node_type']=='交叉点']):,} 个")
    print(f"    - 端点：{len(nodes_gdf[nodes_gdf['node_type']=='端点']):,} 个")
    print(f"  ✅ 步骤1完成：仅保留道路整体端点+交叉点（无任何多余点）")

    return nodes_gdf

def split_roads_by_valid_nodes(roads_gdf: gpd.GeoDataFrame, nodes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    按有效节点拆分道路，生成带唯一ID的道路段
    功能细节：
    - 只按"交叉点+端点"拆分，避免过度拆分
    - 为每个道路段生成双字段名称：语义化名称（交叉点名称）+ ID名称（交叉点ID）
    - 保留原始道路的核心属性，便于追溯
    """
    print("\n" + "=" * 80)
    print("步骤2：按有效节点拆分道路（生成唯一道路段ID+双字段名称）")
    print("=" * 80)

    # 1. 构建节点坐标→节点信息的映射（加速后续匹配）
    node_info_map = {}
    for _, row in nodes_gdf.iterrows():
        coord_key = (round(row.geometry.x, 6), round(row.geometry.y, 6))
        node_info_map[coord_key] = {
            "node_id": row["node_id"],
            "node_name": row["node_name"]
        }

    # 2. 拆分道路（按节点拆分）
    split_road_segments = []  # 存储拆分后的道路段
    segment_id_counter = 1  # 道路段唯一ID计数器
    unnamed_road_count = 0  # 统计无名称道路数量

    print(f"  正在拆分道路（共 {len(roads_gdf):,} 条原始道路）...")
    for idx, row in roads_gdf.iterrows():
        # 输出进度（每1000条道路更新一次）
        if idx % 1000 == 0 and idx > 0:
            print(f"    进度：{idx:,}/{len(roads_gdf):,} 条道路")
        
        # 处理道路名称（尝试多个可能的字段，无名称时自动命名）
        road_name = (row.get('NAME') or row.get('name') or row.get('道路名称') or 
                     row.get('NAME_CHN') or row.get('ROAD_NAME') or row.get('RoadName') or
                     row.get('路名') or row.get('street') or row.get('STREET'))
        
        if road_name is None or str(road_name).strip() == '' or str(road_name).lower() == 'none':
            road_name = f"无名道路_{idx:06d}"
            unnamed_road_count += 1
        else:
            road_name = str(road_name)
        
        # 处理道路几何（支持MultiLineString）
        geom = row.geometry
        lines = list(geom.geoms) if isinstance(geom, MultiLineString) else [geom]
        
        for line in lines:
            line_length = line.length
            if line_length < 1e-3:  # 过滤极短道路（长度接近0，无意义）
                continue
            
            # 筛选当前道路边界框内的节点（缩小匹配范围，提升效率）
            line_bbox = line.bounds
            # 用cx索引快速筛选边界框内的节点
            candidate_nodes = nodes_gdf.cx[
                line_bbox[0]:line_bbox[2],  # x范围（最小x到最大x）
                line_bbox[1]:line_bbox[3]   # y范围（最小y到最大y）
            ].copy()
            
            if candidate_nodes.empty:  # 无匹配节点，跳过当前线段
                continue
            
            # 计算节点到当前道路的距离（确保是数值型，避免之前的类型错误）
            candidate_nodes["distance_to_road"] = candidate_nodes.geometry.distance(line)
            # 只保留道路上的节点（距离≤NODE_TOLERANCE，视为在道路上）
            road_nodes = candidate_nodes[candidate_nodes["distance_to_road"] < NODE_TOLERANCE].copy()
            
            if len(road_nodes) < 2:  # 节点数量<2，无法拆分，跳过
                continue
            
            # 按节点在道路上的"投影距离"排序（确保拆分顺序正确，从起点到终点）
            road_nodes["project_distance"] = road_nodes.geometry.apply(lambda p: line.project(p))
            road_nodes = road_nodes.sort_values("project_distance").reset_index(drop=True)

            # 按排序后的节点拆分道路，生成道路段
            for i in range(len(road_nodes) - 1):
                # 获取当前段的起点和终点节点
                start_node = road_nodes.iloc[i]
                end_node = road_nodes.iloc[i + 1]
                
                # 计算道路段的起止距离（在原始道路上的投影位置）
                start_dist = start_node["project_distance"]
                end_dist = end_node["project_distance"]
                
                # 生成道路段几何（从起点投影点到终点投影点的线段）
                start_point = line.interpolate(start_dist)
                end_point = line.interpolate(end_dist)
                segment_geom = LineString([start_point, end_point])
                
                # 计算道路段长度（米）
                segment_length = segment_geom.length
                if segment_length < 1e-3:  # 过滤极短道路段（无意义）
                    continue
                
                # 双字段名称：1.语义化名称（交叉点名称） 2.ID名称（交叉点ID）
                segment_name = f"{start_node['node_name']}到{end_node['node_name']}"  # 语义化名称
                segment_name_by_id = f"{start_node['node_id']}到{end_node['node_id']}"  # 交叉点ID名称
                
                # 组装道路段数据（保留原始道路属性，便于追溯）
                segment_data = {
                    "geometry": segment_geom,  # 道路段几何（线）
                    "road_segment_id": f"ROAD_SEG_{segment_id_counter:06d}",  # 道路段唯一ID（6位补零）
                    "original_road_name": road_name,  # 原始道路名称
                    "segment_name": segment_name,  # 字段1：语义化名称（交叉点名称）
                    "segment_name_by_id": segment_name_by_id,  # 字段2：ID名称（交叉点ID）
                    "start_node_id": start_node["node_id"],  # 起点节点ID
                    "end_node_id": end_node["node_id"],  # 终点节点ID
                    "start_node_name": start_node["node_name"],  # 起点节点名称
                    "end_node_name": end_node["node_name"],  # 终点节点名称
                    "segment_length_m": segment_length,  # 道路段长度（米）
                    "original_road_idx": idx  # 原始道路在输入数据中的索引
                }
                
                # 添加原始道路的其他属性（前缀"orig_"，避免与新属性冲突）
                original_attrs = row.to_dict()
                del original_attrs["geometry"]  # 移除几何属性（已重新生成）
                for attr_key, attr_val in original_attrs.items():
                    segment_data[f"orig_{attr_key}"] = attr_val
                
                split_road_segments.append(segment_data)
                segment_id_counter += 1

    # 生成拆分后的道路段数据集
    split_roads_gdf = gpd.GeoDataFrame(split_road_segments, crs=roads_gdf.crs)

    # 输出拆分统计信息
    print(f"\n  📊 道路拆分统计：")
    print(f"    - 原始道路数：{len(roads_gdf):,} 条")
    print(f"    - 拆分后道路段数：{len(split_roads_gdf):,} 条")
    print(f"    - 平均每条道路拆分段数：{len(split_roads_gdf)/len(roads_gdf):.1f} 段")
    
    # 道路名称统计
    named_road_count = len(roads_gdf) - unnamed_road_count
    print(f"\n  📊 道路名称统计：")
    print(f"    - 有原始名称：{named_road_count:,} 条 ({named_road_count/len(roads_gdf)*100:.1f}%)")
    print(f"    - 无名称（自动命名）：{unnamed_road_count:,} 条 ({unnamed_road_count/len(roads_gdf)*100:.1f}%)")
    
    if unnamed_road_count == len(roads_gdf):
        print(f"    ⚠️  警告：所有道路都没有名称！")
        print(f"    💡 建议：检查道路数据的字段，可能名称字段不是'NAME'")
    elif unnamed_road_count > len(roads_gdf) * 0.5:
        print(f"    ⚠️  提示：超过50%的道路没有名称")
    
    print(f"  ✅ 步骤2完成：道路拆分成功，生成双字段名称的道路段")

    return split_roads_gdf


def split_pipelines_by_10m(pipelines_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    强制按10m拆分管线，保留原始管道ID和分段序号
    功能细节：
    - 无论原始管线长度，统一拆分为≤10m的线段（最后一段可能不足10m）
    - 为每个10m管线段生成唯一ID（原始管道ID_分段序号）
    - 保留原始管线的核心属性，便于追溯
    - 处理MultiLineString，确保拆分完整
    """
    print("\n" + "=" * 80)
    print(f"步骤3：强制按{PIPELINE_SPLIT_LENGTH}m拆分管线")
    print("=" * 80)

    split_pipeline_segments = []  # 存储拆分后的10m管线段
    unnamed_pipe_count = 0  # 统计无ID的管线数量

    print(f"  正在拆分管线（共 {len(pipelines_gdf):,} 条原始管线）...")
    for idx, row in pipelines_gdf.iterrows():
        # 输出进度（每100条管线更新一次）
        if idx % 100 == 0 and idx > 0:
            print(f"    进度：{idx:,}/{len(pipelines_gdf):,} 条管线")
        
        # 处理原始管道ID（无ID时自动生成）
        original_pipe_id = row.get('id') or row.get('ID') or row.get('pipe_id')
        if original_pipe_id is None or str(original_pipe_id).strip() == '':
            original_pipe_id = f"PIPE_{idx:06d}"
            unnamed_pipe_count += 1
        else:
            original_pipe_id = str(original_pipe_id)
        
        # 处理管线几何（支持MultiLineString）
        geom = row.geometry
        lines = list(geom.geoms) if isinstance(geom, MultiLineString) else [geom]
        segment_seq_counter = 1  # 分段序号计数器（按原始管线内部分段）

        for line in lines:
            line_length = line.length
            if line_length < 1e-3:  # 过滤极短管线（无意义）
                continue
            
            # 计算拆分段数：向上取整（确保最后一段不足10m也保留）
            num_segments = int(np.ceil(line_length / PIPELINE_SPLIT_LENGTH))
            
            # 按10m长度拆分当前管线
            for seg_idx in range(num_segments):
                # 计算当前段的起止距离
                start_dist = seg_idx * PIPELINE_SPLIT_LENGTH
                end_dist = min((seg_idx + 1) * PIPELINE_SPLIT_LENGTH, line_length)
                
                # 获取当前段的起点和终点（在原始管线上插值）
                start_point = line.interpolate(start_dist)
                end_point = line.interpolate(end_dist)
                
                # 生成10m管线段几何（线）
                segment_geom = LineString([start_point, end_point])
                segment_length = segment_geom.length  # 实际长度（最后一段可能不足10m）
                
                # 生成管线段唯一ID（格式：原始管道ID_S分段序号，如PIPE_000001_S001）
                pipe_segment_id = f"{original_pipe_id}_S{segment_seq_counter:03d}"
                
                # 组装管线段数据
                segment_data = {
                    "geometry": segment_geom,  # 管线段几何（线）
                    "pipe_segment_id": pipe_segment_id,  # 10m管线段唯一ID
                    "original_pipe_id": original_pipe_id,  # 原始管道ID（核心关联字段）
                    "segment_seq": segment_seq_counter,  # 原始管道内的分段序号
                    "segment_length_m": segment_length,  # 管线段实际长度（米）
                    "is_last_segment": (seg_idx == num_segments - 1),  # 是否为最后一段
                    "original_pipe_idx": idx  # 原始管线在输入数据中的索引
                }
                
                # 添加原始管线的其他属性（前缀"orig_"，避免与新属性冲突）
                original_attrs = row.to_dict()
                del original_attrs["geometry"]  # 移除几何属性（已重新生成）
                for attr_key, attr_val in original_attrs.items():
                    segment_data[f"orig_{attr_key}"] = attr_val
                
                split_pipeline_segments.append(segment_data)
                segment_seq_counter += 1

    # 生成拆分后的10m管线段数据集
    split_pipes_gdf = gpd.GeoDataFrame(split_pipeline_segments, crs=pipelines_gdf.crs)

    # 输出拆分统计信息
    print(f"\n  📊 管线拆分统计：")
    print(f"    - 原始管线数：{len(pipelines_gdf):,} 条")
    print(f"    - 10m管线段数：{len(split_pipes_gdf):,} 条")
    print(f"    - 平均每条管线拆分段数：{len(split_pipes_gdf)/len(pipelines_gdf):.1f} 段")
    print(f"    - 拆分后管线平均长度：{split_pipes_gdf['segment_length_m'].mean():.2f} 米")
    if unnamed_pipe_count > 0:
        print(f"    - 无ID管线数：{unnamed_pipe_count:,} 条（已自动生成ID）")
    print(f"  ✅ 步骤3完成：10m管线拆分成功")

    return split_pipes_gdf


def match_pipelines_to_road_segments(split_pipes_gdf: gpd.GeoDataFrame, split_roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    10m管线段匹配最近的道路段（核心关联步骤）
    功能细节：
    - 为每个10m管线段匹配"距离最近"的道路段（100%匹配率）
    - 优先使用空间索引加速，如果找不到候选则全局搜索
    - 不再过滤距离，确保每条管线都能匹配到最近的道路
    """
    print("\n" + "=" * 80)
    print("步骤4：10m管线段匹配最近道路段（强制100%匹配）")
    print("=" * 80)
    print(f"  匹配策略：")
    print(f"    - 优先使用空间索引（搜索缓冲区：{SEARCH_BUFFER}米）")
    print(f"    - 如果找不到候选，则全局搜索最近道路")
    print(f"    - 不限制匹配距离，确保100%匹配率 ✅")

    # 1. 预处理：创建道路段空间索引（大幅提升匹配效率）
    road_sindex = split_roads_gdf.sindex
    matched_pipeline_segments = []  # 存储匹配成功的管线段
    
    # 诊断统计
    sindex_match_count = 0  # 空间索引匹配数量
    global_search_count = 0  # 全局搜索数量
    far_distance_count = 0  # 距离>MAX_MATCH_DISTANCE的数量（仅警告）

    print(f"\n  正在匹配管线-道路（共 {len(split_pipes_gdf):,} 个10m管线段）...")
    for idx, row in split_pipes_gdf.iterrows():
        # 输出进度（每500个管线段更新一次）
        if idx % 500 == 0 and idx > 0:
            print(f"    进度：{idx:,}/{len(split_pipes_gdf):,} 个管线段（空间索引：{sindex_match_count:,}，全局搜索：{global_search_count:,}）")
        
        pipe_geom = row.geometry
        pipe_segment_id = row["pipe_segment_id"]
        original_pipe_id = row["original_pipe_id"]
        
        # 策略1：先尝试用空间索引查找候选道路段（使用缓冲区扩大范围）
        pipe_buffer = pipe_geom.buffer(SEARCH_BUFFER)
        candidate_road_idx = list(road_sindex.query(pipe_buffer, predicate='intersects'))
        
        if candidate_road_idx:
            # 找到候选道路，计算距离并找最近的
            candidate_roads = split_roads_gdf.iloc[candidate_road_idx].copy()
            candidate_roads["distance_to_pipe"] = candidate_roads.geometry.distance(pipe_geom)
            nearest_road = candidate_roads.sort_values("distance_to_pipe").iloc[0]
            min_distance = nearest_road["distance_to_pipe"]
            sindex_match_count += 1
        else:
            # 策略2：空间索引找不到候选，全局搜索最近的道路段（保证100%匹配）
            distances = split_roads_gdf.geometry.distance(pipe_geom)
            nearest_idx = distances.idxmin()
            nearest_road = split_roads_gdf.loc[nearest_idx]
            min_distance = distances.min()
            global_search_count += 1
        
        # 统计距离较远的情况（仅作警告，不过滤）
        if min_distance > MAX_MATCH_DISTANCE:
            far_distance_count += 1
        
        # 关联道路段信息，组装匹配数据
        matched_data = row.to_dict()
        matched_data.update({
            "matched_road_segment_id": nearest_road["road_segment_id"],  # 匹配的道路段唯一ID（核心关联字段）
            "matched_original_road_name": nearest_road["original_road_name"],  # 匹配的原始道路名称
            "matched_road_segment_name": nearest_road["segment_name"],  # 匹配的道路段语义化名称
            "distance_to_road_m": min_distance,  # 管线段到道路段的距离（米）
            "matched_start_node_id": nearest_road["start_node_id"],  # 匹配道路段的起点节点ID
            "matched_end_node_id": nearest_road["end_node_id"]  # 匹配道路段的终点节点ID
        })
        
        matched_pipeline_segments.append(matched_data)

    # 生成匹配后的管线段数据集
    matched_pipes_gdf = gpd.GeoDataFrame(matched_pipeline_segments, crs=split_pipes_gdf.crs)

    # 输出详细匹配统计信息
    match_rate = (len(matched_pipes_gdf) / len(split_pipes_gdf)) * 100 if len(split_pipes_gdf) > 0 else 0
    print(f"\n  📊 匹配统计（100%强制匹配）：")
    print(f"    - 总10m管线段数：{len(split_pipes_gdf):,} 个")
    print(f"    - 匹配成功数：{len(matched_pipes_gdf):,} 个 ✅")
    print(f"    - 匹配率：{match_rate:.1f}% {'✅' if match_rate == 100 else '⚠️'}")
    print(f"\n  📊 匹配方式统计：")
    print(f"    - 空间索引匹配：{sindex_match_count:,} 个 ({sindex_match_count/len(split_pipes_gdf)*100:.1f}%)")
    print(f"    - 全局搜索匹配：{global_search_count:,} 个 ({global_search_count/len(split_pipes_gdf)*100:.1f}%)")
    
    if len(matched_pipes_gdf) > 0:
        print(f"\n  📊 距离统计：")
        print(f"    - 平均匹配距离：{matched_pipes_gdf['distance_to_road_m'].mean():.2f} 米")
        print(f"    - 最大匹配距离：{matched_pipes_gdf['distance_to_road_m'].max():.2f} 米")
        print(f"    - 最小匹配距离：{matched_pipes_gdf['distance_to_road_m'].min():.2f} 米")
        
        # 距离分布统计
        dist_0_10 = len(matched_pipes_gdf[matched_pipes_gdf['distance_to_road_m'] <= 10])
        dist_10_20 = len(matched_pipes_gdf[(matched_pipes_gdf['distance_to_road_m'] > 10) & (matched_pipes_gdf['distance_to_road_m'] <= 20)])
        dist_20_50 = len(matched_pipes_gdf[(matched_pipes_gdf['distance_to_road_m'] > 20) & (matched_pipes_gdf['distance_to_road_m'] <= 50)])
        dist_50_100 = len(matched_pipes_gdf[(matched_pipes_gdf['distance_to_road_m'] > 50) & (matched_pipes_gdf['distance_to_road_m'] <= 100)])
        dist_100_plus = len(matched_pipes_gdf[matched_pipes_gdf['distance_to_road_m'] > 100])
        
        print(f"\n  📊 距离分布：")
        print(f"    - 0-10米：{dist_0_10:,} 个 ({dist_0_10/len(matched_pipes_gdf)*100:.1f}%) ✅ 紧贴道路")
        print(f"    - 10-20米：{dist_10_20:,} 个 ({dist_10_20/len(matched_pipes_gdf)*100:.1f}%) ✅ 靠近道路")
        print(f"    - 20-50米：{dist_20_50:,} 个 ({dist_20_50/len(matched_pipes_gdf)*100:.1f}%) ⚠️ 距离较远")
        if dist_50_100 > 0:
            print(f"    - 50-100米：{dist_50_100:,} 个 ({dist_50_100/len(matched_pipes_gdf)*100:.1f}%) ⚠️ 距离很远")
        if dist_100_plus > 0:
            print(f"    - >100米：{dist_100_plus:,} 个 ({dist_100_plus/len(matched_pipes_gdf)*100:.1f}%) ⚠️⚠️ 极远距离")
        
        # 警告信息
        if far_distance_count > 0:
            print(f"\n  ⚠️  注意：{far_distance_count:,} 个管线段距离道路 >{MAX_MATCH_DISTANCE}米")
            print(f"     这些管线段仍然被匹配，但距离较远，建议检查数据")
    
    print(f"  ✅ 步骤4完成：管线-道路100%匹配成功")

    return matched_pipes_gdf


def generate_risk_units_by_pipe_road(matched_pipes_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    核心步骤：按「原始管道ID + 匹配道路段ID」生成风险单元
    功能逻辑：同一根原始管道中，所有匹配到同一段道路的10m管线段 → 合并为一个风险单元
    功能细节：
    - 合并同一单元内的所有10m管线段几何（生成MultiLineString）
    - 统计单元内管线段数量、总长度等核心信息
    - 语义化命名风险单元：管道ID + 路段名称（起点到终点）
    - 保留核心关联ID，便于追溯
    """
    print("\n" + "=" * 80)
    print("步骤5：生成风险评估单元（原始管道ID + 道路段ID）")
    print("=" * 80)

    # 1. 按核心关联字段分组：原始管道ID + 匹配道路段ID
    group_key = ["original_pipe_id", "matched_road_segment_id"]
    grouped = matched_pipes_gdf.groupby(group_key)
    risk_units = []  # 存储风险单元数据
    risk_unit_id_counter = 1  # 风险单元唯一ID计数器

    print(f"  正在生成风险单元（共 {len(grouped)} 个分组）...")
    for (original_pipe_id, road_segment_id), group in grouped:
        # 合并当前分组内的所有10m管线段几何（生成MultiLineString，若只有1段则为LineString）
        merged_geom = unary_union(group["geometry"])
        
        # 统计当前风险单元的核心信息
        total_pipe_segments = len(group)  # 单元内10m管线段数量
        total_pipe_length = group["segment_length_m"].sum()  # 单元内管线总长度（米）
        avg_distance_to_road = group["distance_to_road_m"].mean()  # 平均距离道路长度（米）
        max_distance_to_road = group["distance_to_road_m"].max()  # 最大距离道路长度（米）
        # 获取关联的道路名称和道路段名称（取分组内第一条数据的值，同一分组内一致）
        road_name = group["matched_original_road_name"].iloc[0]
        road_segment_name = group["matched_road_segment_name"].iloc[0]  # 格式如"XX路与YY路交叉点到ZZ路端点"
        # 获取关联的原始管道ID列表（同一分组内只有一个原始管道ID）
        original_pipe_ids = group["original_pipe_id"].unique()
        # 获取单元内所有10m管线段的ID（用分号分隔）
        pipe_segment_ids = ";".join(group["pipe_segment_id"].tolist())

        # 2. 语义化命名风险单元：管道ID + 路段名称（起点到终点）
        # 修改：使用路段名称而不是路段ID
        risk_unit_name = f"PIPE_{original_pipe_id}_{road_segment_name}_风险单元"

        # 3. 组装风险单元数据
        risk_units.append({
            "geometry": merged_geom,  # 单元几何（合并后的线/多线）
            "risk_unit_id": f"RISK_UNIT_{risk_unit_id_counter:06d}",  # 风险单元唯一ID
            "risk_unit_name": risk_unit_name,  # 语义化名称（管道ID+路段名称）
            "original_pipe_id": original_pipe_id,  # 关联原始管道ID
            "matched_road_segment_id": road_segment_id,  # 关联道路段ID
            "matched_road_name": road_name,  # 关联道路名称
            "matched_road_segment_name": road_segment_name,  # 关联道路段名称（起点到终点）
            "total_pipe_segments": total_pipe_segments,  # 单元内10m管线段数量
            "total_pipe_length_m": total_pipe_length,  # 单元内管线总长度（米）
            "avg_distance_to_road_m": avg_distance_to_road,  # 平均距离道路（米）
            "max_distance_to_road_m": max_distance_to_road,  # 最大距离道路（米）
            "pipe_segment_ids": pipe_segment_ids,  # 单元内所有10m管线段ID（分号分隔）
            "original_pipe_count": len(original_pipe_ids)  # 关联原始管道数量（固定为1）
        })
        risk_unit_id_counter += 1

    # 生成风险单元数据集
    risk_units_gdf = gpd.GeoDataFrame(risk_units, crs=matched_pipes_gdf.crs)

    # 输出风险单元统计信息
    print(f"\n  📊 风险单元统计：")
    print(f"    - 风险单元总数：{len(risk_units_gdf):,} 个")
    print(f"    - 平均每个单元包含10m管线段数：{risk_units_gdf['total_pipe_segments'].mean():.1f} 段")
    print(f"    - 平均每个单元管线总长度：{risk_units_gdf['total_pipe_length_m'].mean():.2f} 米")
    
    # 显示风险单元命名示例
    print(f"\n  📋 风险单元命名示例（前3条）：")
    for i, row in risk_units_gdf.head(3).iterrows():
        print(f"    {i+1}. {row['risk_unit_name']}")
    
    print(f"  ✅ 步骤5完成：风险评估单元生成成功")

    return risk_units_gdf


def main():
    """主函数：串联所有步骤，统一执行流程、保存结果"""
    print("=" * 80)
    print("风险评估单元划分工具（增强诊断版）")
    print("核心逻辑：原始管道ID + 拆分后道路段ID → 风险单元")
    print("=" * 80)
    
    # 显示当前配置参数
    print("\n📋 当前配置参数：")
    print(f"  - 管线拆分长度：{PIPELINE_SPLIT_LENGTH} 米")
    print(f"  - 节点合并容差：{NODE_TOLERANCE} 米")
    print(f"  - 最大匹配距离：{MAX_MATCH_DISTANCE} 米 ⚠️ 重要参数")
    print(f"  - 搜索缓冲区：{SEARCH_BUFFER} 米 ⚠️ 重要参数")
    print(f"  - 投影坐标系：{PROJECTED_CRS}")
    print(f"\n💡 如果匹配率低，可以调整以下参数：")
    print(f"  - 增大 MAX_MATCH_DISTANCE（允许更远的管线-道路匹配）")
    print(f"  - 增大 SEARCH_BUFFER（扩大搜索范围）")

    # 1. 初始化输出目录（不存在则创建）
    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(exist_ok=True)
    print(f"\n📁 输出目录：{output_dir.absolute()}")

    try:
        # 2. 加载输入数据（道路+管线）
        print("\n" + "=" * 80)
        print("加载输入数据")
        print("=" * 80)
        roads_gdf = load_data(INPUT_ROAD_SHP)
        pipes_gdf = load_data(INPUT_PIPELINE_SHP)
        
        # 诊断：输出道路数据的所有字段名
        print("\n" + "=" * 80)
        print("数据字段诊断")
        print("=" * 80)
        print(f"  道路数据字段列表（共 {len(roads_gdf.columns)} 个字段）：")
        for i, col in enumerate(roads_gdf.columns, 1):
            # 显示字段名和前3个非空值的示例
            non_null_values = roads_gdf[col].dropna().head(3).tolist()
            if non_null_values:
                print(f"    {i:2d}. {col:20s} → 示例: {non_null_values}")
            else:
                print(f"    {i:2d}. {col:20s} → (全部为空)")
        
        # 尝试识别可能的道路名称字段
        possible_name_fields = [col for col in roads_gdf.columns if any(
            keyword in col.upper() for keyword in ['NAME', 'ROAD', '路', 'STREET', '街']
        )]
        if possible_name_fields:
            print(f"\n  🔍 可能包含道路名称的字段: {', '.join(possible_name_fields)}")
        else:
            print(f"\n  ⚠️  警告：未找到明显的道路名称字段")
        
        print(f"\n  管线数据字段列表（共 {len(pipes_gdf.columns)} 个字段）：")
        for i, col in enumerate(pipes_gdf.columns[:10], 1):  # 只显示前10个
            non_null_values = pipes_gdf[col].dropna().head(3).tolist()
            if non_null_values:
                print(f"    {i:2d}. {col:20s} → 示例: {non_null_values}")
            else:
                print(f"    {i:2d}. {col:20s} → (全部为空)")
        if len(pipes_gdf.columns) > 10:
            print(f"    ... 还有 {len(pipes_gdf.columns) - 10} 个字段未显示")

        # 3. 转换为投影坐标系（单位：米），确保拆分按实际距离计算
        print("\n" + "=" * 80)
        print("转换为投影坐标系（单位：米）")
        print("=" * 80)
        # 先将道路和管线转为投影坐标系（单位米）
        print(f"  正在将道路数据从 {roads_gdf.crs} 转为 {PROJECTED_CRS}（单位：米）...")
        roads_proj_gdf = roads_gdf.to_crs(PROJECTED_CRS)
        print(f"  正在将管线数据从 {pipes_gdf.crs} 转为 {PROJECTED_CRS}（单位：米）...")
        pipes_proj_gdf = pipes_gdf.to_crs(PROJECTED_CRS)
        print(f"  ✅ 坐标系转换完成，当前单位：米")

        # 4. 核心流程执行（使用投影坐标系数据，确保单位是米）
        nodes_gdf = extract_valid_intersections(roads_proj_gdf)  # 步骤1：提取有效节点
        split_roads_gdf = split_roads_by_valid_nodes(roads_proj_gdf, nodes_gdf)  # 步骤2：拆分道路
        split_pipes_gdf = split_pipelines_by_10m(pipes_proj_gdf)  # 步骤3：10m拆分管线（此时单位是米）
        matched_pipes_gdf = match_pipelines_to_road_segments(split_pipes_gdf, split_roads_gdf)  # 步骤4：匹配
        risk_units_gdf = generate_risk_units_by_pipe_road(matched_pipes_gdf)  # 步骤5：生成风险单元

        # 5. 将结果转回经纬度坐标系（可选，方便QGIS/ArcGIS显示）
        print("\n" + "=" * 80)
        print("将结果转回经纬度坐标系（EPSG:4326）")
        print("=" * 80)
        nodes_gdf = nodes_gdf.to_crs("EPSG:4326")
        split_roads_gdf = split_roads_gdf.to_crs("EPSG:4326")
        split_pipes_gdf = split_pipes_gdf.to_crs("EPSG:4326")
        matched_pipes_gdf = matched_pipes_gdf.to_crs("EPSG:4326")
        risk_units_gdf = risk_units_gdf.to_crs("EPSG:4326")
        
        # 更新风险单元的经纬度信息
        if len(risk_units_gdf) > 0:
            risk_units_gdf["center_lon"] = risk_units_gdf.geometry.centroid.x
            risk_units_gdf["center_lat"] = risk_units_gdf.geometry.centroid.y
        
        print(f"  ✅ 坐标系转换完成")
        
        # 保存节点结果
        nodes_output = output_dir / OUTPUT_INTERSECTIONS
        nodes_gdf.to_file(nodes_output, encoding='utf-8')
        print(f"  ✅ 已保存：{nodes_output.name}")
        
        # 保存拆分后道路段结果
        roads_output = output_dir / OUTPUT_SPLIT_ROADS
        split_roads_gdf.to_file(roads_output, encoding='utf-8')
        print(f"  ✅ 已保存：{roads_output.name}")
        
        # 保存10m拆分管线结果
        pipes_output = output_dir / OUTPUT_SPLIT_PIPELINES
        split_pipes_gdf.to_file(pipes_output, encoding='utf-8')
        print(f"  ✅ 已保存：{pipes_output.name}")
        
        # 保存管线-道路匹配结果
        matched_output = output_dir / OUTPUT_MATCHED_PIPELINES
        matched_pipes_gdf.to_file(matched_output, encoding='utf-8')
        print(f"  ✅ 已保存：{matched_output.name}")
        
        # 保存风险单元结果
        risk_units_output = output_dir / OUTPUT_RISK_UNITS
        risk_units_gdf.to_file(risk_units_output, encoding='utf-8')
        print(f"  ✅ 已保存：{risk_units_output.name}")

        # 6. 额外导出：管道-道路关联表（CSV格式，Excel可直接打开）
        csv_output = output_dir / OUTPUT_RELATION_CSV
        # 选择核心关联字段，便于核对
        relation_columns = [
            "pipe_segment_id", "original_pipe_id", "segment_seq", "segment_length_m",
            "matched_road_segment_id", "matched_original_road_name", "matched_road_segment_name",
            "distance_to_road_m"
        ]
        relation_df = matched_pipes_gdf[relation_columns].copy()
        # 保存CSV（编码UTF-8-SIG，确保中文正常显示）
        relation_df.to_csv(csv_output, index=False, encoding='utf-8-sig')
        print(f"  ✅ 已保存：{csv_output.name}（Excel可直接打开）")

        # 7. 新增：导出风险单元详细表（CSV格式，Excel可直接打开）
        risk_excel_output = output_dir / OUTPUT_RISK_UNIT_EXCEL
        # 选择要导出的列
        risk_export_columns = [
            "risk_unit_id", "risk_unit_name", 
            "original_pipe_id", "matched_road_segment_id", 
            "matched_road_name", "matched_road_segment_name",
            "total_pipe_segments", "total_pipe_length_m", 
            "avg_distance_to_road_m", "max_distance_to_road_m",
            "center_lon", "center_lat"
        ]
        # 过滤存在的列
        risk_export_columns = [c for c in risk_export_columns if c in risk_units_gdf.columns]
        risk_export_df = risk_units_gdf[risk_export_columns].copy()
        
        # 重命名列为中文
        column_rename = {
            "risk_unit_id": "风险单元ID",
            "risk_unit_name": "风险单元名称",
            "original_pipe_id": "原始管道ID",
            "matched_road_segment_id": "道路段ID",
            "matched_road_name": "道路名称",
            "matched_road_segment_name": "路段位置描述",
            "total_pipe_segments": "包含管线段数",
            "total_pipe_length_m": "管线总长度(米)",
            "avg_distance_to_road_m": "平均距道路(米)",
            "max_distance_to_road_m": "最大距道路(米)",
            "center_lon": "中心经度",
            "center_lat": "中心纬度"
        }
        risk_export_df = risk_export_df.rename(columns=column_rename)
        risk_export_df.to_csv(risk_excel_output, index=False, encoding='utf-8-sig')
        print(f"  ✅ 已保存：{risk_excel_output.name}（风险单元详细表，Excel可直接打开）")

        # 8. 输出最终总结
        print("\n" + "=" * 80)
        print("🎉 全部步骤执行完成！")
        print("=" * 80)
        print(f"\n📋 生成文件清单（保存至：{output_dir.absolute()}）：")
        print(f"  1. {OUTPUT_INTERSECTIONS} → 有效节点（交叉点+端点，带语义化名称）")
        print(f"  2. {OUTPUT_SPLIT_ROADS} → 拆分后道路段（带唯一ID和语义化名称）")
        print(f"  3. {OUTPUT_SPLIT_PIPELINES} → 10m拆分管线段（带原始管道ID和分段序号）")
        print(f"  4. {OUTPUT_MATCHED_PIPELINES} → 管线-道路匹配结果（带匹配距离）")
        print(f"  5. {OUTPUT_RISK_UNITS} → 风险评估单元（按管道ID+道路段ID分组）")
        print(f"  6. {OUTPUT_RELATION_CSV} → 管道-道路关联表（Excel可直接打开，便于核对）")
        print(f"  7. {OUTPUT_RISK_UNIT_EXCEL} → 风险单元详细表（Excel可直接打开）✨新增")
        print("\n💡 核心查看建议：")
        print(f"  - 风险单元核心信息：打开 {OUTPUT_RISK_UNITS}，查看属性表中的 risk_unit_name、original_pipe_id、matched_road_segment_id")
        print(f"  - 管道-道路关联核对：用Excel打开 {OUTPUT_RELATION_CSV}，直接查看每个10m管线段的匹配关系")
        print(f"  - 风险单元详细表：用Excel打开 {OUTPUT_RISK_UNIT_EXCEL}，查看完整的风险单元列表")

    except Exception as e:
        # 捕获异常，输出详细错误信息，便于排查
        print(f"\n" + "=" * 80)
        print("❌ 程序执行失败！错误信息如下：")
        print("=" * 80)
        print(f"错误类型：{type(e).__name__}")
        print(f"错误详情：{str(e)}")
        print("\n💡 排查建议：")
        print(f"  1. 检查输入文件路径是否正确（尤其是空格、特殊字符）")
        print(f"  2. 检查输入文件是否损坏（可用QGIS打开验证）")
        print(f"  3. 检查是否安装所有依赖库（执行：pip install geopandas pandas shapely numpy）")
        # 抛出异常，便于开发者调试
        import traceback
        traceback.print_exc()


# 程序入口：确保只有直接运行脚本时才执行main函数
if __name__ == "__main__":
    main()