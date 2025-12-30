#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险评估单元划分工具
基于路网和管线数据进行风险评估单元划分

主要步骤：
1. 将路网按照交点、拐点、重合点进行拆分
2. 进行交叉点命名和编号
3. 给拆分后的道路进行命名（使用两端交叉点）
4. 对管道按固定长度（10m）拆分
5. 空间连接：每条管线匹配最近道路
6. 按道路名融合管线
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString
from shapely.ops import split, linemerge, unary_union
import numpy as np
from pathlib import Path
from typing import List, Dict, Tuple
import warnings
warnings.filterwarnings('ignore')


# ==================== 配置区域 ====================
# 输入文件
INPUT_ROAD_SHP = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\output_roads_by_YunNan_province\曲靖市道路信息\曲靖市道路信息.shp"           # 道路网络数据
INPUT_PIPELINE_SHP = r"E:\0_inspur\1008YunNan\0000最终输出\Gas\马龙区merge带管径4490偏移后修改后标定后zlzw.shp"       # 管线数据（可以是JSON）

# 输出目录
OUTPUT_DIR = r"E:\0_inspur\1008YunNan\0000最终输出\Drainage\风险单元划分gasmalong"

# 拆分参数
PIPELINE_SPLIT_LENGTH = 10.0  # 管线拆分长度（米）
TOLERANCE = 0.01              # 空间容差（用于判断点是否重合）

# 输出文件名
OUTPUT_INTERSECTIONS = "交叉点.shp"
OUTPUT_SPLIT_ROADS = "拆分后道路.shp"
OUTPUT_SPLIT_PIPELINES = "拆分后管线.shp"
OUTPUT_MATCHED_PIPELINES = "管线匹配道路.shp"
OUTPUT_MERGED_RISK_UNITS = "风险评估单元.shp"

# ==================== 配置结束 ====================


def load_data(file_path: str) -> gpd.GeoDataFrame:
    """
    加载空间数据（SHP或JSON格式）
    
    Args:
        file_path: 文件路径
        
    Returns:
        GeoDataFrame: 空间数据
    """
    print(f"正在加载数据: {file_path}")
    
    try:
        if file_path.endswith('.json') or file_path.endswith('.geojson'):
            gdf = gpd.read_file(file_path)
        else:
            try:
                gdf = gpd.read_file(file_path, encoding='utf-8')
            except:
                gdf = gpd.read_file(file_path, encoding='gbk')
    except Exception as e:
        print(f"  ✗ 加载失败: {e}")
        raise
    
    print(f"  ✓ 加载成功")
    print(f"  - 要素数量: {len(gdf):,}")
    print(f"  - 坐标系: {gdf.crs}")
    print(f"  - 几何类型: {gdf.geometry.type.unique()}")
    
    return gdf


