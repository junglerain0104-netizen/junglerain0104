#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
处理马龙区管网信息Excel文件
根据JSON数据匹配并添加管线ID字段，将多个ID展开为多行
"""

import pandas as pd
import json


def main():
    """主函数：处理马龙区管网信息"""
    
    print("开始处理马龙区管网信息...")
    
    # 1. 读取Excel文件
    print("正在读取 马龙区管网信息.xlsx...")
    try:
        df = pd.read_excel('马龙区管网信息.xlsx')
        print(f"成功读取Excel文件，共 {len(df)} 行数据")
        print(f"Excel列名: {list(df.columns)}")
        
        # 检查并去重
        original_count = len(df)
        df = df.drop_duplicates(subset=['名称', '管线起点', '管线终点'], keep='first')
        dedup_count = len(df)
        if original_count > dedup_count:
            print(f"检测到重复数据，已去重: {original_count} -> {dedup_count} (删除了 {original_count - dedup_count} 条)")
        
    except Exception as e:
        print(f"读取Excel文件失败: {e}")
        return
    
    # 2. 读取JSON文件
    print("\n正在读取 曲靖-马龙区管网_with_id.json...")
    try:
        with open('曲靖-马龙区管网_with_id.json', 'r', encoding='utf-8') as f:
            json_data = json.load(f)
        print(f"成功读取JSON文件，共 {len(json_data['features'])} 个features")
    except Exception as e:
        print(f"读取JSON文件失败: {e}")
        return
    
    # 3. 构建匹配字典
    print("\n正在构建匹配字典...")
    # key: (zh_label, 管线起点, 管线终点)
    # value: [id1, id2, ...]
    id_mapping = {}
    
    for feature in json_data['features']:
        props = feature['properties']
        zh_label = props.get('zh_label')
        start_point = props.get('管线起点')
        end_point = props.get('管线终点')
        feature_id = props.get('id')
        
        # 创建匹配键
        key = (zh_label, start_point, end_point)
        
        # 添加到字典
        if key not in id_mapping:
            id_mapping[key] = []
        if feature_id is not None:
            id_mapping[key].append(feature_id)
    
    print(f"构建完成，共 {len(id_mapping)} 个唯一的匹配键")
    
    # 4. 展开数据：为每个ID创建单独的行
    print("\n正在展开数据...")
    expanded_rows = []
    
    for idx, row in df.iterrows():
        # 获取Excel中的三个字段
        name = row.get('名称')
        start = row.get('管线起点')
        end = row.get('管线终点')
        
        # 创建匹配键
        key = (name, start, end)
        
        # 获取匹配的id列表
        ids = id_mapping.get(key, [])
        
        if ids:
            # 如果有匹配的ID，为每个ID创建一行
            for id_val in ids:
                new_row = row.copy()
                new_row['id'] = id_val
                expanded_rows.append(new_row)
        else:
            # 如果没有匹配的ID，保留原行，id为空
            new_row = row.copy()
            new_row['id'] = None
            expanded_rows.append(new_row)
    
    # 创建新的DataFrame
    df_expanded = pd.DataFrame(expanded_rows)
    
    # 统计信息
    original_count = len(df)
    expanded_count = len(df_expanded)
    matched_count = df_expanded['id'].notna().sum()
    unmatched_count = df_expanded['id'].isna().sum()
    
    print(f"\n数据展开完成:")
    print(f"- 原始行数: {original_count}")
    print(f"- 展开后行数: {expanded_count}")
    print(f"- 增加了: {expanded_count - original_count} 行")
    print(f"- 有ID的行: {matched_count}")
    print(f"- 无ID的行: {unmatched_count}")
    
    # 显示一些展开示例
    print("\n展开示例（前5条有ID的记录）:")
    matched_rows = df_expanded[df_expanded['id'].notna()].head(5)
    for idx, row in matched_rows.iterrows():
        print(f"  - 名称: {row.get('名称')}")
        print(f"    起点: {row.get('管线起点')}")
        print(f"    终点: {row.get('管线终点')}")
        print(f"    ID: {row['id']}")
        print()
    
    # 显示未匹配的示例
    if unmatched_count > 0:
        print("未匹配示例（前3条）:")
        unmatched_rows = df_expanded[df_expanded['id'].isna()].head(3)
        for idx, row in unmatched_rows.iterrows():
            print(f"  - 名称: {row.get('名称')}")
            print(f"    起点: {row.get('管线起点')}")
            print(f"    终点: {row.get('管线终点')}")
            print()
    
    # 5. 保存结果
    output_file = '马龙区管网信息_with_id.xlsx'
    print(f"\n正在保存结果到 {output_file}...")
    try:
        df_expanded.to_excel(output_file, index=False)
        print(f"成功保存到 {output_file}")
    except Exception as e:
        print(f"保存文件失败: {e}")
        return
    
    print("\n处理完成！")


if __name__ == '__main__':
    main()
