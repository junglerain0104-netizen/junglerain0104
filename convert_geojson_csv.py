#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
GeoJSON/JSON 与 CSV 互相转换工具
- JSON → CSV: 将geometry转换为wkt_geom字段
- CSV → JSON: 将wkt_geom字段转换为geometry
"""

# ==================== 配置区（在这里修改） ====================

# 转换方向：'json2csv' 或 'csv2json'
CONVERT_MODE = 'json2csv'

# ===== JSON转CSV配置 =====
# 输入JSON/GeoJSON文件
INPUT_JSON = "曲靖燃气管线合并后251227-with_id.json"
# 输出CSV文件
OUTPUT_CSV = "曲靖燃气管线合并后251227-with_id.csv"

# ===== CSV转JSON配置 =====
# 输入CSV文件（带wkt_geom列）
INPUT_CSV = "曲靖燃气管线合并后251227.csv"
# 输出JSON/GeoJSON文件
OUTPUT_JSON = "曲靖燃气管线合并后251227_恢复.json"

# WKT几何列名
WKT_COLUMN = "wkt_geom"

# 输出JSON时的坐标系（可选）
OUTPUT_CRS = "EPSG:4490"  # CGCS2000

# ==================== 配置结束 ====================


import json
import pandas as pd
import geopandas as gpd
from shapely import wkt
from shapely.geometry import mapping
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


def json_to_csv(input_json, output_csv, wkt_column='wkt_geom'):
    """
    将JSON/GeoJSON转换为CSV，geometry字段转为WKT
    
    Args:
        input_json: 输入JSON文件路径
        output_csv: 输出CSV文件路径
        wkt_column: WKT列名
    """
    print("="*80)
    print("JSON/GeoJSON → CSV 转换")
    print("="*80)
    print(f"输入: {input_json}")
    print(f"输出: {output_csv}")
    
    # 1. 读取JSON
    print(f"\n[1/3] 正在读取JSON文件...")
    try:
        with open(input_json, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 判断是FeatureCollection还是直接的features数组
        if isinstance(data, dict) and 'features' in data:
            features = data['features']
            crs_info = data.get('crs')
        elif isinstance(data, list):
            features = data
            crs_info = None
        else:
            print(f"  ✗ 不支持的JSON格式")
            return None
        
        print(f"  ✓ 成功读取 {len(features)} 个要素")
        if crs_info:
            print(f"  ✓ 坐标系: {crs_info}")
        
    except Exception as e:
        print(f"  ✗ 读取失败: {e}")
        return None
    
    # 2. 转换为DataFrame
    print(f"\n[2/3] 转换为CSV格式...")
    rows = []
    
    for idx, feature in enumerate(features):
        # 进度显示
        if (idx + 1) % 1000 == 0:
            print(f"  进度: {idx + 1}/{len(features)} ({(idx + 1) / len(features) * 100:.1f}%)")
        
        try:
            # 提取properties
            props = feature.get('properties', {})
            if not isinstance(props, dict):
                props = {}
            
            # 添加顶层id（如果存在）
            if 'id' in feature:
                props['feature_id'] = feature['id']
            
            # 提取geometry并转换为WKT
            geometry = feature.get('geometry')
            if geometry:
                # 将GeoJSON geometry转换为Shapely对象
                try:
                    from shapely.geometry import shape
                    geom_obj = shape(geometry)
                    props[wkt_column] = geom_obj.wkt
                except Exception as e:
                    print(f"    ⚠ 第{idx}个要素几何转换失败: {e}")
                    props[wkt_column] = ""
            else:
                props[wkt_column] = ""
            
            rows.append(props)
            
        except Exception as e:
            print(f"  ⚠ 处理第{idx}个要素时出错: {e}")
            continue
    
    df = pd.DataFrame(rows)
    
    # 将wkt_column列移到第一列
    if wkt_column in df.columns:
        cols = df.columns.tolist()
        cols.remove(wkt_column)
        cols = [wkt_column] + cols
        df = df[cols]
    
    print(f"  ✓ 转换完成")
    print(f"  ✓ 行数: {len(df)}")
    print(f"  ✓ 列数: {len(df.columns)}")
    
    # 3. 保存CSV
    print(f"\n[3/3] 保存CSV文件...")
    try:
        df.to_csv(output_csv, index=False, encoding='utf-8-sig')
        print(f"  ✓ 保存成功: {output_csv}")
    except Exception as e:
        print(f"  ✗ 保存失败: {e}")
        return None
    
    # 统计信息
    print(f"\n{'='*80}")
    print(f"转换统计")
    print(f"{'='*80}")
    print(f"总要素数: {len(df)}")
    print(f"输出列数: {len(df.columns)}")
    print(f"有效几何: {len(df[df[wkt_column] != ''])}")
    print(f"空几何: {len(df[df[wkt_column] == ''])}")
    
    # 几何类型统计
    print(f"\n几何类型分布:")
    geom_types = {}
    for wkt_str in df[wkt_column]:
        if wkt_str and wkt_str != '':
            geom_type = wkt_str.split('(')[0].strip()
            geom_types[geom_type] = geom_types.get(geom_type, 0) + 1
    
    for geom_type, count in sorted(geom_types.items(), key=lambda x: x[1], reverse=True):
        percentage = count / len(df) * 100
        print(f"  {geom_type}: {count} ({percentage:.1f}%)")
    
    print(f"{'='*80}")
    print(f"\n✓ JSON → CSV 转换完成！")
    
    return df


def csv_to_json(input_csv, output_json, wkt_column='wkt_geom', output_crs=None):
    """
    将CSV转换为JSON/GeoJSON，WKT字段转为geometry
    
    Args:
        input_csv: 输入CSV文件路径
        output_json: 输出JSON文件路径
        wkt_column: WKT列名
        output_crs: 输出坐标系（如 "EPSG:4490"）
    """
    print("="*80)
    print("CSV → JSON/GeoJSON 转换")
    print("="*80)
    print(f"输入: {input_csv}")
    print(f"输出: {output_json}")
    
    # 1. 读取CSV
    print(f"\n[1/3] 正在读取CSV文件...")
    try:
        # 尝试不同编码
        encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb18030']
        df = None
        for enc in encodings:
            try:
                df = pd.read_csv(input_csv, dtype=str, keep_default_na=False, encoding=enc)
                print(f"  ✓ 成功读取（编码: {enc}）")
                break
            except:
                continue
        
        if df is None:
            raise RuntimeError("无法读取CSV文件")
        
        print(f"  ✓ 行数: {len(df)}")
        print(f"  ✓ 列数: {len(df.columns)}")
        
    except Exception as e:
        print(f"  ✗ 读取失败: {e}")
        return None
    
    # 检查WKT列
    if wkt_column not in df.columns:
        print(f"  ✗ 找不到WKT列: {wkt_column}")
        print(f"  可用列: {df.columns.tolist()[:20]}...")
        return None
    
    # 2. 转换为GeoJSON
    print(f"\n[2/3] 转换为GeoJSON格式...")
    features = []
    parse_errors = 0
    
    for idx, row in df.iterrows():
        # 进度显示
        if (idx + 1) % 1000 == 0:
            print(f"  进度: {idx + 1}/{len(df)} ({(idx + 1) / len(df) * 100:.1f}%)")
        
        try:
            # 解析WKT
            wkt_str = row[wkt_column]
            geom = None
            
            if wkt_str and wkt_str.strip():
                try:
                    geom = wkt.loads(wkt_str)
                except Exception as e:
                    parse_errors += 1
                    geom = None
            
            # 构建properties（排除WKT列）
            properties = {}
            for col in df.columns:
                if col != wkt_column:
                    value = row[col]
                    # 尝试转换数值
                    try:
                        # 如果是数字字符串，转换为数值
                        if value and value.replace('.', '').replace('-', '').isdigit():
                            if '.' in value:
                                properties[col] = float(value)
                            else:
                                properties[col] = int(value)
                        else:
                            properties[col] = value if value else None
                    except:
                        properties[col] = value if value else None
            
            # 构建feature
            feature = {
                "type": "Feature",
                "properties": properties
            }
            
            # 添加geometry
            if geom:
                feature["geometry"] = mapping(geom)
            else:
                feature["geometry"] = None
            
            # 如果有feature_id列，将其提升到顶层
            if 'feature_id' in properties:
                feature['id'] = properties['feature_id']
            
            features.append(feature)
            
        except Exception as e:
            print(f"  ⚠ 处理第{idx}行时出错: {e}")
            continue
    
    print(f"  ✓ 转换完成")
    print(f"  ✓ 有效要素: {len(features)}")
    if parse_errors > 0:
        print(f"  ⚠ WKT解析失败: {parse_errors}")
    
    # 3. 保存JSON
    print(f"\n[3/3] 保存JSON文件...")
    
    # 构建GeoJSON
    geojson = {
        "type": "FeatureCollection",
        "features": features
    }
    
    # 添加CRS信息
    if output_crs:
        geojson["crs"] = {
            "type": "name",
            "properties": {
                "name": output_crs
            }
        }
    
    # 保存
    try:
        with open(output_json, 'w', encoding='utf-8') as f:
            json.dump(geojson, f, ensure_ascii=False, indent=2)
        print(f"  ✓ 保存成功: {output_json}")
    except Exception as e:
        print(f"  ✗ 保存失败: {e}")
        return None
    
    # 统计信息
    file_size = Path(output_json).stat().st_size / (1024 * 1024)
    
    print(f"\n{'='*80}")
    print(f"转换统计")
    print(f"{'='*80}")
    print(f"总要素数: {len(features)}")
    print(f"文件大小: {file_size:.2f} MB")
    print(f"坐标系: {output_crs or '未指定'}")
    print(f"{'='*80}")
    print(f"\n✓ CSV → JSON 转换完成！")
    
    return geojson


def main():
    """
    主函数 - 使用顶部配置区的设置
    """
    print("="*80)
    print("GeoJSON/JSON ↔ CSV 互转工具")
    print("="*80)
    print(f"转换模式: {CONVERT_MODE}")
    
    if CONVERT_MODE == 'json2csv':
        # JSON → CSV
        if not Path(INPUT_JSON).exists():
            print(f"\n✗ 错误: 找不到输入文件 {INPUT_JSON}")
            return
        
        result = json_to_csv(
            input_json=INPUT_JSON,
            output_csv=OUTPUT_CSV,
            wkt_column=WKT_COLUMN
        )
        
        if result is not None:
            # 显示预览
            print(f"\n数据预览 (前5行):")
            print(f"列: {result.columns.tolist()[:10]}...")
            preview_df = result.head()
            # 截断WKT列显示
            if WKT_COLUMN in preview_df.columns:
                preview_df_display = preview_df.copy()
                preview_df_display[WKT_COLUMN] = preview_df_display[WKT_COLUMN].str[:50] + '...'
                display_cols = [col for col in preview_df_display.columns[:10]]
                print(preview_df_display[display_cols])
        
    elif CONVERT_MODE == 'csv2json':
        # CSV → JSON
        if not Path(INPUT_CSV).exists():
            print(f"\n✗ 错误: 找不到输入文件 {INPUT_CSV}")
            return
        
        result = csv_to_json(
            input_csv=INPUT_CSV,
            output_json=OUTPUT_JSON,
            wkt_column=WKT_COLUMN,
            output_crs=OUTPUT_CRS
        )
        
        if result is not None:
            print(f"\n✓ 转换成功！共 {len(result['features'])} 个要素")
    
    else:
        print(f"\n✗ 错误: 不支持的转换模式 '{CONVERT_MODE}'")
        print(f"  支持的模式: 'json2csv' 或 'csv2json'")


def batch_convert():
    """
    批量转换示例（可选）
    """
    print("\n批量转换示例:")
    print("-" * 40)
    
    # 示例：批量转换多个JSON文件
    json_files = [
        "file1.json",
        "file2.json",
        "file3.json"
    ]
    
    for json_file in json_files:
        if Path(json_file).exists():
            csv_file = json_file.replace('.json', '.csv')
            print(f"\n转换: {json_file} → {csv_file}")
            json_to_csv(json_file, csv_file)


if __name__ == "__main__":
    main()