def extract_intersection_points(roads_gdf: gpd.GeoDataFrame, tolerance: float = 0.01) -> gpd.GeoDataFrame:
    """
    步骤1-2: 提取路网的所有交点（交叉点、端点、拐点）并命名编号
    
    Args:
        roads_gdf: 道路数据
        tolerance: 空间容差
        
    Returns:
        GeoDataFrame: 交叉点数据（包含交叉点名称和ID）
    """
    print("\n" + "=" * 80)
    print("步骤1-2: 提取交叉点并命名编号")
    print("=" * 80)
    
    # 收集所有点
    all_points = []
    point_road_names = {}  # {点坐标: [道路名称列表]}
    
    print("正在提取所有端点和拐点...")
    total_roads = len(roads_gdf)
    print(f"  总道路数: {total_roads:,}")
    
    # 为None名称的道路准备一个计数器
    unnamed_road_counter = 1
    none_count = 0
    
    for idx, row in roads_gdf.iterrows():
        # 显示进度
        if idx % 10000 == 0 and idx > 0:
            print(f"  处理进度: {idx:,}/{total_roads:,} ({idx/total_roads*100:.1f}%)")
        geom = row.geometry
        # 获取道路名称，确保不为None
        road_name = row.get('NAME') or row.get('name') or row.get('道路名称')
        
        # 检查名称是否有效
        if road_name is None or str(road_name).strip() == '' or str(road_name).lower() == 'none':
            road_name = f'道路{unnamed_road_counter:04d}'
            unnamed_road_counter += 1
            none_count += 1
        else:
            road_name = str(road_name)
        
        # 处理MultiLineString
        if isinstance(geom, MultiLineString):
            lines = list(geom.geoms)
        else:
            lines = [geom]
        
        for line in lines:
            coords = list(line.coords)
            
            # 添加所有坐标点（端点和拐点）
            for coord in coords:
                point_key = (round(coord[0], 6), round(coord[1], 6))
                
                if point_key not in point_road_names:
                    point_road_names[point_key] = []
                    all_points.append(Point(coord))
                
                if road_name not in point_road_names[point_key]:
                    point_road_names[point_key].append(road_name)
    
    print(f"  ✓ 提取到 {len(all_points)} 个潜在交叉点")
    if none_count > 0:
        print(f"  - 无名称道路数: {none_count:,} 条 (已自动命名为'道路0001'格式)")
    
    # 筛选真正的交叉点（多于一条道路经过的点）
    print("正在识别交叉点...")
    
    intersection_data = []
    intersection_id = 1
    
    for point in all_points:
        point_key = (round(point.x, 6), round(point.y, 6))
        road_list = point_road_names[point_key]
        
        # 构建交叉点名称
        if len(road_list) >= 2:
            # 真正的交叉点（2条或更多道路）
            intersection_name = "与".join(sorted(road_list[:5]))  # 最多显示5条道路
            if len(road_list) > 5:
                intersection_name += f"等{len(road_list)}路交叉点"
            else:
                intersection_name += "交叉点"
            
            intersection_type = "交叉点"
        else:
            # 端点或拐点
            intersection_name = f"{road_list[0]}_点{intersection_id}"
            intersection_type = "端点/拐点"
        
        intersection_data.append({
            'geometry': point,
            'intersection_id': f'{intersection_id:04d}',
            'intersection_name': intersection_name,
            'road_count': len(road_list),
            'roads': ';'.join(road_list),
            'type': intersection_type
        })
        
        intersection_id += 1
    
    intersections_gdf = gpd.GeoDataFrame(intersection_data, crs=roads_gdf.crs)
    
    print(f"  ✓ 识别完成")
    print(f"  - 总交叉点数: {len(intersections_gdf):,}")
    print(f"  - 真实交叉点: {len(intersections_gdf[intersections_gdf['type']=='交叉点']):,}")
    print(f"  - 端点/拐点: {len(intersections_gdf[intersections_gdf['type']=='端点/拐点']):,}")
    
    return intersections_gdf


