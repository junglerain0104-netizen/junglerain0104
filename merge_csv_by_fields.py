#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
根据指定字段合并带有WKT几何的CSV文件
将多行数据合并成一行，几何合并为MultiLineString
"""

# ==================== 配置区（在这里修改） ====================

# 输入CSV文件（带有wkt_geom列）
INPUT_CSV = "曲靖燃气管线_已匹配交叉口_wkt.csv"

# 输出CSV文件
OUTPUT_CSV = "曲靖燃气管线_合并结果.csv"

# 合并字段（根据这些字段的值进行分组合并，只有这四个字段值完全相同才合并）
MERGE_FIELDS = ["original_feature_id", "start_point_name", "end_point_name", "pipeline_name"]

# WKT几何列名
WKT_COLUMN = "wkt_geom"

# 输入数据的坐标系（CGCS2000地理坐标系）
INPUT_CRS = "EPSG:4490"

# 用于计算长度的投影坐标系（云南曲靖地区）
PROJECTED_CRS = "EPSG:4527"  # CGCS2000 / 3-degree Gauss-Kruger CM 102E

# ==================== 配置结束 ====================


import pandas as pd
import geopandas as gpd
from shapely import wkt
from shapely.ops import linemerge
from shapely.geometry import MultiLineString, LineString, GeometryCollection
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


def load_csv(csv_path):
    """
    加载CSV文件，尝试多种编码
    """
    encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb18030', 'ansi']
    
    for enc in encodings:
        try:
            df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding=enc)
            print(f"  ✓ 成功读取CSV（编码: {enc}）")
            return df
        except (UnicodeDecodeError, Exception) as e:
            continue
    
    raise RuntimeError(f"无法读取CSV文件 {csv_path}")


def parse_wkt(wkt_str):
    """
    解析WKT字符串为Shapely几何对象
    """
    if not wkt_str or pd.isna(wkt_str) or str(wkt_str).strip() == '':
        return None
    
    try:
        # 清理WKT字符串
        wkt_str = str(wkt_str).strip()
        
        # 处理可能的引号
        if wkt_str.startswith('"') and wkt_str.endswith('"'):
            wkt_str = wkt_str[1:-1]
        
        geom = wkt.loads(wkt_str)
        return geom
    except Exception as e:
        return None


def merge_geometries(geom_list):
    """
    合并一组几何对象为MultiLineString
    """
    # 过滤掉None
    valid_geoms = [g for g in geom_list if g is not None and not g.is_empty]
    
    if not valid_geoms:
        return None
    
    if len(valid_geoms) == 1:
        # 如果只有一个几何对象
        geom = valid_geoms[0]
        if geom.geom_type == 'LineString':
            return geom
        elif geom.geom_type == 'MultiLineString':
            return geom
        else:
            return geom
    
    # 展开所有几何为LineString列表
    all_lines = []
    for geom in valid_geoms:
        if geom.geom_type == 'LineString':
            all_lines.append(geom)
        elif geom.geom_type == 'MultiLineString':
            all_lines.extend(list(geom.geoms))
        elif geom.geom_type == 'GeometryCollection':
            for g in geom.geoms:
                if g.geom_type == 'LineString':
                    all_lines.append(g)
                elif g.geom_type == 'MultiLineString':
                    all_lines.extend(list(g.geoms))
    
    if not all_lines:
        return None
    
    # 尝试使用linemerge合并相连的线段
    try:
        merged = linemerge(all_lines)
        
        # 如果结果是GeometryCollection，转换为MultiLineString
        if merged.geom_type == 'GeometryCollection':
            lines = []
            for g in merged.geoms:
                if g.geom_type == 'LineString':
                    lines.append(g)
                elif g.geom_type == 'MultiLineString':
                    lines.extend(list(g.geoms))
            if lines:
                merged = MultiLineString(lines) if len(lines) > 1 else lines[0]
        
        return merged
        
    except Exception as e:
        # 如果linemerge失败，直接创建MultiLineString
        return MultiLineString(all_lines) if len(all_lines) > 1 else all_lines[0]


def calculate_length_meters(geometry, input_crs, projected_crs):
    """
    计算几何对象的长度（米）
    """
    if geometry is None or geometry.is_empty:
        return 0.0
    
    # 只有线类型才计算长度
    if geometry.geom_type not in ['LineString', 'MultiLineString', 'LinearRing']:
        return 0.0
    
    try:
        # 创建临时GeoDataFrame用于投影转换
        temp_gdf = gpd.GeoDataFrame(geometry=[geometry], crs=input_crs)
        
        # 转换到投影坐标系计算长度（单位：米）
        temp_gdf_projected = temp_gdf.to_crs(projected_crs)
        length = temp_gdf_projected.geometry.iloc[0].length
        
        return round(length, 2)
        
    except Exception as e:
        print(f"    ⚠ 计算长度时出错: {e}")
        return 0.0


def aggregate_attributes(group_df, merge_fields, wkt_column):
    """
    聚合属性字段
    """
    result = {}
    
    # 遍历所有列
    for col in group_df.columns:
        # 跳过WKT列（单独处理）
        if col == wkt_column:
            continue
        
        # 如果是合并字段，直接取第一个值
        if col in merge_fields:
            result[col] = group_df[col].iloc[0]
        else:
            # 其他字段：尝试不同的聚合策略
            values = group_df[col].dropna()
            unique_values = values.unique()
            
            if len(unique_values) == 0:
                result[col] = ""
            elif len(unique_values) == 1:
                result[col] = unique_values[0]
            else:
                # 值不同，尝试判断类型
                try:
                    # 尝试转换为数值并求和
                    numeric_values = pd.to_numeric(group_df[col], errors='coerce')
                    if not numeric_values.isna().all():
                        result[col] = round(numeric_values.sum(), 2)
                    else:
                        # 字符串型：取第一个值（避免过长）
                        result[col] = unique_values[0]
                except:
                    result[col] = unique_values[0]
    
    return result


def merge_csv_by_fields(input_csv, output_csv, merge_fields, wkt_column,
                        input_crs, projected_crs):
    """
    根据指定字段合并CSV数据
    """
    print("="*80)
    print("CSV数据合并工具 (带WKT几何)")
    print("="*80)
    print(f"输入文件: {input_csv}")
    print(f"输出文件: {output_csv}")
    print(f"合并字段: {merge_fields}")
    print(f"坐标系: {input_crs} → {projected_crs}")
    
    # 1. 读取CSV
    print(f"\n[1/5] 正在读取CSV文件...")
    try:
        df = load_csv(input_csv)
        print(f"  ✓ 成功读取 {len(df)} 行数据")
        print(f"  ✓ 列数: {len(df.columns)}")
    except Exception as e:
        print(f"  ✗ 读取失败: {e}")
        return None
    
    # 检查必需的列
    missing_cols = []
    for col in merge_fields:
        if col not in df.columns:
            missing_cols.append(col)
    if wkt_column not in df.columns:
        missing_cols.append(wkt_column)
    
    if missing_cols:
        print(f"  ✗ 缺少必需的列: {missing_cols}")
        print(f"  可用列: {df.columns.tolist()[:20]}...")
        return None
    
    # 2. 解析WKT
    print(f"\n[2/5] 解析WKT几何数据...")
    geometries = []
    parse_errors = 0
    for idx, wkt_str in enumerate(df[wkt_column]):
        geom = parse_wkt(wkt_str)
        if geom is None:
            parse_errors += 1
        geometries.append(geom)
    
    df['_parsed_geom'] = geometries
    print(f"  ✓ 解析完成")
    print(f"  ✓ 有效几何: {len(df) - parse_errors}")
    if parse_errors > 0:
        print(f"  ⚠ 解析失败: {parse_errors}")
    
    # 3. 分组合并
    print(f"\n[3/5] 按字段分组合并...")
    start_time = datetime.now()
    
    # 按指定字段分组
    grouped = df.groupby(merge_fields)
    
    print(f"  原始行数: {len(df)}")
    print(f"  分组数量: {len(grouped)}")
    print(f"  预计合并率: {(1 - len(grouped) / len(df)) * 100:.1f}%")
    
    # 存储合并结果
    merged_rows = []
    total_groups = len(grouped)
    
    for idx, (group_keys, group_df) in enumerate(grouped):
        # 进度显示
        if (idx + 1) % 100 == 0:
            print(f"  进度: {idx + 1}/{total_groups} ({(idx + 1) / total_groups * 100:.1f}%)")
        
        # 合并几何
        geom_list = group_df['_parsed_geom'].tolist()
        merged_geom = merge_geometries(geom_list)
        
        # 聚合属性
        attrs = aggregate_attributes(group_df, merge_fields, wkt_column)
        
        # 添加合并后的WKT
        if merged_geom is not None:
            attrs[wkt_column] = merged_geom.wkt
        else:
            attrs[wkt_column] = ""
        
        # 记录合并数量
        attrs['_merged_count'] = len(group_df)
        
        # 存储几何对象（用于后续计算长度）
        attrs['_merged_geom'] = merged_geom
        
        merged_rows.append(attrs)
    
    elapsed = (datetime.now() - start_time).total_seconds()
    print(f"  ✓ 合并完成！耗时: {elapsed:.2f}秒")
    print(f"  ✓ 合并后行数: {len(merged_rows)}")
    
    # 4. 计算长度
    print(f"\n[4/5] 计算合并后的几何长度...")
    start_time = datetime.now()
    
    for idx, row in enumerate(merged_rows):
        geom = row.pop('_merged_geom', None)
        length = calculate_length_meters(geom, input_crs, projected_crs)
        row['length'] = length
        
        # 进度显示
        if (idx + 1) % 100 == 0:
            print(f"  进度: {idx + 1}/{len(merged_rows)} ({(idx + 1) / len(merged_rows) * 100:.1f}%)")
    
    elapsed = (datetime.now() - start_time).total_seconds()
    
    # 统计
    lengths = [row['length'] for row in merged_rows]
    total_length = sum(lengths)
    avg_length = total_length / len(lengths) if lengths else 0
    
    print(f"  ✓ 长度计算完成！耗时: {elapsed:.2f}秒")
    print(f"  ✓ 总长度: {total_length:.2f} 米 ({total_length/1000:.2f} 公里)")
    print(f"  ✓ 平均长度: {avg_length:.2f} 米")
    print(f"  ✓ 最大长度: {max(lengths):.2f} 米")
    print(f"  ✓ 最小长度: {min(lengths):.2f} 米")
    
    # 5. 保存结果
    print(f"\n[5/5] 保存结果...")
    
    # 创建结果DataFrame
    result_df = pd.DataFrame(merged_rows)
    
    # 调整列顺序：wkt_geom放第一列，length放最后
    cols = result_df.columns.tolist()
    
    # 把wkt_column移到第一位
    if wkt_column in cols:
        cols.remove(wkt_column)
        cols = [wkt_column] + cols
    
    # 把length移到最后几位
    if 'length' in cols:
        cols.remove('length')
        cols.append('length')
    
    if '_merged_count' in cols:
        cols.remove('_merged_count')
        cols.append('_merged_count')
    
    result_df = result_df[cols]
    
    # 保存CSV
    try:
        result_df.to_csv(output_csv, index=False, encoding='utf-8-sig')
        print(f"  ✓ 保存成功: {output_csv}")
    except Exception as e:
        print(f"  ✗ 保存失败: {e}")
        return None
    
    # 输出统计信息
    print(f"\n{'='*80}")
    print(f"合并统计信息")
    print(f"{'='*80}")
    print(f"原始行数: {len(df)}")
    print(f"合并后行数: {len(result_df)}")
    print(f"减少行数: {len(df) - len(result_df)}")
    print(f"合并率: {(1 - len(result_df) / len(df)) * 100:.1f}%")
    
    merge_counts = result_df['_merged_count']
    print(f"\n每个合并组的行数统计:")
    print(f"  平均: {merge_counts.mean():.2f} 行")
    print(f"  最大: {merge_counts.max()} 行")
    print(f"  最小: {merge_counts.min()} 行")
    
    print(f"\n长度统计 (单位: 米):")
    print(f"  总长度: {result_df['length'].sum():.2f} 米 ({result_df['length'].sum()/1000:.2f} 公里)")
    print(f"  平均: {result_df['length'].mean():.2f} 米")
    print(f"  最大: {result_df['length'].max():.2f} 米")
    print(f"  最小: {result_df['length'].min():.2f} 米")
    
    print(f"\n合并分布 (前10个):")
    count_dist = merge_counts.value_counts().sort_index()
    for i, (count, num) in enumerate(count_dist.items()):
        if i >= 10:
            print(f"  ... 等共 {len(count_dist)} 种分布")
            break
        percentage = num / len(result_df) * 100
        print(f"  {count:3d}行合并: {num:5d} 组 ({percentage:5.1f}%)")
    
    print(f"\n输出字段数: {len(result_df.columns)} 列")
    print(f"{'='*80}")
    
    print(f"\n✓ 全部完成！")
    print(f"  输出文件: {output_csv}")
    
    # 显示前几行预览
    print(f"\n数据预览 (前5条):")
    preview_cols = [wkt_column[:20]+'...'] + merge_fields + ['length', '_merged_count']
    preview_df = result_df.head()
    # 截断WKT列显示
    preview_df_display = preview_df.copy()
    preview_df_display[wkt_column] = preview_df_display[wkt_column].str[:50] + '...'
    print(preview_df_display[[wkt_column] + merge_fields + ['length', '_merged_count']])
    
    return result_df


def main():
    """
    主函数 - 使用顶部配置区的设置
    """
    # 检查输入文件
    if not Path(INPUT_CSV).exists():
        print(f"✗ 错误: 找不到输入文件 {INPUT_CSV}")
        return
    
    # 执行合并
    try:
        result = merge_csv_by_fields(
            input_csv=INPUT_CSV,
            output_csv=OUTPUT_CSV,
            merge_fields=MERGE_FIELDS,
            wkt_column=WKT_COLUMN,
            input_crs=INPUT_CRS,
            projected_crs=PROJECTED_CRS
        )
        
        if result is not None:
            print(f"\n✓ 合并成功完成！")
        else:
            print(f"\n✗ 合并过程出现错误")
            
    except Exception as e:
        print(f"\n✗ 错误: {e}")
        import traceback
        print(traceback.format_exc())


if __name__ == "__main__":
    main()

