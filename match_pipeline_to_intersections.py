#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
将管线线段的起点和终点分别匹配到最近的道路交叉口
"""

import pandas as pd
import numpy as np
import math
from pathlib import Path
from datetime import datetime


def haversine_distance(lon1, lat1, lon2, lat2):
    """
    使用haversine公式计算地球表面两点间距离（单位：米）
    
    Args:
        lon1, lat1: 点1的经纬度
        lon2, lat2: 点2的经纬度
    
    Returns:
        float: 距离（米）
    """
    # 将十进制度数转化为弧度
    lon1, lat1, lon2, lat2 = map(math.radians, [lon1, lat1, lon2, lat2])
    
    # haversine公式
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.asin(math.sqrt(a))
    r = 6371000  # 地球平均半径，单位米
    return c * r


def haversine_distance_vectorized(lon1, lat1, lon2_array, lat2_array):
    """
    向量化的haversine距离计算，用于批量计算一个点到多个点的距离
    
    Args:
        lon1, lat1: 单个点的经纬度
        lon2_array, lat2_array: 多个点的经纬度数组
    
    Returns:
        np.array: 距离数组（米）
    """
    # 将十进制度数转化为弧度
    lon1 = math.radians(lon1)
    lat1 = math.radians(lat1)
    lon2_array = np.radians(lon2_array)
    lat2_array = np.radians(lat2_array)
    
    # haversine公式（向量化）
    dlon = lon2_array - lon1
    dlat = lat2_array - lat1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2_array) * np.sin(dlon / 2) ** 2
    c = 2 * np.arcsin(np.sqrt(a))
    r = 6371000  # 地球平均半径，单位米
    return c * r


def find_nearest_intersection(point_lon, point_lat, intersections_df):
    """
    找到距离给定点最近的交叉口
    
    Args:
        point_lon: 点的经度
        point_lat: 点的纬度
        intersections_df: 交叉口DataFrame（必须包含longitude和latitude列）
    
    Returns:
        dict: 最近交叉口的信息（包括距离）
    """
    # 计算到所有交叉口的距离（向量化计算，速度快）
    distances = haversine_distance_vectorized(
        point_lon, 
        point_lat,
        intersections_df['longitude'].values,
        intersections_df['latitude'].values
    )
    
    # 找到最小距离的索引
    min_idx = np.argmin(distances)
    min_distance = distances[min_idx]
    
    # 获取该交叉口的信息
    nearest_intersection = intersections_df.iloc[min_idx].to_dict()
    nearest_intersection['distance_to_point_m'] = round(min_distance, 2)
    
    return nearest_intersection


def match_pipelines_to_intersections(pipeline_csv, intersection_csv, output_csv):
    """
    将管线线段的起点和终点匹配到最近的道路交叉口
    
    Args:
        pipeline_csv: 管线线段CSV文件路径
        intersection_csv: 道路交叉口CSV文件路径
        output_csv: 输出CSV文件路径
    """
    print("="*80)
    print("管线线段匹配道路交叉口")
    print("="*80)
    
    # 1. 读取管线数据
    print(f"\n[1/5] 正在读取管线数据: {pipeline_csv}")
    try:
        pipelines_df = pd.read_csv(pipeline_csv, encoding='utf-8-sig')
        print(f"  ✓ 成功读取 {len(pipelines_df)} 条管线线段")
    except Exception as e:
        print(f"  ✗ 读取失败: {e}")
        return
    
    # 检查必需的列
    required_cols = ['start_longitude', 'start_latitude', 'end_longitude', 'end_latitude']
    missing_cols = [col for col in required_cols if col not in pipelines_df.columns]
    if missing_cols:
        print(f"  ✗ 错误: 缺少必需的列: {missing_cols}")
        return
    
    # 2. 读取交叉口数据
    print(f"\n[2/5] 正在读取交叉口数据: {intersection_csv}")
    try:
        intersections_df = pd.read_csv(intersection_csv, encoding='utf-8-sig')
        print(f"  ✓ 成功读取 {len(intersections_df)} 个道路交叉口")
    except Exception as e:
        print(f"  ✗ 读取失败: {e}")
        return
    
    # 检查交叉口必需的列
    if 'longitude' not in intersections_df.columns or 'latitude' not in intersections_df.columns:
        print(f"  ✗ 错误: 交叉口文件缺少 longitude 或 latitude 列")
        return
    
    if 'name' not in intersections_df.columns:
        print(f"  ⚠ 警告: 交叉口文件缺少 name 列，将使用其他标识")
        intersections_df['name'] = intersections_df.get('poiid', 'Unknown')
    
    # 3. 开始匹配
    print(f"\n[3/5] 开始匹配最近的交叉口...")
    print(f"  提示: 每个线段需要匹配起点和终点，共需进行 {len(pipelines_df) * 2} 次匹配")
    
    # 存储匹配结果
    start_intersection_names = []
    start_intersection_ids = []
    start_distances = []
    start_intersection_lons = []
    start_intersection_lats = []
    
    end_intersection_names = []
    end_intersection_ids = []
    end_distances = []
    end_intersection_lons = []
    end_intersection_lats = []
    
    pipeline_names = []
    
    # 遍历每条管线线段
    start_time = datetime.now()
    total_segments = len(pipelines_df)
    
    for idx, row in pipelines_df.iterrows():
        # 进度显示
        if (idx + 1) % 100 == 0 or idx == 0:
            elapsed = (datetime.now() - start_time).total_seconds()
            if idx > 0:
                avg_time = elapsed / idx
                remaining = avg_time * (total_segments - idx)
                print(f"  进度: {idx + 1}/{total_segments} ({(idx + 1) / total_segments * 100:.1f}%) "
                      f"| 预计剩余时间: {remaining:.1f}秒")
        
        # 匹配起点
        try:
            start_nearest = find_nearest_intersection(
                row['start_longitude'],
                row['start_latitude'],
                intersections_df
            )
            start_intersection_names.append(start_nearest.get('name', 'Unknown'))
            start_intersection_ids.append(start_nearest.get('poiid', ''))
            start_distances.append(start_nearest.get('distance_to_point_m', 0))
            start_intersection_lons.append(start_nearest.get('longitude', 0))
            start_intersection_lats.append(start_nearest.get('latitude', 0))
        except Exception as e:
            print(f"  ⚠ 警告: 第 {idx} 行起点匹配失败: {e}")
            start_intersection_names.append('匹配失败')
            start_intersection_ids.append('')
            start_distances.append(0)
            start_intersection_lons.append(0)
            start_intersection_lats.append(0)
        
        # 匹配终点
        try:
            end_nearest = find_nearest_intersection(
                row['end_longitude'],
                row['end_latitude'],
                intersections_df
            )
            end_intersection_names.append(end_nearest.get('name', 'Unknown'))
            end_intersection_ids.append(end_nearest.get('poiid', ''))
            end_distances.append(end_nearest.get('distance_to_point_m', 0))
            end_intersection_lons.append(end_nearest.get('longitude', 0))
            end_intersection_lats.append(end_nearest.get('latitude', 0))
        except Exception as e:
            print(f"  ⚠ 警告: 第 {idx} 行终点匹配失败: {e}")
            end_intersection_names.append('匹配失败')
            end_intersection_ids.append('')
            end_distances.append(0)
            end_intersection_lons.append(0)
            end_intersection_lats.append(0)
        
        # 生成管线名称
        start_name = start_intersection_names[-1]
        end_name = end_intersection_names[-1]
        pipeline_name = f"{start_name}至{end_name}"
        pipeline_names.append(pipeline_name)
    
    print(f"  ✓ 匹配完成！总耗时: {(datetime.now() - start_time).total_seconds():.2f}秒")
    
    # 4. 添加匹配结果到原始数据
    print(f"\n[4/5] 正在整合数据...")
    
    # 创建结果DataFrame（保留原始所有列）
    result_df = pipelines_df.copy()
    
    # 添加起点匹配信息
    result_df['start_point_name'] = start_intersection_names
    result_df['start_point_id'] = start_intersection_ids
    result_df['start_point_distance_m'] = start_distances
    result_df['start_intersection_lon'] = start_intersection_lons
    result_df['start_intersection_lat'] = start_intersection_lats
    
    # 添加终点匹配信息
    result_df['end_point_name'] = end_intersection_names
    result_df['end_point_id'] = end_intersection_ids
    result_df['end_point_distance_m'] = end_distances
    result_df['end_intersection_lon'] = end_intersection_lons
    result_df['end_intersection_lat'] = end_intersection_lats
    
    # 添加管线名称
    result_df['pipeline_name'] = pipeline_names
    
    print(f"  ✓ 数据整合完成")
    
    # 5. 保存结果
    print(f"\n[5/5] 正在保存结果到: {output_csv}")
    try:
        result_df.to_csv(output_csv, index=False, encoding='utf-8-sig')
        print(f"  ✓ 保存成功！")
    except Exception as e:
        print(f"  ✗ 保存失败: {e}")
        return
    
    # 6. 输出统计信息
    print(f"\n{'='*80}")
    print(f"匹配统计信息")
    print(f"{'='*80}")
    print(f"总线段数量: {len(result_df)}")
    print(f"成功匹配: {len(result_df[result_df['start_point_name'] != '匹配失败'])}")
    print(f"")
    print(f"起点匹配距离统计:")
    print(f"  平均距离: {np.mean(start_distances):.2f} 米")
    print(f"  最大距离: {np.max(start_distances):.2f} 米")
    print(f"  最小距离: {np.min(start_distances):.2f} 米")
    print(f"")
    print(f"终点匹配距离统计:")
    print(f"  平均距离: {np.mean(end_distances):.2f} 米")
    print(f"  最大距离: {np.max(end_distances):.2f} 米")
    print(f"  最小距离: {np.min(end_distances):.2f} 米")
    print(f"")
    
    # 显示距离分布
    print(f"起点匹配距离分布:")
    for threshold in [10, 20, 50, 100, 200, 500]:
        count = sum(1 for d in start_distances if d <= threshold)
        percentage = count / len(start_distances) * 100
        print(f"  ≤{threshold:4d}米: {count:5d} 条 ({percentage:5.1f}%)")
    
    print(f"")
    print(f"终点匹配距离分布:")
    for threshold in [10, 20, 50, 100, 200, 500]:
        count = sum(1 for d in end_distances if d <= threshold)
        percentage = count / len(end_distances) * 100
        print(f"  ≤{threshold:4d}米: {count:5d} 条 ({percentage:5.1f}%)")
    
    print(f"")
    print(f"输出文件: {output_csv}")
    print(f"输出字段数: {len(result_df.columns)} 列")
    print(f"{'='*80}")
    
    # 7. 生成简化版本
    generate_simplified_version(result_df, output_csv)
    
    return result_df


def generate_simplified_version(df, original_output_file):
    """
    生成简化版本的CSV，只包含关键字段
    
    Args:
        df: 完整的DataFrame
        original_output_file: 原始输出文件路径
    """
    print(f"\n生成精简版本...")
    
    # 选择核心字段
    core_columns = [
        'segment_id',
        'original_feature_id',
        'line_index',
        'segment_order',
        
        # 起点信息
        'start_longitude',
        'start_latitude',
        'start_point_name',
        'start_point_distance_m',
        
        # 终点信息
        'end_longitude',
        'end_latitude',
        'end_point_name',
        'end_point_distance_m',
        
        # 管线名称
        'pipeline_name',
        
        # 线段长度
        'segment_length_m',
    ]
    
    # 添加一些重要的原始属性（如果存在）
    important_fields = [
        'original_int_id',
        'original_zh_label',
        'original_pipeline_area',
        'original_pipeline_start',
        'original_pipeline_end',
        'original_beling_enterprise',
        'original_pressure_level',
        'original_material',
        'original_risk_level'
    ]
    
    for field in important_fields:
        if field in df.columns:
            core_columns.append(field)
    
    # 创建简化版DataFrame
    available_columns = [col for col in core_columns if col in df.columns]
    df_simplified = df[available_columns].copy()
    
    # 生成简化版文件名
    output_path = Path(original_output_file)
    simplified_file = output_path.parent / f"{output_path.stem}_精简版{output_path.suffix}"
    
    # 保存
    df_simplified.to_csv(simplified_file, index=False, encoding='utf-8-sig')
    print(f"  ✓ 精简版CSV已保存到: {simplified_file}")
    print(f"  ✓ 精简版包含 {len(available_columns)} 个字段")


def main():
    """
    主函数
    """
    # ==================== 配置区 ====================
    # 输入文件
    pipeline_csv = "曲靖燃气管线_拆分线段.csv"
    intersection_csv = "交叉路口_output .csv"
    
    # 输出文件
    output_csv = "曲靖燃气管线_已匹配交叉口.csv"
    # ================================================
    
    # 检查输入文件是否存在
    if not Path(pipeline_csv).exists():
        print(f"✗ 错误: 找不到管线文件 {pipeline_csv}")
        return
    
    if not Path(intersection_csv).exists():
        # 尝试不带空格的文件名
        intersection_csv_alt = "交叉路口_output.csv"
        if Path(intersection_csv_alt).exists():
            print(f"⚠ 注意: 使用 {intersection_csv_alt} 代替")
            intersection_csv = intersection_csv_alt
        else:
            print(f"✗ 错误: 找不到交叉口文件 {intersection_csv}")
            return
    
    # 执行匹配
    try:
        result_df = match_pipelines_to_intersections(
            pipeline_csv,
            intersection_csv,
            output_csv
        )
        
        if result_df is not None:
            # 显示前几行数据
            print(f"\n前5条数据预览:")
            preview_cols = [
                'segment_id',
                'start_point_name',
                'end_point_name',
                'pipeline_name',
                'segment_length_m'
            ]
            available_preview_cols = [col for col in preview_cols if col in result_df.columns]
            print(result_df[available_preview_cols].head())
            
    except Exception as e:
        print(f"\n✗ 错误: 处理过程中出现异常: {e}")
        import traceback
        print(traceback.format_exc())


if __name__ == "__main__":
    main()

