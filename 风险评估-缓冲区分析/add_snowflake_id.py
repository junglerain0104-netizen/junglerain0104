#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为JSON文件中的每一项添加雪花算法生成的唯一ID
"""

import json
import time
import threading


# === 用户可配置区域（修改这里即可） ===
# 输入JSON文件路径
INPUT_FILE = '曲靖燃气管线合并后251227.json'
# 输出JSON文件路径
OUTPUT_FILE = '曲靖燃气管线合并后251227-with_id.json'
# === 配置结束 ===


class SnowflakeIDGenerator:
    """
    雪花算法ID生成器
    
    结构：
    - 1位符号位（始终为0）
    - 41位时间戳（毫秒级）
    - 10位工作机器ID（5位数据中心ID + 5位机器ID）
    - 12位序列号
    """
    
    def __init__(self, datacenter_id=1, worker_id=1, sequence=0):
        """
        初始化雪花算法生成器
        
        Args:
            datacenter_id: 数据中心ID (0-31)
            worker_id: 机器ID (0-31)
            sequence: 序列号起始值 (0-4095)
        """
        # 基准时间戳（2020-01-01 00:00:00）
        self.twepoch = 1577808000000
        
        # 各部分占用的位数
        self.datacenter_id_bits = 5
        self.worker_id_bits = 5
        self.sequence_bits = 12
        
        # 最大值
        self.max_datacenter_id = -1 ^ (-1 << self.datacenter_id_bits)
        self.max_worker_id = -1 ^ (-1 << self.worker_id_bits)
        self.sequence_mask = -1 ^ (-1 << self.sequence_bits)
        
        # 位移量
        self.worker_id_shift = self.sequence_bits
        self.datacenter_id_shift = self.sequence_bits + self.worker_id_bits
        self.timestamp_left_shift = (self.sequence_bits + self.worker_id_bits + 
                                     self.datacenter_id_bits)
        
        # 验证参数
        if datacenter_id > self.max_datacenter_id or datacenter_id < 0:
            raise ValueError(f'datacenter_id必须在0到{self.max_datacenter_id}之间')
        
        if worker_id > self.max_worker_id or worker_id < 0:
            raise ValueError(f'worker_id必须在0到{self.max_worker_id}之间')
        
        self.datacenter_id = datacenter_id
        self.worker_id = worker_id
        self.sequence = sequence
        self.last_timestamp = -1
        
        # 线程锁
        self.lock = threading.Lock()
    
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
            int: 雪花算法生成的唯一ID
        """
        with self.lock:
            timestamp = self._get_timestamp()
            
            # 时钟回拨检测
            if timestamp < self.last_timestamp:
                raise Exception(
                    f'时钟回拨。拒绝生成ID，时间差：{self.last_timestamp - timestamp}毫秒'
                )
            
            # 同一毫秒内
            if timestamp == self.last_timestamp:
                self.sequence = (self.sequence + 1) & self.sequence_mask
                # 序列号溢出
                if self.sequence == 0:
                    timestamp = self._wait_next_millis(self.last_timestamp)
            else:
                self.sequence = 0
            
            self.last_timestamp = timestamp
            
            # 组装ID
            snowflake_id = (
                ((timestamp - self.twepoch) << self.timestamp_left_shift) |
                (self.datacenter_id << self.datacenter_id_shift) |
                (self.worker_id << self.worker_id_shift) |
                self.sequence
            )
            
            return snowflake_id


def add_ids_to_json(input_file, output_file):
    """
    为JSON文件中的每一项添加雪花算法生成的唯一ID
    
    Args:
        input_file: 输入JSON文件路径
        output_file: 输出JSON文件路径
    """
    # 初始化雪花算法生成器
    id_generator = SnowflakeIDGenerator(datacenter_id=1, worker_id=1)
    
    # 读取JSON文件
    print(f'正在读取文件: {input_file}')
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 统计计数器
    feature_count = 0
    coordinate_count = 0
    
    # 为顶层添加ID（字符串类型）
    if 'id' not in data:
        data['id'] = str(id_generator.generate_id())
    
    # 为features数组中的每一项添加ID
    if 'features' in data and isinstance(data['features'], list):
        for feature in data['features']:
            if 'id' not in feature:
                feature['id'] = str(id_generator.generate_id())
                feature_count += 1
            
            # 为properties添加ID（字符串类型）
            if 'properties' in feature and isinstance(feature['properties'], dict):
                if 'id' not in feature['properties']:
                    feature['properties']['id'] = str(id_generator.generate_id())
            
            # 为geometry添加ID（字符串类型）
            if 'geometry' in feature and isinstance(feature['geometry'], dict):
                if 'id' not in feature['geometry']:
                    feature['geometry']['id'] = str(id_generator.generate_id())
                
                # 为coordinates数组中的每一项添加ID（如果需要）
                # 注意：通常coordinates是纯数值数组，不适合添加ID
                # 这里我们为每个多边形（MultiPolygon的每个元素）添加ID
                if 'coordinates' in feature['geometry']:
                    coords = feature['geometry']['coordinates']
                    if isinstance(coords, list):
                        # 为每个坐标组添加标识（通过添加元数据）
                        # 由于coordinates是数值数组，我们在geometry层面添加coordinate_ids
                        coordinate_ids = []
                        for i in range(len(coords)):
                            coord_id = str(id_generator.generate_id())
                            coordinate_ids.append(coord_id)
                            coordinate_count += 1
                        feature['geometry']['coordinate_ids'] = coordinate_ids
    
    # 保存到新文件
    print(f'正在保存文件: {output_file}')
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f'\n处理完成！')
    print(f'- 为 {feature_count} 个feature添加了ID')
    print(f'- 为 {coordinate_count} 个coordinate组添加了ID')
    print(f'- 结果已保存到: {output_file}')


def main():
    """主函数"""
    try:
        add_ids_to_json(INPUT_FILE, OUTPUT_FILE)
    except FileNotFoundError:
        print(f'错误：找不到文件 {INPUT_FILE}')
    except json.JSONDecodeError as e:
        print(f'错误：JSON解析失败 - {e}')
    except Exception as e:
        print(f'错误：{e}')


if __name__ == '__main__':
    main()

