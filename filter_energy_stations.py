'''
Author: 李浩然 1037364144@qq.com
Date: 2025-11-22 16:49:08
LastEditors: 李浩然
LastEditTime: 2025-11-22 18:09:00
Description: 
'''
"""
筛选能源站点脚本
从曲靖-汽车服务poi.json文件中筛选出加油站、充电站、加气站、其他能源站
"""

import json
from pathlib import Path


def filter_energy_stations(input_file, output_file):
    """
    筛选能源相关的站点
    
    Args:
        input_file: 输入的JSON文件路径
        output_file: 输出的JSON文件路径
    """
    # 定义需要筛选的行业类型
    target_industries = ["冶金化工"]
    
    print(f"正在读取文件: {input_file}")
    
    # 读取原始JSON文件
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print(f"原始数据总数: {len(data['features'])} 条")
    
    # 筛选符合条件的features
    filtered_features = []
    industry_count = {industry: 0 for industry in target_industries}
    
    for feature in data['features']:
        industry_mid = feature['properties'].get('行业小', '')
        if industry_mid in target_industries:
            filtered_features.append(feature)
            industry_count[industry_mid] += 1
    
    # 构建输出数据结构
    output_data = {
        "type": data['type'],
        "name": f"{data['name']}-能源站点",
        "crs": data['crs'],
        "features": filtered_features
    }
    
    # 保存筛选结果
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    
    # 输出统计信息
    print(f"\n筛选完成!")
    print(f"筛选后数据总数: {len(filtered_features)} 条")
    print(f"\n各类型统计:")
    for industry, count in industry_count.items():
        if count > 0:
            print(f"  {industry}: {count} 条")
    
    print(f"\n结果已保存到: {output_file}")


if __name__ == "__main__":
    # 设置输入输出文件路径
    input_file = "曲靖-公司企业.json"
    output_file = "曲靖-化工.json"
    
    # 执行筛选
    filter_energy_stations(input_file, output_file)

