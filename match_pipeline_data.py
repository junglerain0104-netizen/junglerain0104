#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
匹配管网数据并生成CSV
将JSON文件中的管网数据与CSV文件中的管道信息进行关联匹配
"""

import json
import pandas as pd
from pathlib import Path


def read_json_data(json_file):
    """
    读取JSON文件，提取每个feature的id、zh_label、管线起点、管线终点
    
    Args:
        json_file: JSON文件路径
        
    Returns:
        list: 包含字典的列表，每个字典包含id、zh_label、管线起点、管线终点
    """
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    features = []
    for feature in data.get('features', []):
        props = feature.get('properties', {})
        feature_data = {
            'id': props.get('id'),
            'zh_label': props.get('zh_label'),
            '管线起点': props.get('管线起点'),
            '管线终点': props.get('管线终点')
        }
        features.append(feature_data)
    
    return features


def read_csv_data(csv_file):
    """
    读取CSV文件，提取int_id、zh_label、pipeline_start、pipeline_end
    
    Args:
        csv_file: CSV文件路径
        
    Returns:
        DataFrame: 包含所需字段的DataFrame
    """
    df = pd.read_csv(csv_file, encoding='utf-8')
    # 提取需要的列
    result_df = df[['int_id', 'zh_label', 'pipeline_start', 'pipeline_end']].copy()
    return result_df


def read_filter_ids(filter_file):
    """
    读取筛选结果CSV，提取需要排除的id列表
    
    Args:
        filter_file: 筛选结果CSV文件路径
        
    Returns:
        set: 需要排除的id集合
    """
    df = pd.read_csv(filter_file, encoding='utf-8')
    filter_ids = set(df['id'].astype(str))
    return filter_ids


def normalize_string(s):
    """
    规范化字符串：去除首尾空格，处理None值
    
    Args:
        s: 输入字符串
        
    Returns:
        str or None: 规范化后的字符串，如果为空则返回None
    """
    if s is None:
        return None
    s = str(s).strip()
    return s if s else None


def match_data(json_features, csv_df, filter_ids):
    """
    匹配JSON和CSV数据
    
    Args:
        json_features: JSON中的feature列表
        csv_df: CSV数据的DataFrame
        filter_ids: 需要排除的id集合
        
    Returns:
        list: 匹配结果列表，每个元素包含pipeline_id、belong_qujing_pipeline_info、area
    """
    results = []
    
    for feature in json_features:
        # 提取字段并规范化
        pipeline_id = normalize_string(feature.get('id'))
        zh_label = normalize_string(feature.get('zh_label'))
        管线起点 = normalize_string(feature.get('管线起点'))
        管线终点 = normalize_string(feature.get('管线终点'))
        
        # 跳过null或空值记录
        if not pipeline_id or not zh_label or not 管线起点 or not 管线终点:
            continue
        
        # 排除在筛选结果CSV中的id
        if pipeline_id in filter_ids:
            continue
        
        # 在CSV中查找匹配的记录
        # 三个字段都完全匹配
        mask = (
            (csv_df['zh_label'].astype(str).str.strip() == zh_label) &
            (csv_df['pipeline_start'].astype(str).str.strip() == 管线起点) &
            (csv_df['pipeline_end'].astype(str).str.strip() == 管线终点)
        )
        
        matched_rows = csv_df[mask]
        
        # 如果找到匹配的记录，添加到结果中
        for _, row in matched_rows.iterrows():
            results.append({
                'pipeline_id': pipeline_id,
                'belong_qujing_pipeline_info': row['zh_label'],
                'area': '马龙区'
            })
    
    return results


def main():
    """主函数"""
    # 文件路径
    json_file = '曲靖-马龙区管网_with_id.json'
    csv_file = 'qujing_pipeline_info_202511251724.csv'
    filter_file = '筛选结果.csv'
    output_file = '匹配结果.csv'
    
    print("开始读取文件...")
    
    # 读取JSON文件
    json_features = read_json_data(json_file)
    print(f"从JSON文件中读取了 {len(json_features)} 条记录")
    
    # 读取CSV文件
    csv_df = read_csv_data(csv_file)
    print(f"从CSV文件中读取了 {len(csv_df)} 条记录")
    
    # 读取筛选结果
    filter_ids = read_filter_ids(filter_file)
    print(f"从筛选结果文件中读取了 {len(filter_ids)} 个需要排除的ID")
    
    # 匹配数据
    print("开始匹配数据...")
    results = match_data(json_features, csv_df, filter_ids)
    print(f"匹配到 {len(results)} 条记录")
    
    # 输出CSV
    if results:
        result_df = pd.DataFrame(results)
        # 使用UTF-8编码，包含BOM以便Excel正确显示中文
        result_df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"结果已保存到 {output_file}")
    else:
        print("没有匹配到任何记录")


if __name__ == '__main__':
    main()

