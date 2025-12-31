#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
将GeoJSON格式的管线数据拆分成两点线段，并输出为CSV文件
每个线段保留原始feature的所有属性，并生成新的雪花算法ID
"""

import json
import pandas as pd
import math
import time
from pathlib import Path


class SnowflakeIDGenerator:
    """
    雪花算法ID生成器
    """
    
    def __init__(self, datacenter_id=1, worker_id=1, sequence=0):
        """
        初始化雪花算法生成器
        
        Args:
            datacenter_id: 数据中心ID (0-31)
            worker_id: 工作机器ID (0-31)
            sequence: 序列号 (0-4095)
        """
        # 检查参数范围
        max_datacenter_id = -1 ^ (-1 << 5)
        max_worker_id = -1 ^ (-1 << 5)
        max_sequence = -1 ^ (-1 << 12)
        
        if datacenter_id > max_datacenter_id or datacenter_id < 0:
            raise ValueError(f'datacenter_id must be between 0 and {max_datacenter_id}')
        if worker_id > max_worker_id or worker_id < 0:
            raise ValueError(f'worker_id must be between 0 and {max_worker_id}')
        if sequence > max_sequence or sequence < 0:
            raise ValueError(f'sequence must be between 0 and {max_sequence}')
        
        self.datacenter_id = datacenter_id
        self.worker_id = worker_id
        self.sequence = sequence
        
        # 上次生成ID的时间戳
        self.last_timestamp = -1
        
        # 时间戳位数
        self.timestamp_bits = 41
        # 数据中心ID位数
        self.datacenter_id_bits = 5
        # 工作机器ID位数
        self.worker_id_bits = 5
        # 序列号位数
        self.sequence_bits = 12
        
        # 各部分的偏移量
        self.worker_id_shift = self.sequence_bits
        self.datacenter_id_shift = self.sequence_bits + self.worker_id_bits
        self.timestamp_shift = self.sequence_bits + self.worker_id_bits + self.datacenter_id_bits
        
        # 起始时间戳 (2020-01-01)
        self.epoch = 1577836800000
    
    def _get_timestamp(self):
        """获取当前时间戳（毫秒）"""
        return int(time.time() * 1000)
    
    def _wait_next_millis(self, last_timestamp):
        """等待下一毫秒"""
        timestamp = self._get_timestamp()
        while timestamp <= last_timestamp:
            timestamp = self._get_timestamp()
        return timestamp
    
    def generate_id(self):
        """
        生成唯一ID
        
        Returns:
            int: 唯一的64位整数ID
        """
        timestamp = self._get_timestamp()
        
        # 如果当前时间小于上次生成ID的时间戳，说明系统时钟回拨，抛出异常
        if timestamp < self.last_timestamp:
            raise Exception(f'Clock moved backwards. Refusing to generate id for {self.last_timestamp - timestamp} milliseconds')
        
        # 如果在同一毫秒内生成ID
        if timestamp == self.last_timestamp:
            # 序列号递增
            self.sequence = (self.sequence + 1) & (-1 ^ (-1 << self.sequence_bits))
            # 序列号溢出，等待下一毫秒
            if self.sequence == 0:
                timestamp = self._wait_next_millis(self.last_timestamp)
        else:
            # 不同毫秒，序列号重置为0
            self.sequence = 0
        
        # 更新上次生成ID的时间戳
        self.last_timestamp = timestamp
        
        # 组装ID
        new_id = ((timestamp - self.epoch) << self.timestamp_shift) | \
                 (self.datacenter_id << self.datacenter_id_shift) | \
                 (self.worker_id << self.worker_id_shift) | \
                 self.sequence
        
        return new_id


def haversine_distance(lon1, lat1, lon2, lat2):
    """
    使用haversine公式计算地球表面两点间距离（单位：米）
    
    Args:
        lon1, lat1: 起点经纬度
        lon2, lat2: 终点经纬度
    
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


