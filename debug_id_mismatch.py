#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""调试ID不匹配问题"""

import json
import pandas as pd

# 1. 从CSV读取pipeline_id样本
print("="*70)
print("从CSV读取pipeline_id样本")
print("="*70)

df = pd.read_csv("曲靖管线关联关系.csv", encoding='utf-8', dtype=str, keep_default_na=False)
csv_ids = df[df['belong_qujing_pipeline_info'].str.strip() != '']['pipeline_id'].head(10).tolist()

print("CSV中的pipeline_id样本（前10个）:")
for i, pid in enumerate(csv_ids, 1):
    print(f"  {i}. '{pid}' (长度:{len(pid)}, 类型:{type(pid).__name__})")
print()

# 2. 从JSON读取id样本
print("="*70)
print("从JSON读取id样本")
print("="*70)

json_files = [
    "麒麟区燃气with_id.json",
    "马龙区燃气with_id.json",
    "经开区燃气with_id.json",
    "沾益区燃气with_id_merged.json",
]

for json_file in json_files:
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        features = data.get('features', [])[:3]  # 只看前3个
        print(f"\n{json_file} 的ID样本:")
        for feat in features:
            feat_id = feat.get('id') or feat.get('properties', {}).get('id')
            if feat_id:
                print(f"  - '{feat_id}' (长度:{len(str(feat_id))}, 类型:{type(feat_id).__name__})")
    except Exception as e:
        print(f"  错误: {e}")

print()

# 3. 检查是否有匹配
print("="*70)
print("检查匹配情况")
print("="*70)

# 加载所有JSON的ID
json_ids = set()
for json_file in json_files:
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for feat in data.get('features', []):
            feat_id = feat.get('id') or feat.get('properties', {}).get('id')
            if feat_id:
                json_ids.add(str(feat_id))
    except:
        pass

print(f"JSON中总共有 {len(json_ids)} 个唯一ID")

# 检查CSV样本是否在JSON中
print("\nCSV样本ID在JSON中的匹配情况:")
for i, csv_id in enumerate(csv_ids, 1):
    csv_id_clean = str(csv_id).strip()
    found = csv_id_clean in json_ids
    status = "✓ 找到" if found else "✗ 未找到"
    print(f"  {i}. {csv_id_clean}: {status}")

# 4. 显示JSON中的一些ID样本
print(f"\nJSON中的ID样本（前10个）:")
for i, jid in enumerate(list(json_ids)[:10], 1):
    print(f"  {i}. {jid}")

print()
print("="*70)

