#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
燃气管线信息与管段组匹配脚本

处理流程：
1. 从关联关系CSV按 belong_qujing_pipeline_info 分组，找到每组的所有 pipeline_id
2. 在已有JSON中找到这些 pipeline_id 对应的要素，合并成管线组
3. 将管线组与管线信息CSV匹配
4. 输出：所有管线信息JSON、匹配上的JSON、未匹配上的JSON
"""

import json
import sys
from pathlib import Path
from collections import defaultdict

try:
    import pandas as pd  # type: ignore
except ImportError:
    pd = None


# === 用户可配置区域（修改这里即可） ===
# 输入文件
INPUT_RELATION_CSV = "曲靖管线关联关系.csv"
INPUT_INFO_CSV = "曲靖燃气管线信息.csv"
INPUT_JSON_FILES = [
    "麒麟区燃气with_id.json",
    "马龙区燃气with_id.json",
    "经开区燃气with_id.json",
    "沾益区燃气with_id_merged.json",
]

# 输出文件
OUTPUT_ALL_JSON = "曲靖燃气管线_所有信息.json"
OUTPUT_MATCHED_JSON = "曲靖燃气管线_已匹配管段组.json"
OUTPUT_UNMATCHED_JSON = "曲靖燃气管线_未匹配管段组.json"
OUTPUT_MATCHED_CSV = "曲靖燃气管线信息_匹配结果.csv"  # 新增：匹配结果CSV

# CSV列名配置
RELATION_BELONG_COL = "belong_qujing_pipeline_info"  # 关联关系CSV：所属管线信息ID
RELATION_PIPELINE_COL = "pipeline_id"                # 关联关系CSV：管段ID
INFO_ID_COL = "int_id"                               # 管线信息CSV：管线信息ID
# === 配置结束 ===


def load_csv_auto_encoding(csv_path: Path) -> pd.DataFrame:
    """自动检测编码加载CSV"""
    if pd is None:
        raise ImportError("需要 pandas，请先安装：pip install pandas")
    
    for encoding in ['utf-8', 'utf-8-sig', 'gbk', 'gb18030', 'ansi']:
        try:
            df = pd.read_csv(csv_path, encoding=encoding, dtype=str, keep_default_na=False)
            print(f"  成功读取（编码: {encoding}）")
            return df
        except (UnicodeDecodeError, UnicodeError):
            continue
        except Exception as e:
            print(f"  读取失败({encoding}): {e}")
            continue
    
    raise ValueError(f"无法读取CSV文件（尝试了多种编码）: {csv_path}")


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
                feat_id = feat.get('id') or feat.get('properties', {}).get('id')
                if feat_id:
                    id_to_feature[str(feat_id)] = feat
                    count += 1
            
            print(f"  已加载: {json_file} ({count} 个要素)")
        except Exception as e:
            print(f"  [错误] 加载JSON失败 {json_file}: {e}")
    
    return id_to_feature


def build_relation_groups(relation_df: pd.DataFrame) -> dict:
    """
    构建关联关系：belong_id -> [pipeline_id1, pipeline_id2, ...]
    
    Args:
        relation_df: 关联关系DataFrame
    
    Returns:
        dict: {belong_id: [pipeline_ids]}
    """
    groups = defaultdict(list)
    
    for _, row in relation_df.iterrows():
        belong_id = str(row.get(RELATION_BELONG_COL, '')).strip()
        pipeline_id = str(row.get(RELATION_PIPELINE_COL, '')).strip()
        
        if belong_id and pipeline_id:
            groups[belong_id].append(pipeline_id)
    
    return dict(groups)


def create_pipeline_group_feature(pipeline_ids: list, id_to_feature: dict, group_id: str, info_row: dict):
    """
    创建管线组要素（合并多个管段）
    
    Args:
        pipeline_ids: 管段ID列表
        id_to_feature: ID到feature的映射
        group_id: 管线组ID（int_id）
        info_row: 管线信息行（来自管线信息CSV）
    
    Returns:
        feature dict or None
    """
    # 收集所有匹配的要素
    matched_features = []
    for pid in pipeline_ids:
        if str(pid) in id_to_feature:
            matched_features.append(id_to_feature[str(pid)])
    
    if not matched_features:
        return None
    
    # 合并几何（MultiLineString）
    all_coords = []
    for feat in matched_features:
        geom = feat.get('geometry', {})
        geom_type = geom.get('type', '')
        coords = geom.get('coordinates', [])
        
        if geom_type == 'LineString' and coords:
            all_coords.append(coords)
        elif geom_type == 'MultiLineString' and coords:
            all_coords.extend(coords)
    
    # 构建管线组要素
    properties = dict(info_row)  # 保留管线信息CSV的所有列
    properties['pipeline_group_id'] = group_id
    properties['pipeline_ids'] = ','.join(pipeline_ids)  # 包含的管段ID
    properties['matched_count'] = len(matched_features)  # 匹配到的管段数
    properties['total_count'] = len(pipeline_ids)        # 总管段数
    
    geometry = {
        "type": "MultiLineString",
        "coordinates": all_coords
    } if all_coords else None
    
    feature = {
        "type": "Feature",
        "id": group_id,
        "properties": properties,
        "geometry": geometry
    }
    
    return feature


def main():
    print("=" * 60)
    print("燃气管线信息与管段组匹配工具")
    print("=" * 60)
    print()
    
    root = Path(".")
    
    # 1. 加载关联关系CSV
    print("[步骤1] 加载关联关系CSV...")
    relation_path = root / INPUT_RELATION_CSV
    if not relation_path.exists():
        print(f"错误：找不到文件 {relation_path}")
        sys.exit(1)
    
    relation_df = load_csv_auto_encoding(relation_path)
    print(f"  关联关系记录数: {len(relation_df)}")
    
    # 检查必需列
    if RELATION_BELONG_COL not in relation_df.columns:
        print(f"错误：关联关系CSV缺少列 '{RELATION_BELONG_COL}'")
        sys.exit(1)
    if RELATION_PIPELINE_COL not in relation_df.columns:
        print(f"错误：关联关系CSV缺少列 '{RELATION_PIPELINE_COL}'")
        sys.exit(1)
    
    # 构建关联分组
    relation_groups = build_relation_groups(relation_df)
    print(f"  关联分组数: {len(relation_groups)}")
    print()
    
    # 2. 加载JSON文件
    print("[步骤2] 加载已有JSON文件...")
    id_to_feature = load_json_features(INPUT_JSON_FILES)
    print(f"  总要素数: {len(id_to_feature)}")
    print()
    
    # 3. 加载管线信息CSV
    print("[步骤3] 加载管线信息CSV...")
    info_path = root / INPUT_INFO_CSV
    if not info_path.exists():
        print(f"错误：找不到文件 {info_path}")
        sys.exit(1)
    
    info_df = load_csv_auto_encoding(info_path)
    print(f"  管线信息记录数: {len(info_df)}")
    
    # 检查必需列
    if INFO_ID_COL not in info_df.columns:
        print(f"错误：管线信息CSV缺少列 '{INFO_ID_COL}'")
        sys.exit(1)
    print()
    
    # 4. 匹配管线组
    print("[步骤4] 匹配管线组...")
    all_features = []
    matched_features = []
    unmatched_features = []
    
    matched_count = 0
    unmatched_count = 0
    
    for _, row in info_df.iterrows():
        info_id = str(row.get(INFO_ID_COL, '')).strip()
        
        if not info_id:
            continue
        
        # 转换为字典
        info_dict = {k: ('' if pd.isna(v) else str(v)) for k, v in row.items()}
        
        # 查找关联的管段IDs
        pipeline_ids = relation_groups.get(info_id, [])
        
        if pipeline_ids:
            # 创建管线组要素
            feature = create_pipeline_group_feature(pipeline_ids, id_to_feature, info_id, info_dict)
            
            if feature and feature.get('geometry'):
                # 匹配成功（有几何信息）
                matched_features.append(feature)
                all_features.append(feature)
                matched_count += 1
            else:
                # 有关联但无几何信息
                feature_no_geom = {
                    "type": "Feature",
                    "id": info_id,
                    "properties": {**info_dict, 'pipeline_ids': ','.join(pipeline_ids), 'matched_count': 0, 'total_count': len(pipeline_ids)},
                    "geometry": None
                }
                unmatched_features.append(feature_no_geom)
                all_features.append(feature_no_geom)
                unmatched_count += 1
        else:
            # 无关联管段
            feature_no_relation = {
                "type": "Feature",
                "id": info_id,
                "properties": {**info_dict, 'pipeline_ids': '', 'matched_count': 0, 'total_count': 0},
                "geometry": None
            }
            unmatched_features.append(feature_no_relation)
            all_features.append(feature_no_relation)
            unmatched_count += 1
    
    print(f"  匹配成功（有几何）: {matched_count}")
    print(f"  未匹配（无几何或无关联）: {unmatched_count}")
    print()
    
    # 5. 输出JSON文件
    print("[步骤5] 输出结果...")
    
    # 所有管线信息
    all_geojson = {
        "type": "FeatureCollection",
        "name": "曲靖燃气管线信息（所有）",
        "features": all_features
    }
    with (root / OUTPUT_ALL_JSON).open('w', encoding='utf-8') as f:
        json.dump(all_geojson, f, ensure_ascii=False, indent=2)
    print(f"  已输出: {OUTPUT_ALL_JSON} ({len(all_features)} 条)")
    
    # 已匹配管段组
    matched_geojson = {
        "type": "FeatureCollection",
        "name": "曲靖燃气管线信息（已匹配管段组）",
        "features": matched_features
    }
    with (root / OUTPUT_MATCHED_JSON).open('w', encoding='utf-8') as f:
        json.dump(matched_geojson, f, ensure_ascii=False, indent=2)
    print(f"  已输出: {OUTPUT_MATCHED_JSON} ({len(matched_features)} 条)")
    
    # 未匹配管段组
    unmatched_geojson = {
        "type": "FeatureCollection",
        "name": "曲靖燃气管线信息（未匹配管段组）",
        "features": unmatched_features
    }
    with (root / OUTPUT_UNMATCHED_JSON).open('w', encoding='utf-8') as f:
        json.dump(unmatched_geojson, f, ensure_ascii=False, indent=2)
    print(f"  已输出: {OUTPUT_UNMATCHED_JSON} ({len(unmatched_features)} 条)")
    print()
    
    # 6. 输出匹配结果CSV
    print("[步骤6] 输出匹配结果CSV...")
    
    # 创建结果DataFrame
    result_rows = []
    for _, row in info_df.iterrows():
        info_id = str(row.get(INFO_ID_COL, '')).strip()
        if not info_id:
            continue
        
        # 获取关联的管段IDs
        pipeline_ids = relation_groups.get(info_id, [])
        
        # 获取匹配到的管段IDs（在JSON中实际找到的）
        matched_ids = []
        for pid in pipeline_ids:
            pid_str = str(pid).strip()
            if pid_str and pid_str in id_to_feature:
                matched_ids.append(pid_str)
        
        # 构建结果行
        result_row = dict(row)
        result_row['关联管段数'] = len(pipeline_ids)
        result_row['匹配管段数'] = len(matched_ids)
        result_row['是否匹配到管段'] = '是' if matched_ids else '否'
        result_row['匹配管段IDs'] = ','.join(matched_ids) if matched_ids else ''
        
        result_rows.append(result_row)
    
    result_df = pd.DataFrame(result_rows)
    
    # 保存CSV（使用utf-8-sig编码，便于Excel打开）
    result_csv_path = root / OUTPUT_MATCHED_CSV
    result_df.to_csv(result_csv_path, index=False, encoding='utf-8-sig')
    print(f"  已输出: {OUTPUT_MATCHED_CSV} ({len(result_df)} 条)")
    print(f"    新增列：关联管段数、匹配管段数、是否匹配到管段、匹配管段IDs")
    print()
    
    print("=" * 60)
    print("处理完成！")
    print("=" * 60)
    print(f"总管线信息数: {len(all_features)}")
    print(f"  - 匹配成功（有几何）: {matched_count}")
    print(f"  - 未匹配（无几何或无关联）: {unmatched_count}")
    print()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n发生错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

