#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
筛选JSON文件中zh_label、管线起点、管线终点任意为空的记录，并生成CSV文件
"""

import json
import csv
from pathlib import Path


def is_empty(value):
    """
    判断值是否为空
    
    @param {any} value - 要判断的值
    @returns {bool} - 如果值为None或空字符串，返回True
    """
    return value is None or (isinstance(value, str) and value.strip() == '')


def filter_empty_fields(json_file_path, output_csv_path, area="马龙区"):
    """
    从JSON文件中筛选出zh_label、管线起点、管线终点任意为空的记录
    
    @param {str} json_file_path - 输入的JSON文件路径
    @param {str} output_csv_path - 输出的CSV文件路径
    @param {str} area - 区域名称，默认为"马龙区"
    """
    # 读取JSON文件
    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 存储筛选结果
    filtered_records = []
    
    # 遍历features数组
    if 'features' in data:
        for feature in data['features']:
            if 'properties' in feature:
                props = feature['properties']
                
                # 获取相关字段
                zh_label = props.get('zh_label')
                管线起点 = props.get('管线起点')
                管线终点 = props.get('管线终点')
                record_id = props.get('id')
                
                # 检查任意一个字段是否为空
                if is_empty(zh_label) or is_empty(管线起点) or is_empty(管线终点):
                    if record_id:  # 确保id存在
                        filtered_records.append({
                            'id': record_id,
                            'area': area
                        })
    
    # 写入CSV文件
    if filtered_records:
        with open(output_csv_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['id', 'area'])
            writer.writeheader()
            writer.writerows(filtered_records)
        
        print(f"筛选完成！共找到 {len(filtered_records)} 条记录")
        print(f"结果已保存到: {output_csv_path}")
    else:
        print("未找到符合条件的记录")


if __name__ == '__main__':
    # 设置文件路径
    json_file = '沾益区供水_with_id.json'
    csv_file = '沾益区供水_with_id-筛选结果.csv'
    
    # 检查JSON文件是否存在
    if not Path(json_file).exists():
        print(f"错误：文件 {json_file} 不存在！")
        exit(1)
    
    # 执行筛选
    filter_empty_fields(json_file, csv_file)

