#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将曲靖燃气管线信息CSV与管段组地理信息合并
- 读取曲靖燃气管线信息.csv
- 读取燃气管线组_按belong分组.json
- 根据int_id匹配belong_id，添加地理信息
- 输出全部记录JSON和仅匹配上的JSON
"""

import json
import pandas as pd
from pathlib import Path
from typing import Dict, Any, Optional

# === 用户可配置区域（修改这里即可） ===
INPUT_CSV = "曲靖燃气管线信息.csv"
INPUT_JSON = "燃气管线组_按belong分组.json"
OUTPUT_ALL_JSON = "曲靖燃气管线_所有信息.json"
OUTPUT_MATCHED_JSON = "曲靖燃气管线_已匹配管段组.json"
# === 配置结束 ===


def load_csv(csv_path: Path) -> pd.DataFrame:
    """
    加载CSV文件，尝试多种编码
    """
    encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb18030', 'gb2312']
    
    for enc in encodings:
        try:
            df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding=enc)
            print(f"  成功读取CSV（编码: {enc}）")
            return df
        except (UnicodeDecodeError, Exception) as e:
            continue
    
    raise RuntimeError(f"无法读取CSV文件 {csv_path}，已尝试编码：{encodings}")


def load_json(json_path: Path) -> dict:
    """
    加载JSON文件
    """
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def create_feature_from_csv_row(row: pd.Series, group_geometry: Optional[dict] = None, 
                                 group_properties: Optional[dict] = None) -> dict:
    """
    从CSV行和管段组信息创建GeoJSON Feature
    
    Args:
        row: CSV的一行数据
        group_geometry: 管段组的geometry（可能为None）
        group_properties: 管段组的properties（可能为None）
    
    Returns:
        GeoJSON Feature对象
    """
    # 将CSV行转为字典
    properties = row.to_dict()
    
    # 如果有管段组信息，添加到properties中
    if group_properties:
        # 添加管段组的统计信息
        properties['all_pipeline_ids'] = group_properties.get('all_pipeline_ids', '')
        properties['total_pipeline_count'] = group_properties.get('total_pipeline_count', 0)
        properties['matched_pipeline_ids'] = group_properties.get('matched_pipeline_ids', '')
        properties['matched_pipeline_count'] = group_properties.get('matched_pipeline_count', 0)
        properties['unmatched_pipeline_ids'] = group_properties.get('unmatched_pipeline_ids', '')
        properties['unmatched_pipeline_count'] = group_properties.get('unmatched_pipeline_count', 0)
        properties['has_geometry'] = group_properties.get('has_geometry', '否')
    else:
        # 如果没有匹配到管段组
        properties['all_pipeline_ids'] = ''
        properties['total_pipeline_count'] = 0
        properties['matched_pipeline_ids'] = ''
        properties['matched_pipeline_count'] = 0
        properties['unmatched_pipeline_ids'] = ''
        properties['unmatched_pipeline_count'] = 0
        properties['has_geometry'] = '否'
    
    # 创建feature
    feature = {
        "type": "Feature",
        "id": str(row.get('int_id', '')),
        "properties": properties,
        "geometry": group_geometry  # 可能是None
    }
    
    return feature


def main():
    print("\n" + "=" * 70)
    print("将燃气管线信息与管段组地理信息合并")
    print("=" * 70)
    
    # 加载CSV
    print("\n[步骤1] 加载燃气管线信息CSV...")
    csv_path = Path(INPUT_CSV)
    if not csv_path.exists():
        print(f"  错误：CSV文件不存在: {INPUT_CSV}")
        return
    
    df = load_csv(csv_path)
    print(f"  燃气管线信息总数: {len(df)}")
    
    # 加载管段组JSON
    print("\n[步骤2] 加载管段组JSON...")
    json_path = Path(INPUT_JSON)
    if not json_path.exists():
        print(f"  错误：JSON文件不存在: {INPUT_JSON}")
        return
    
    group_data = load_json(json_path)
    features = group_data.get('features', [])
    print(f"  管段组总数: {len(features)}")
    
    # 创建 belong_id -> feature 的映射
    print("\n[步骤3] 创建belong_id映射...")
    group_map: Dict[str, dict] = {}
    for feat in features:
        belong_id = feat.get('id') or feat.get('properties', {}).get('belong_id')
        if belong_id:
            group_map[str(belong_id).strip()] = feat
    print(f"  映射的belong_id数量: {len(group_map)}")
    
    # 合并数据
    print("\n[步骤4] 合并数据...")
    all_features = []
    matched_features = []
    matched_count = 0
    unmatched_count = 0
    
    for idx, row in df.iterrows():
        int_id = str(row.get('int_id', '')).strip()
        
        # 查找对应的管段组
        group_feat = group_map.get(int_id)
        
        if group_feat:
            # 匹配到管段组
            group_geometry = group_feat.get('geometry')
            group_properties = group_feat.get('properties', {})
            
            # 创建feature
            feature = create_feature_from_csv_row(row, group_geometry, group_properties)
            all_features.append(feature)
            
            # 只有geometry不为None的才加入matched
            if group_geometry is not None:
                matched_features.append(feature)
                matched_count += 1
            else:
                unmatched_count += 1
        else:
            # 未匹配到管段组
            feature = create_feature_from_csv_row(row, None, None)
            all_features.append(feature)
            unmatched_count += 1
    
    print(f"  处理记录数: {len(all_features)}")
    print(f"  有几何信息的记录: {matched_count}")
    print(f"  无几何信息的记录: {unmatched_count}")
    
    # 输出全部JSON
    print("\n[步骤5] 输出JSON文件...")
    all_collection = {
        "type": "FeatureCollection",
        "features": all_features
    }
    
    with open(OUTPUT_ALL_JSON, 'w', encoding='utf-8') as f:
        json.dump(all_collection, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 已输出全部记录: {OUTPUT_ALL_JSON} ({len(all_features)} 条)")
    
    # 输出仅匹配上的JSON
    matched_collection = {
        "type": "FeatureCollection",
        "features": matched_features
    }
    
    with open(OUTPUT_MATCHED_JSON, 'w', encoding='utf-8') as f:
        json.dump(matched_collection, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 已输出匹配记录: {OUTPUT_MATCHED_JSON} ({len(matched_features)} 条)")
    
    # 统计摘要
    print("\n" + "=" * 70)
    print("统计摘要")
    print("=" * 70)
    print(f"输入:")
    print(f"  - CSV记录数: {len(df)}")
    print(f"  - 管段组数: {len(features)}")
    print(f"\n输出:")
    print(f"  - 全部记录: {len(all_features)}")
    print(f"  - 有几何信息: {matched_count} ({matched_count/len(all_features)*100:.1f}%)")
    print(f"  - 无几何信息: {unmatched_count} ({unmatched_count/len(all_features)*100:.1f}%)")
    print("=" * 70)
    print("处理完成！")
    print("=" * 70 + "\n")


if __name__ == '__main__':
    main()