def split_roads_at_intersections(roads_gdf: gpd.GeoDataFrame, 
                                  intersections_gdf: gpd.GeoDataFrame,
                                  tolerance: float = 0.01) -> gpd.GeoDataFrame:
    """
    步骤3-4: 在交叉点处拆分道路，并用两端交叉点命名
    
    Args:
        roads_gdf: 道路数据
        intersections_gdf: 交叉点数据
        tolerance: 空间容差
        
    Returns:
        GeoDataFrame: 拆分后的道路数据
    """
    print("\n" + "=" * 80)
    print("步骤3-4: 在交叉点处拆分道路并命名")
    print("=" * 80)
    
    # 创建交叉点的空间索引
    print("正在创建空间索引...")
    intersections_sindex = intersections_gdf.sindex
    
    # 创建点坐标到交叉点信息的映射
    point_to_intersection = {}
    for idx, row in intersections_gdf.iterrows():
        point_key = (round(row.geometry.x, 6), round(row.geometry.y, 6))
        point_to_intersection[point_key] = {
            'id': row['intersection_id'],
            'name': row['intersection_name']
        }
    
    split_roads_data = []
    segment_global_id = 1
    
    print("正在拆分道路...")
    total_roads = len(roads_gdf)
    print(f"  总道路数: {total_roads:,}")
    
    # 为None名称的道路准备一个计数器（与第一步保持一致）
    unnamed_road_counter = 1
    
    for road_idx, road_row in roads_gdf.iterrows():
        if road_idx % 10000 == 0 and road_idx > 0:
            print(f"  处理进度: {road_idx:,}/{total_roads:,} ({road_idx/total_roads*100:.1f}%)")
        
        geom = road_row.geometry
        # 获取道路名称，确保不为None
        road_name = road_row.get('NAME') or road_row.get('name') or road_row.get('道路名称')
        
        # 检查名称是否有效
        if road_name is None or str(road_name).strip() == '' or str(road_name).lower() == 'none':
            road_name = f'道路{unnamed_road_counter:04d}'
            unnamed_road_counter += 1
        else:
            road_name = str(road_name)
        
        # 获取道路的所有属性
        road_attrs = road_row.to_dict()
        del road_attrs['geometry']
        
        # 处理MultiLineString
        if isinstance(geom, MultiLineString):
            lines = list(geom.geoms)
        else:
            lines = [geom]
        
        for line in lines:
            coords = list(line.coords)
            
            # 将道路分成多个小段（每两个连续坐标点之间）
            for i in range(len(coords) - 1):
                start_coord = coords[i]
                end_coord = coords[i + 1]
                
                segment_geom = LineString([start_coord, end_coord])
                
                # 查找起点和终点对应的交叉点
                start_key = (round(start_coord[0], 6), round(start_coord[1], 6))
                end_key = (round(end_coord[0], 6), round(end_coord[1], 6))
                
                start_intersection = point_to_intersection.get(start_key, {
                    'id': f'P{segment_global_id}S',
                    'name': f'点{segment_global_id}起'
                })
                end_intersection = point_to_intersection.get(end_key, {
                    'id': f'P{segment_global_id}E',
                    'name': f'点{segment_global_id}终'
                })
                
                # 构建道路段名称
                segment_name_verbose = f"{start_intersection['name']}到{end_intersection['name']}"
                segment_name_id = f"交叉点{start_intersection['id']}到交叉点{end_intersection['id']}"
                
                # 保存拆分后的道路段
                segment_data = {
                    'geometry': segment_geom,
                    'segment_id': f'SEG{segment_global_id:06d}',
                    'original_road': road_name,
                    'start_intersection_id': start_intersection['id'],
                    'end_intersection_id': end_intersection['id'],
                    'start_intersection_name': start_intersection['name'],
                    'end_intersection_name': end_intersection['name'],
                    'segment_name_verbose': segment_name_verbose,
                    'segment_name_id': segment_name_id,
                    'length_m': segment_geom.length
                }
                
                # 添加原始道路属性
                segment_data.update({f'orig_{k}': v for k, v in road_attrs.items()})
                
                split_roads_data.append(segment_data)
                segment_global_id += 1
    
    split_roads_gdf = gpd.GeoDataFrame(split_roads_data, crs=roads_gdf.crs)
    
    print(f"  ✓ 拆分完成")
    print(f"  - 原始道路数: {len(roads_gdf):,}")
    print(f"  - 拆分后段数: {len(split_roads_gdf):,}")
    print(f"  - 平均每条道路拆分为: {len(split_roads_gdf)/len(roads_gdf):.1f} 段")
    
    return split_roads_gdf


