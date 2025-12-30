'''
Author: 李浩然 1037364144@qq.com
Date: 2025-11-22 17:09:27
LastEditors: 李浩然
LastEditTime: 2025-11-25 09:19:00
Description: 
'''
"""
将曲靖-麒麟区管网_with_id.json转换为CSV文件
只保留id和area两个字段，area值统一为"麒麟区"
"""

import json
import csv
from pathlib import Path


def json_to_csv(input_file, output_file):
    """
    将JSON文件转换为CSV文件，只保留id和area字段
    
    Args:
        input_file: 输入的JSON文件路径
        output_file: 输出的CSV文件路径
    """
    print(f"正在读取文件: {input_file}")
    
    # 读取JSON文件
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print(f"原始数据总数: {len(data['features'])} 条")
    
    # 提取id和area字段
    rows = []
    for feature in data['features']:
        # 从properties中获取id
        properties = feature.get('properties', {})
        feature_id = properties.get('id', '')
        
        # 如果properties中没有id，尝试从feature的根级别获取
        if not feature_id:
            feature_id = feature.get('id', '')
        
        # 添加area字段，值为"麒麟区"
        rows.append({
            'id': feature_id,
            'area': '经开区'
        })
    
    # 写入CSV文件
    print(f"正在写入CSV文件: {output_file}")
    with open(output_file, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['id', 'area'])
        writer.writeheader()
        writer.writerows(rows)
    
    print(f"\n转换完成!")
    print(f"共处理 {len(rows)} 条数据")
    print(f"结果已保存到: {output_file}")


      # 执行转换
    json_to_csv(input_file, output_file)