def split_geojson_to_segments(input_json_file, output_csv_file):
    """
    将GeoJSON文件中的管线数据拆分成两点线段，保存为CSV
    
    Args:
        input_json_file: 输入的GeoJSON文件路径
        output_csv_file: 输出的CSV文件路径
    """
    print(f"正在读取 {input_json_file}...")
    
    # 读取GeoJSON文件
    with open(input_json_file, 'r', encoding='utf-8') as f:
        geojson_data = json.load(f)
    
    # 初始化雪花算法ID生成器
    id_generator = SnowflakeIDGenerator(datacenter_id=1, worker_id=1)
    
    # 存储所有拆分后的线段
    segments_list = []
    
    # 统计信息
    total_features = len(geojson_data.get('features', []))
    total_segments = 0
    
    print(f"共有 {total_features} 个feature，开始拆分...")
    
    # 遍历每个feature
    for feature_idx, feature in enumerate(geojson_data.get('features', [])):
        try:
            # 获取properties（原始属性）
            properties = feature.get('properties', {})
            original_id = feature.get('id', '')
            
            # 获取geometry
            geometry = feature.get('geometry', {})
            geom_type = geometry.get('type', '')
            coordinates = geometry.get('coordinates', [])
            
            # 用于存储所有线段
            all_segments = []
            
            # 处理MultiLineString
            if geom_type == 'MultiLineString':
                for line_idx, line_coords in enumerate(coordinates):
                    # 遍历每条线的所有点，生成两两相连的线段
                    for point_idx in range(len(line_coords) - 1):
                        start_point = line_coords[point_idx]
                        end_point = line_coords[point_idx + 1]
                        
                        all_segments.append({
                            'start_point': start_point,
                            'end_point': end_point,
                            'line_index': line_idx,
                            'segment_order': point_idx
                        })
            
            # 处理单个LineString
            elif geom_type == 'LineString':
                for point_idx in range(len(coordinates) - 1):
                    start_point = coordinates[point_idx]
                    end_point = coordinates[point_idx + 1]
                    
                    all_segments.append({
                        'start_point': start_point,
                        'end_point': end_point,
                        'line_index': 0,
                        'segment_order': point_idx
                    })
            
            else:
                print(f"  警告: Feature {feature_idx} 的几何类型 '{geom_type}' 不支持，跳过")
                continue
            
            # 处理所有生成的线段
            for segment_info in all_segments:
                start_point = segment_info['start_point']
                end_point = segment_info['end_point']
                line_idx = segment_info['line_index']
                seg_order = segment_info['segment_order']
                
                # 提取坐标（支持2D和3D）
                start_lon = start_point[0]
                start_lat = start_point[1]
                start_elevation = start_point[2] if len(start_point) > 2 else None
                
                end_lon = end_point[0]
                end_lat = end_point[1]
                end_elevation = end_point[2] if len(end_point) > 2 else None
                
                # 计算线段长度（使用haversine公式）
                try:
                    segment_length = haversine_distance(start_lon, start_lat, end_lon, end_lat)
                except Exception as e:
                    print(f"  警告: 计算线段长度时出错: {e}")
                    segment_length = 0
                
                # 生成新的雪花算法ID
                new_segment_id = id_generator.generate_id()
                
                # 构建线段记录
                segment_record = {
                    # 新的线段ID
                    'segment_id': str(new_segment_id),
                    
                    # 原始feature的ID
                    'original_feature_id': str(original_id),
                    
                    # 拆分信息
                    'line_index': line_idx,
                    'segment_order': seg_order,
                    
                    # 起点坐标
                    'start_longitude': start_lon,
                    'start_latitude': start_lat,
                    'start_elevation': start_elevation,
                    
                    # 终点坐标
                    'end_longitude': end_lon,
                    'end_latitude': end_lat,
                    'end_elevation': end_elevation,
                    
                    # 线段长度
                    'segment_length_m': round(segment_length, 2),
                }
                
                # 添加原始properties的所有字段
                for key, value in properties.items():
                    # 避免字段名冲突
                    if key not in segment_record:
                        segment_record[f'original_{key}'] = value
                    else:
                        segment_record[f'original_prop_{key}'] = value
                
                segments_list.append(segment_record)
                total_segments += 1
            
            # 进度提示
            if (feature_idx + 1) % 100 == 0:
                print(f"  已处理 {feature_idx + 1}/{total_features} 个feature，生成 {total_segments} 个线段")
        
        except Exception as e:
            print(f"  错误: 处理 Feature {feature_idx} 时出错: {e}")
            import traceback
            print(traceback.format_exc())
            continue
    
    # 转换为DataFrame
    print(f"\n生成 DataFrame...")
    df = pd.DataFrame(segments_list)
    
    # 保存为CSV
    print(f"正在保存到 {output_csv_file}...")
    df.to_csv(output_csv_file, index=False, encoding='utf-8-sig')
    
    # 输出统计信息
    print(f"\n{'='*60}")
    print(f"处理完成！")
    print(f"{'='*60}")
    print(f"原始features数量: {total_features}")
    print(f"生成的线段数量: {total_segments}")
    print(f"平均每个feature拆分: {total_segments/total_features:.2f} 个线段")
    print(f"总长度: {df['segment_length_m'].sum():.2f} 米 ({df['segment_length_m'].sum()/1000:.2f} 公里)")
    print(f"平均线段长度: {df['segment_length_m'].mean():.2f} 米")
    print(f"最大线段长度: {df['segment_length_m'].max():.2f} 米")
    print(f"最小线段长度: {df['segment_length_m'].min():.2f} 米")
    print(f"\n输出文件: {output_csv_file}")
    print(f"{'='*60}")
    
    # 生成简化版本（仅包含关键字段）
    generate_simplified_version(df, output_csv_file)
    
    return df