def split_pipelines_by_length(pipelines_gdf: gpd.GeoDataFrame, 
                               split_length: float = 10.0) -> gpd.GeoDataFrame:
    """
    步骤5: 按固定长度拆分管线
    
    Args:
        pipelines_gdf: 管线数据
        split_length: 拆分长度（米）
        
    Returns:
        GeoDataFrame: 拆分后的管线数据
    """
    print("\n" + "=" * 80)
    print(f"步骤5: 按固定长度（{split_length}m）拆分管线")
    print("=" * 80)
    
    split_pipelines_data = []
    
    print("正在拆分管线...")
    total_pipelines = len(pipelines_gdf)
    print(f"  总管线数: {total_pipelines:,}")
    
    for pipe_idx, pipe_row in pipelines_gdf.iterrows():
        if pipe_idx % 100 == 0 and pipe_idx > 0:
            print(f"  处理进度: {pipe_idx:,}/{total_pipelines:,} ({pipe_idx/total_pipelines*100:.1f}%)")
        
        geom = pipe_row.geometry
        pipe_id = pipe_row.get('id', pipe_row.get('ID', pipe_row.get('int_id', f'PIPE_{pipe_idx}')))
        
        # 获取管线的所有属性
        pipe_attrs = pipe_row.to_dict()
        del pipe_attrs['geometry']
        
        # 处理MultiLineString
        if isinstance(geom, MultiLineString):
            lines = list(geom.geoms)
        else:
            lines = [geom]
        
        segment_id = 1
        
        for line in lines:
            total_length = line.length
            
            if total_length <= split_length:
                # 管线长度小于等于拆分长度，不拆分
                segment_data = {
                    'geometry': line,
                    'original_pipe_id': str(pipe_id),
                    'segment_id': f'{pipe_id}_S{segment_id:03d}',
                    'segment_index': segment_id,
                    'segment_length_m': total_length,
                    'is_last_segment': True
                }
                segment_data.update({f'orig_{k}': v for k, v in pipe_attrs.items()})
                split_pipelines_data.append(segment_data)
                segment_id += 1
            else:
                # 按固定长度拆分
                num_segments = int(np.ceil(total_length / split_length))
                
                for i in range(num_segments):
                    start_dist = i * split_length
                    end_dist = min((i + 1) * split_length, total_length)
                    
                    # 使用interpolate方法获取起点和终点
                    start_point = line.interpolate(start_dist)
                    end_point = line.interpolate(end_dist)
                    
                    # 创建段几何
                    # 更精确的方法：获取原始线段上的所有中间点
                    segment_coords = []
                    segment_coords.append((start_point.x, start_point.y))
                    
                    # 添加原始坐标中在这个范围内的点
                    coords = list(line.coords)
                    accumulated_dist = 0
                    for j in range(len(coords) - 1):
                        p1 = Point(coords[j])
                        p2 = Point(coords[j + 1])
                        seg_length = p1.distance(p2)
                        
                        if start_dist < accumulated_dist + seg_length < end_dist:
                            segment_coords.append(coords[j + 1])
                        
                        accumulated_dist += seg_length
                        
                        if accumulated_dist >= end_dist:
                            break
                    
                    segment_coords.append((end_point.x, end_point.y))
                    
                    # 去重相邻重复点
                    segment_coords_unique = [segment_coords[0]]
                    for coord in segment_coords[1:]:
                        if coord != segment_coords_unique[-1]:
                            segment_coords_unique.append(coord)
                    
                    if len(segment_coords_unique) >= 2:
                        segment_geom = LineString(segment_coords_unique)
                        
                        segment_data = {
                            'geometry': segment_geom,
                            'original_pipe_id': str(pipe_id),
                            'segment_id': f'{pipe_id}_S{segment_id:03d}',
                            'segment_index': segment_id,
                            'segment_length_m': segment_geom.length,
                            'is_last_segment': (i == num_segments - 1)
                        }
                        segment_data.update({f'orig_{k}': v for k, v in pipe_attrs.items()})
                        split_pipelines_data.append(segment_data)
                        segment_id += 1
    
    split_pipelines_gdf = gpd.GeoDataFrame(split_pipelines_data, crs=pipelines_gdf.crs)
    
    print(f"  ✓ 拆分完成")
    print(f"  - 原始管线数: {len(pipelines_gdf):,}")
    print(f"  - 拆分后段数: {len(split_pipelines_gdf):,}")
    print(f"  - 平均每条管线拆分为: {len(split_pipelines_gdf)/len(pipelines_gdf):.1f} 段")
    print(f"  - 拆分后管线平均长度: {split_pipelines_gdf['segment_length_m'].mean():.2f} m")
    
    return split_pipelines_gdf


