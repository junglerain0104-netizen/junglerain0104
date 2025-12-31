#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""调试match_pipeline_groups.py的匹配问题"""

import json
import pandas as pd
from pathlib import Path

# 1. 检查4个JSON文件有多少条记录
print("=" * 60)
print("检查JSON文件")
print("=" * 60)

json_files = [
    "麒麟区燃气with_id.json",
    "马龙区燃气with_id.json",
    "经开区燃气with_id.json",
    "沾益区燃气with_id_merged.json",
]

total_json_ids = set()
for json_file in json_files:
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        features = data.get('features', [])
        ids = set()
        for feat in features:
            feat_id = feat.get('id') or feat.get('properties', {}).get('id')
            if feat_id:
                ids.add(str(feat_id))
        total_json_ids.update(ids)
        print(f"{json_file}: {len(features)} 条记录, {len(ids)} 个唯一ID")
    except Exception as e:
        print(f"{json_file}: 无法读取 - {e}")

print(f"\n总计: {len(total_json_ids)} 个唯一ID在JSON文件中")
print()

# 2. 检查关联关系CSV
print("=" * 60)
print("检查关联关系CSV")
print("=" * 60)

try:
    relation_df = pd.read_csv("曲靖管线关联关系.csv", encoding='utf-8-sig', dtype=str, keep_default_na=False)
    print(f"关联关系总记录数: {len(relation_df)}")
    
    # 统计有belong_qujing_pipeline_info的记录
    non_empty_belong = relation_df[relation_df['belong_qujing_pipeline_info'].str.strip() != '']
    print(f"有belong_qujing_pipeline_info的记录: {len(non_empty_belong)}")
    
    # 唯一的belong_qujing_pipeline_info
    unique_belongs = non_empty_belong['belong_qujing_pipeline_info'].nunique()
    print(f"唯一的belong_qujing_pipeline_info数量: {unique_belongs}")
    
    # 这些记录的pipeline_id
    pipeline_ids_in_csv = set(non_empty_belong['pipeline_id'].str.strip())
    pipeline_ids_in_csv.discard('')
    print(f"关联关系中的唯一pipeline_id数量: {len(pipeline_ids_in_csv)}")
    
    # 匹配分析
    matched_ids = total_json_ids.intersection(pipeline_ids_in_csv)
    unmatched_ids = pipeline_ids_in_csv - total_json_ids
    
    print(f"\n匹配到的pipeline_id: {len(matched_ids)}")
    print(f"未匹配的pipeline_id: {len(unmatched_ids)}")
    
    print(f"\n匹配率: {len(matched_ids) / len(pipeline_ids_in_csv) * 100:.1f}%")
    
    # 显示一些未匹配的ID样本
    if unmatched_ids:
        print(f"\n未匹配的pipeline_id样本（前10个）:")
        for i, pid in enumerate(list(unmatched_ids)[:10]):
            print(f"  {pid}")
    
    # 显示一些匹配的ID样本
    if matched_ids:
        print(f"\n匹配的pipeline_id样本（前10个）:")
        for i, pid in enumerate(list(matched_ids)[:10]):
            print(f"  {pid}")
    
except Exception as e:
    print(f"错误: {e}")
    import traceback
    traceback.print_exc()

print()

# 3. 检查管线信息CSV
print("=" * 60)
print("检查管线信息CSV")
print("=" * 60)

try:
    info_df = pd.read_csv("曲靖燃气管线信息.csv", encoding='utf-8-sig', dtype=str, keep_default_na=False)
    print(f"管线信息总记录数: {len(info_df)}")
    
    # 检查int_id
    non_empty_int_id = info_df[info_df['int_id'].str.strip() != '']
    print(f"有int_id的记录: {len(non_empty_int_id)}")
    
except Exception as e:
    print(f"错误: {e}")

print()
print("=" * 60)
print("分析完成")
print("=" * 60)

