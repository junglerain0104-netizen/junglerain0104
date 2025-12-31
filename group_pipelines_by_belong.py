#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按belong_qujing_pipeline_info分组管线脚本

处理流程：
1. 从关联关系CSV读取，按belong_qujing_pipeline_info分组
2. 收集每组的所有pipeline_id
3. 在JSON文件中查找这些pipeline_id对应的管段
4. 合并为管线组，输出JSON
"""

import json
import sys
from pathlib import Path
from collections import defaultdict

try:
    import pandas as pd
except ImportError:
    pd = None


# === 用户可配置区域（修改这里即可） ===
# 输入文件
INPUT_RELATION_CSV = "曲靖管线关联关系.csv"
INPUT_JSON_FILES = [
    "麒麟区燃气with_id.json",
    "马龙区燃气with_id.json",
    "经开区燃气with_id.json",
    "沾益区燃气with_id_merged.json",
]

# 输出文件
OUTPUT_JSON = "燃气管线组_按belong分组.json"

# CSV列名
BELONG_COL = "belong_qujing_pipeline_info"  # 分组列
PIPELINE_COL = "pipeline_id"                 # 管段ID列
# === 配置结束 ===


def load_csv_auto_encoding(csv_path: Path) -> pd.DataFrame:
    """自动检测编码加载CSV"""
    if pd is None:
        raise ImportError("需要 pandas，请先安装：pip install pandas")
    
    for encoding in ['utf-8', 'utf-8-sig', 'gbk', 'gb18030']:
        try:
            df = pd.read_csv(csv_path, encoding=encoding, dtype=str, keep_default_na=False)
            print(f"  成功读取CSV（编码: {encoding}）")
            return df
        except (UnicodeDecodeError, UnicodeError):
            continue
        except Exception as e:
            print(f"  读取失败({encoding}): {e}")
            continue
    
    raise ValueError(f"无法读取CSV文件: {csv_path}")


def load_json_features(json_files: list) -> dict:
    """
    加载所有JSON文件，建立 id 到 feature 的映射
    
    Returns:
        dict: {id: feature}
    """
    id_to_feature = {}
    
    for json_file in json_files:
        json_path = Path(json_file)
        if not json_path.exists():
            print(f"  [警告] 找不到JSON文件: {json_file}")
            continue
        
        try:
            with json_path.open('r', encoding='utf-8') as f:
                data = json.load(f)
            
            features = data.get('features', [])
            count = 0
            for feat in features:
                # 优先从properties中读取id，然后才是feature顶层的id
                properties = feat.get('properties', {})
                feat_id = properties.get('id') or feat.get('id')
                
                if feat_id:
                    feat_id_str = str(feat_id).strip()
                    id_to_feature[feat_id_str] = feat
                    count += 1
            
            print(f"  已加载: {json_file} ({count} 个要素)")
        except Exception as e:
            print(f"  [错误] 加载JSON失败 {json_file}: {e}")
    
    return id_to_feature


def build_belong_groups(relation_df: pd.DataFrame) -> dict:
    """
    按belong_qujing_pipeline_info分组，构建：belong_id -> [pipeline_ids]
    
    Returns:
        dict: {belong_id: [pipeline_id1, pipeline_id2, ...]}
    """
    groups = defaultdict(list)
    
    for _, row in relation_df.iterrows():
        belong_id = str(row.get(BELONG_COL, '')).strip()
        pipeline_id = str(row.get(PIPELINE_COL, '')).strip()
        
        # 只处理belong_id不为空的记录
        if belong_id and pipeline_id:
            groups[belong_id].append(pipeline_id)
    
    return dict(groups)


def create_pipeline_group_feature(belong_id: str, pipeline_ids: list, id_to_feature: dict):
    """
    创建管线组要素（合并多个管段）
    
    Args:
        belong_id: belong_qujing_pipeline_info值
        pipeline_ids: 该组包含的所有pipeline_id
        id_to_feature: ID到feature的映射
    
    Returns:
        feature dict (总是返回，即使没有几何信息)
    """
    # 收集所有匹配的要素
    matched_features = []
    matched_ids = []
    unmatched_ids = []
    
    for pid in pipeline_ids:
        pid_str = str(pid).strip()
        if pid_str:
            if pid_str in id_to_feature:
                matched_features.append(id_to_feature[pid_str])
                matched_ids.append(pid_str)
            else:
                unmatched_ids.append(pid_str)
    
    # 合并几何（MultiLineString）
    all_coords = []
    if matched_features:
        for feat in matched_features:
            geom = feat.get('geometry', {})
            if not geom:
                continue
                
            geom_type = geom.get('type', '')
            coords = geom.get('coordinates', [])
            
            if geom_type == 'LineString' and coords:
                all_coords.append(coords)
            elif geom_type == 'MultiLineString' and coords:
                all_coords.extend(coords)
    
    # 构建管线组要素（包含所有pipeline_id，包括未匹配的）
    properties = {
        'belong_id': belong_id,
        'all_pipeline_ids': ','.join(pipeline_ids),          # 所有的pipeline_id
        'matched_pipeline_ids': ','.join(matched_ids),       # 匹配到的pipeline_id
        'unmatched_pipeline_ids': ','.join(unmatched_ids),   # 未匹配的pipeline_id
        'total_pipeline_count': len(pipeline_ids),           # 关联关系中的管段总数
        'matched_pipeline_count': len(matched_ids),          # 在JSON中找到的管段数
        'unmatched_pipeline_count': len(unmatched_ids),      # 未在JSON中找到的管段数
        'has_geometry': 'Yes' if all_coords else 'No',       # 是否有几何信息
        'match_rate': f"{len(matched_ids) / len(pipeline_ids) * 100:.1f}%" if pipeline_ids else "0.0%"
    }
    
    geometry = {
        "type": "MultiLineString",
        "coordinates": all_coords
    } if all_coords else None
    
    feature = {
        "type": "Feature",
        "id": belong_id,
        "properties": properties,
        "geometry": geometry
    }
    
    return feature


def main():
    print("=" * 70)
    print("按belong_qujing_pipeline_info分组管线工具")
    print("=" * 70)
    print()
    
    root = Path(".")
    
    # 1. 加载关联关系CSV
    print("[步骤1] 加载关联关系CSV...")
    relation_path = root / INPUT_RELATION_CSV
    if not relation_path.exists():
        print(f"错误：找不到文件 {relation_path}")
        sys.exit(1)
    
    relation_df = load_csv_auto_encoding(relation_path)
    print(f"  关联关系总记录数: {len(relation_df)}")
    
    # 检查必需列
    if BELONG_COL not in relation_df.columns:
        print(f"错误：CSV缺少列 '{BELONG_COL}'")
        print(f"可用列: {relation_df.columns.tolist()}")
        sys.exit(1)
    if PIPELINE_COL not in relation_df.columns:
        print(f"错误：CSV缺少列 '{PIPELINE_COL}'")
        print(f"可用列: {relation_df.columns.tolist()}")
        sys.exit(1)
    
    # 统计非空的belong记录
    non_empty = relation_df[relation_df[BELONG_COL].str.strip() != '']
    print(f"  有{BELONG_COL}的记录数: {len(non_empty)}")
    print()
    
    # 2. 构建分组
    print("[步骤2] 按belong_qujing_pipeline_info分组...")
    belong_groups = build_belong_groups(relation_df)
    print(f"  唯一的belong_qujing_pipeline_info数量: {len(belong_groups)}")
    
    # 统计信息
    total_pipeline_ids = sum(len(pids) for pids in belong_groups.values())
    print(f"  关联的pipeline_id总数: {total_pipeline_ids}")
    print()
    
    # 显示示例
    print("  示例（前3组）:")
    for i, (belong_id, pipeline_ids) in enumerate(list(belong_groups.items())[:3]):
        print(f"    belong_id: {belong_id}")
        print(f"      -> {len(pipeline_ids)} 个pipeline_id: {', '.join(pipeline_ids[:5])}{'...' if len(pipeline_ids) > 5 else ''}")
    print()
    
    # 3. 加载JSON文件
    print("[步骤3] 加载JSON文件...")
    id_to_feature = load_json_features(INPUT_JSON_FILES)
    print(f"  JSON中的总要素数: {len(id_to_feature)}")
    print()
    
    # 4. 创建管线组
    print("[步骤4] 创建管线组...")
    pipeline_groups = []
    groups_with_geometry = 0
    groups_without_geometry = 0
    total_matched_ids = 0
    total_unmatched_ids = 0
    
    for belong_id, pipeline_ids in belong_groups.items():
        feature = create_pipeline_group_feature(belong_id, pipeline_ids, id_to_feature)
        pipeline_groups.append(feature)
        
        matched_count = feature['properties']['matched_pipeline_count']
        unmatched_count = feature['properties']['unmatched_pipeline_count']
        
        if feature['geometry'] is not None:
            groups_with_geometry += 1
        else:
            groups_without_geometry += 1
        
        total_matched_ids += matched_count
        total_unmatched_ids += unmatched_count
    
    print(f"  生成的管线组总数: {len(pipeline_groups)}")
    print(f"  有几何信息的管线组: {groups_with_geometry}")
    print(f"  无几何信息的管线组: {groups_without_geometry}")
    print(f"  匹配到的pipeline_id总数: {total_matched_ids}")
    print(f"  未匹配的pipeline_id总数: {total_unmatched_ids}")
    print()
    
    # 5. 输出JSON
    print("[步骤5] 输出结果...")
    
    output_geojson = {
        "type": "FeatureCollection",
        "name": "燃气管线组（按belong_qujing_pipeline_info分组）",
        "crs": {
            "type": "name",
            "properties": {
                "name": "urn:ogc:def:crs:EPSG::4490"
            }
        },
        "features": pipeline_groups
    }
    
    output_path = root / OUTPUT_JSON
    with output_path.open('w', encoding='utf-8') as f:
        json.dump(output_geojson, f, ensure_ascii=False, indent=2)
    
    print(f"  已输出: {OUTPUT_JSON}")
    print(f"    总管线组数: {len(pipeline_groups)}")
    print()
    
    # 统计信息
    print("=" * 70)
    print("统计摘要")
    print("=" * 70)
    print(f"输入:")
    print(f"  - 关联关系记录数: {len(relation_df)}")
    print(f"  - 唯一belong_id数: {len(belong_groups)}")
    print(f"  - 关联的pipeline_id总数: {total_pipeline_ids}")
    print(f"  - JSON中的要素总数: {len(id_to_feature)}")
    print()
    print(f"输出:")
    print(f"  - 管线组总数: {len(pipeline_groups)} (应该等于唯一belong_id数)")
    print(f"  - 有几何信息的管线组: {groups_with_geometry}")
    print(f"  - 无几何信息的管线组: {groups_without_geometry}")
    print(f"  - 匹配的pipeline_id数: {total_matched_ids}")
    print(f"  - 未匹配的pipeline_id数: {total_unmatched_ids}")
    print(f"  - 匹配率: {total_matched_ids / total_pipeline_ids * 100:.1f}%")
    print()
    print("=" * 70)
    print("处理完成！")
    print("=" * 70)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n发生错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

