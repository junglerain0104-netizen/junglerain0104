#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
更新燃气管线风险等级脚本
1. 先将所有风险等级设置为"低风险"
2. 根据CSV中的GIS编号和风险等级对应关系更新JSON文件
3. 输出新的JSON文件
"""

import json
import csv
from pathlib import Path


# ==================== 配置区域 ====================
# 输入文件
INPUT_JSON = "曲靖燃气管线_所有信息.json"
INPUT_CSV = "曲靖燃气风险清单(1).csv"

# 输出文件
OUTPUT_JSON = "曲靖燃气管线_更新风险等级1.json"

# ==================== 配置结束 ====================


def read_json_file(json_path: str) -> dict:
    """读取JSON文件"""
    print(f"读取JSON文件: {json_path}")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    feature_count = len(data.get('features', []))
    print(f"  - 管线数量: {feature_count}")
    
    return data


def read_csv_risk_mapping(csv_path: str) -> dict:
    """
    读取CSV文件，建立GIS编号和风险等级的映射关系
    
    Returns:
        dict: {GIS编号: 风险等级}
    """
    print(f"\n读取CSV文件: {csv_path}")
    
    risk_mapping = {}
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        for row in reader:
            gis_id = row.get('GIS编号', '').strip()
            risk_level = row.get('风险等级', '').strip()
            
            if gis_id and risk_level:
                risk_mapping[gis_id] = risk_level
    
    print(f"  - 读取到 {len(risk_mapping)} 条GIS编号-风险等级映射")
    
    # 统计风险等级分布
    risk_stats = {}
    for risk_level in risk_mapping.values():
        risk_stats[risk_level] = risk_stats.get(risk_level, 0) + 1
    
    print(f"  - 风险等级分布:")
    for risk_level, count in sorted(risk_stats.items()):
        print(f"    {risk_level}: {count} 条")
    
    return risk_mapping


def update_risk_levels(data: dict, risk_mapping: dict) -> dict:
    """
    更新风险等级
    1. 先将所有风险等级设置为"低风险"
    2. 根据CSV映射关系更新对应的风险等级
    
    Args:
        data: JSON数据
        risk_mapping: GIS编号-风险等级映射字典
        
    Returns:
        dict: 更新后的JSON数据
    """
    print(f"\n开始更新风险等级...")
    
    features = data.get('features', [])
    
    # 步骤1: 将所有风险等级设置为"低风险"
    print(f"\n步骤1: 将所有风险等级设置为'低风险'")
    for feature in features:
        if 'properties' in feature:
            feature['properties']['risk_level'] = '低风险'
    
    print(f"  ✓ 已将 {len(features)} 条记录的风险等级设置为'低风险'")
    
    # 步骤2: 根据CSV映射关系更新风险等级
    print(f"\n步骤2: 根据CSV映射关系更新风险等级")
    
    matched_count = 0
    unmatched_count = 0
    unmatched_ids = []
    
    for feature in features:
        # 获取feature的id
        feature_id = feature.get('id')
        if not feature_id:
            feature_id = feature.get('properties', {}).get('int_id')
        
        if not feature_id:
            unmatched_count += 1
            continue
        
        feature_id_str = str(feature_id)
        
        # 在映射中查找
        if feature_id_str in risk_mapping:
            new_risk_level = risk_mapping[feature_id_str]
            feature['properties']['risk_level'] = new_risk_level
            matched_count += 1
        else:
            unmatched_count += 1
            unmatched_ids.append(feature_id_str)
    
    print(f"  ✓ 匹配成功: {matched_count} 条")
    print(f"  - 未匹配: {unmatched_count} 条 (保持为'低风险')")
    
    if unmatched_ids and len(unmatched_ids) <= 20:
        print(f"  - 未匹配的ID示例: {', '.join(unmatched_ids[:20])}")
    
    # 统计最终风险等级分布
    print(f"\n最终风险等级分布:")
    final_risk_stats = {}
    for feature in features:
        risk_level = feature.get('properties', {}).get('risk_level', '未知')
        final_risk_stats[risk_level] = final_risk_stats.get(risk_level, 0) + 1
    
    for risk_level, count in sorted(final_risk_stats.items()):
        print(f"  {risk_level}: {count} 条")
    
    return data


def save_json_file(data: dict, output_path: str):
    """保存JSON文件"""
    print(f"\n保存更新后的JSON文件: {output_path}")
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"  ✓ 保存成功")


def main():
    """主函数"""
    print("=" * 70)
    print("燃气管线风险等级更新工具")
    print("=" * 70)
    
    # 检查输入文件
    if not Path(INPUT_JSON).exists():
        print(f"\n错误: JSON文件不存在: {INPUT_JSON}")
        return
    
    if not Path(INPUT_CSV).exists():
        print(f"\n错误: CSV文件不存在: {INPUT_CSV}")
        return
    
    try:
        # 1. 读取JSON文件
        data = read_json_file(INPUT_JSON)
        
        # 2. 读取CSV映射关系
        risk_mapping = read_csv_risk_mapping(INPUT_CSV)
        
        # 3. 更新风险等级
        updated_data = update_risk_levels(data, risk_mapping)
        
        # 4. 保存新文件
        save_json_file(updated_data, OUTPUT_JSON)
        
        print(f"\n{'=' * 70}")
        print("更新完成！")
        print(f"{'=' * 70}")
        print(f"\n输出文件: {OUTPUT_JSON}")
        print(f"\n提示: 新文件可以在QGIS中打开并应用颜色样式")
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