def generate_simplified_version(df, original_output_file):
    """
    生成简化版本的CSV，只包含最核心的字段
    
    Args:
        df: 完整的DataFrame
        original_output_file: 原始输出文件路径
    """
    # 选择核心字段
    core_columns = [
        'segment_id',
        'original_feature_id',
        'line_index',
        'segment_order',
        'start_longitude',
        'start_latitude',
        'end_longitude',
        'end_latitude',
        'segment_length_m'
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
        'original_length',
        'original_risk_level'
    ]
    
    for field in important_fields:
        if field in df.columns:
            core_columns.append(field)
    
    # 创建简化版DataFrame
    df_simplified = df[core_columns].copy()
    
    # 生成简化版文件名
    output_path = Path(original_output_file)
    simplified_file = output_path.parent / f"{output_path.stem}_精简版{output_path.suffix}"
    
    # 保存
    df_simplified.to_csv(simplified_file, index=False, encoding='utf-8-sig')
    print(f"\n精简版CSV已保存到: {simplified_file}")
    print(f"精简版包含 {len(core_columns)} 个字段")


def main():
    """
    主函数
    """
    # ==================== 配置区 ====================
    # 输入的GeoJSON文件
    input_json = "曲靖燃气管线_已匹配管段组.json"
    
    # 输出的CSV文件
    output_csv = "曲靖燃气管线_拆分线段.csv"
    # ================================================
    
    # 检查输入文件是否存在
    if not Path(input_json).exists():
        print(f"错误: 找不到输入文件 {input_json}")
        return
    
    # 执行拆分
    try:
        df = split_geojson_to_segments(input_json, output_csv)
        
        # 显示前几行数据
        print(f"\n前5条数据预览:")
        print(df.head())
        
    except Exception as e:
        print(f"错误: 处理过程中出现异常: {e}")
        import traceback
        print(traceback.format_exc())


if __name__ == "__main__":
    main()