def match_pipelines_to_nearest_road(pipelines_gdf: gpd.GeoDataFrame, 
                                     roads_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    步骤6: 空间连接 - 每条管线匹配最近的道路
    
    Args:
        pipelines_gdf: 拆分后的管线数据
        roads_gdf: 拆分后的道路数据
        
    Returns:
        GeoDataFrame: 带有匹配道路信息的管线数据
    """
    print("\n" + "=" * 80)
    print("步骤6: 空间连接 - 匹配管线到最近道路")
    print("=" * 80)
    
    print("正在计算最近道路...")
    print(f"  管线段数: {len(pipelines_gdf):,}")
    print(f"  道路段数: {len(roads_gdf):,}")
    print(f"  ⚠ 注意: 大数据量时此步骤可能需要较长时间...")
    
    # 为每条管线找到最近的道路
    matched_data = []
    
    for pipe_idx, pipe_row in pipelines_gdf.iterrows():
        if pipe_idx % 100 == 0 and pipe_idx > 0:
            print(f"  处理进度: {pipe_idx:,}/{len(pipelines_gdf):,} ({pipe_idx/len(pipelines_gdf)*100:.1f}%)")
        
        pipe_geom = pipe_row.geometry
        
        # 计算到所有道路的距离
        distances = roads_gdf.geometry.distance(pipe_geom)
        nearest_road_idx = distances.idxmin()
        nearest_distance = distances.min()
        
        # 获取最近道路的信息
        nearest_road = roads_gdf.loc[nearest_road_idx]
        
        # 组合数据
        matched_row = pipe_row.to_dict()
        matched_row.update({
            'nearest_road_id': nearest_road['segment_id'],
            'nearest_road_name': nearest_road['original_road'],
            'nearest_road_segment_name': nearest_road['segment_name_verbose'],
            'nearest_road_segment_id': nearest_road['segment_name_id'],
            'distance_to_road_m': nearest_distance,
            'road_start_intersection': nearest_road['start_intersection_name'],
            'road_end_intersection': nearest_road['end_intersection_name']
        })
        
        matched_data.append(matched_row)
    
    matched_pipelines_gdf = gpd.GeoDataFrame(matched_data, crs=pipelines_gdf.crs)
    
    print(f"  ✓ 匹配完成")
    print(f"  - 已匹配管线数: {len(matched_pipelines_gdf):,}")
    print(f"  - 平均距离: {matched_pipelines_gdf['distance_to_road_m'].mean():.2f} m")
    print(f"  - 最大距离: {matched_pipelines_gdf['distance_to_road_m'].max():.2f} m")
    
    return matched_pipelines_gdf


def merge_pipelines_by_road(matched_pipelines_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    步骤7-8: 按道路名（道路段）融合管线，形成风险评估单元
    
    Args:
        matched_pipelines_gdf: 匹配道路后的管线数据
        
    Returns:
        GeoDataFrame: 风险评估单元数据
    """
    print("\n" + "=" * 80)
    print("步骤7-8: 按道路融合管线，形成风险评估单元")
    print("=" * 80)
    
    print("正在按道路段融合管线...")
    
    # 按道路段ID分组
    grouped = matched_pipelines_gdf.groupby('nearest_road_id')
    
    risk_units_data = []
    
    for road_id, group in grouped:
        # 合并该道路段的所有管线几何
        merged_geom = group.geometry.unary_union
        
        # 统计信息
        pipeline_count = len(group)
        total_pipeline_length = group['segment_length_m'].sum()
        avg_distance = group['distance_to_road_m'].mean()
        original_pipe_ids = group['original_pipe_id'].unique().tolist()
        
        # 获取道路信息
        road_name = group['nearest_road_name'].iloc[0]
        road_segment_name = group['nearest_road_segment_name'].iloc[0]
        
        risk_unit_data = {
            'geometry': merged_geom,
            'risk_unit_id': f'RU_{road_id}',
            'road_id': road_id,
            'road_name': road_name,
            'road_segment_name': road_segment_name,
            'pipeline_count': pipeline_count,
            'total_pipeline_length_m': total_pipeline_length,
            'avg_distance_to_road_m': avg_distance,
            'original_pipe_count': len(original_pipe_ids),
            'original_pipe_ids': ';'.join(original_pipe_ids)
        }
        
        risk_units_data.append(risk_unit_data)
    
    risk_units_gdf = gpd.GeoDataFrame(risk_units_data, crs=matched_pipelines_gdf.crs)
    
    print(f"  ✓ 融合完成")
    print(f"  - 原始管线段数: {len(matched_pipelines_gdf):,}")
    print(f"  - 风险评估单元数: {len(risk_units_gdf):,}")
    print(f"  - 平均每个单元包含: {matched_pipelines_gdf['pipeline_count'].mean() if 'pipeline_count' in matched_pipelines_gdf.columns else len(matched_pipelines_gdf)/len(risk_units_gdf):.1f} 条管线段")
    
    return risk_units_gdf


def main():
    """主函数"""
    print("=" * 80)
    print("风险评估单元划分工具")
    print("=" * 80)
    
    # 创建输出目录
    output_path = Path(OUTPUT_DIR)
    output_path.mkdir(exist_ok=True)
    
    # 检查输入文件
    if not Path(INPUT_ROAD_SHP).exists():
        print(f"\n错误: 道路数据文件不存在: {INPUT_ROAD_SHP}")
        print("请修改脚本顶部的 INPUT_ROAD_SHP 配置")
        return
    
    if not Path(INPUT_PIPELINE_SHP).exists():
        print(f"\n错误: 管线数据文件不存在: {INPUT_PIPELINE_SHP}")
        print("请修改脚本顶部的 INPUT_PIPELINE_SHP 配置")
        return
    
    try:
        # 加载数据
        print("\n" + "=" * 80)
        print("加载输入数据")
        print("=" * 80)
        
        roads_gdf = load_data(INPUT_ROAD_SHP)
        pipelines_gdf = load_data(INPUT_PIPELINE_SHP)
        
        # 数据规模检查
        print("\n" + "=" * 80)
        print("数据规模评估")
        print("=" * 80)
        road_count = len(roads_gdf)
        pipeline_count = len(pipelines_gdf)
        print(f"  道路数量: {road_count:,}")
        print(f"  管线数量: {pipeline_count:,}")
        
        if road_count > 100000:
            print(f"\n⚠ 警告: 道路数量较大 ({road_count:,} 条)")
            print(f"  预估处理时间: 30分钟 - 2小时")
            print(f"  建议: 考虑先裁剪到更小范围进行测试")
        elif road_count > 10000:
            print(f"\n提示: 中等规模数据，预估处理时间: 5-30分钟")
        else:
            print(f"\n✓ 数据规模适中，预估处理时间: < 5分钟")
        
        # 坐标系检查和统一
        print("\n" + "=" * 80)
        print("坐标系检查")
        print("=" * 80)
        if roads_gdf.crs != pipelines_gdf.crs:
            print(f"⚠ 坐标系不一致:")
            print(f"  道路: {roads_gdf.crs}")
            print(f"  管线: {pipelines_gdf.crs}")
            print(f"\n正在将管线坐标系转换为道路坐标系...")
            pipelines_gdf = pipelines_gdf.to_crs(roads_gdf.crs)
            print(f"✓ 转换完成: {pipelines_gdf.crs}")
        else:
            print(f"✓ 坐标系一致: {roads_gdf.crs}")
        
        # 步骤1-2: 提取交叉点
        intersections_gdf = extract_intersection_points(roads_gdf, TOLERANCE)
        
        # 保存交叉点
        output_file = output_path / OUTPUT_INTERSECTIONS
        intersections_gdf.to_file(output_file, encoding='utf-8')
        print(f"\n✓ 已保存: {output_file}")
        
        # 保存道路ID和名称的对应关系为CSV
        print("\n正在生成道路ID-名称对应表...")
        road_name_mapping = []
        for idx, row in roads_gdf.iterrows():
            road_id = row.get('id') or row.get('ID') or row.get('FID') or idx
            road_name = row.get('NAME') or row.get('name') or row.get('道路名称')
            if road_name is None or str(road_name).strip() == '' or str(road_name).lower() == 'none':
                road_name = f'道路{idx:04d}'
            else:
                road_name = str(road_name)
            
            road_name_mapping.append({
                'road_index': idx,
                'road_id': road_id,
                'road_name': road_name,
                'has_original_name': not (road_name.startswith('道路') and road_name[2:].isdigit())
            })
        
        road_mapping_df = pd.DataFrame(road_name_mapping)
        csv_file = output_path / "道路ID名称对应表.csv"
        road_mapping_df.to_csv(csv_file, index=False, encoding='utf-8-sig')
        print(f"✓ 已保存道路对应表: {csv_file}")
        print(f"  - 总道路数: {len(road_mapping_df):,}")
        print(f"  - 有原始名称: {road_mapping_df['has_original_name'].sum():,}")
        print(f"  - 自动命名: {(~road_mapping_df['has_original_name']).sum():,}")
        
        # 步骤3-4: 拆分道路
        split_roads_gdf = split_roads_at_intersections(roads_gdf, intersections_gdf, TOLERANCE)
        
        # 保存拆分后道路
        output_file = output_path / OUTPUT_SPLIT_ROADS
        split_roads_gdf.to_file(output_file, encoding='utf-8')
        print(f"\n✓ 已保存: {output_file}")
        
        # 步骤5: 拆分管线
        split_pipelines_gdf = split_pipelines_by_length(pipelines_gdf, PIPELINE_SPLIT_LENGTH)
        
        # 保存拆分后管线
        output_file = output_path / OUTPUT_SPLIT_PIPELINES
        split_pipelines_gdf.to_file(output_file, encoding='utf-8')
        print(f"\n✓ 已保存: {output_file}")
        
        # 步骤6: 空间连接
        print("\n是否继续执行步骤6-8（空间匹配和融合）？")
        print("这一步可能需要较长时间...")
        
        matched_pipelines_gdf = match_pipelines_to_nearest_road(split_pipelines_gdf, split_roads_gdf)
        
        # 保存匹配结果
        output_file = output_path / OUTPUT_MATCHED_PIPELINES
        matched_pipelines_gdf.to_file(output_file, encoding='utf-8')
        print(f"\n✓ 已保存: {output_file}")
        
        # 步骤7-8: 按道路融合
        risk_units_gdf = merge_pipelines_by_road(matched_pipelines_gdf)
        
        # 保存风险评估单元
        output_file = output_path / OUTPUT_MERGED_RISK_UNITS
        risk_units_gdf.to_file(output_file, encoding='utf-8')
        print(f"\n✓ 已保存: {output_file}")
        
        # 输出统计
        print("\n" + "=" * 80)
        print("处理完成！")
        print("=" * 80)
        print(f"\n输出目录: {OUTPUT_DIR}")
        print(f"\n生成文件:")
        print(f"  1. 道路ID名称对应表.csv - 道路ID与名称的对应关系")
        print(f"  2. {OUTPUT_INTERSECTIONS} - 交叉点数据")
        print(f"  3. {OUTPUT_SPLIT_ROADS} - 拆分后道路")
        print(f"  4. {OUTPUT_SPLIT_PIPELINES} - 拆分后管线")
        print(f"  5. {OUTPUT_MATCHED_PIPELINES} - 管线匹配道路")
        print(f"  6. {OUTPUT_MERGED_RISK_UNITS} - 风险评估单元")
        
        print(f"\n统计摘要:")
        print(f"  - 交叉点数量: {len(intersections_gdf):,}")
        print(f"  - 拆分道路段数: {len(split_roads_gdf):,}")
        print(f"  - 拆分管线段数: {len(split_pipelines_gdf):,}")
        print(f"  - 风险评估单元数: {len(risk_units_gdf):,}")
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

