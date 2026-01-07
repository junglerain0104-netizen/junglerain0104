#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
通用地理空间数据格式转换工具
支持格式：CSV, Excel, GeoJSON, JSON, Shapefile, GeoPackage, KML, Parquet, GML 等
"""

# ==================== 配置区（在这里修改） ====================

# 输入文件（支持的格式：csv, xlsx, xls, json, geojson, shp, gpkg, kml, parquet, gml, sqlite）
INPUT_FILE = "曲靖燃气管线合并后251227-with_id.json"

# 输出文件（根据扩展名自动识别格式）
OUTPUT_FILE = "output.csv"

# WKT几何列名（用于CSV/Excel等表格格式）
WKT_COLUMN = "wkt_geom"

# 输出坐标系（可选，如 "EPSG:4490" 为CGCS2000）
OUTPUT_CRS = "EPSG:4490"

# Excel特定配置
EXCEL_SHEET_NAME = "Sheet1"  # Excel工作表名称

# Shapefile编码（用于中文字段名）
SHP_ENCODING = "utf-8"

# ==================== 配置结束 ====================


import json
import pandas as pd
import geopandas as gpd
from shapely import wkt
from shapely.geometry import shape, mapping
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


# 支持的格式定义
SUPPORTED_FORMATS = {
    # 表格格式（需要WKT列）
    'table': {
        'csv': {'ext': ['.csv'], 'name': 'CSV'},
        'excel': {'ext': ['.xlsx', '.xls'], 'name': 'Excel'},
    },
    # 地理空间格式（原生支持geometry）
    'geo': {
        'geojson': {'ext': ['.geojson', '.json'], 'name': 'GeoJSON/JSON'},
        'shapefile': {'ext': ['.shp'], 'name': 'Shapefile'},
        'geopackage': {'ext': ['.gpkg'], 'name': 'GeoPackage'},
        'kml': {'ext': ['.kml'], 'name': 'KML'},
        'parquet': {'ext': ['.parquet', '.pq'], 'name': 'GeoParquet'},
        'gml': {'ext': ['.gml'], 'name': 'GML'},
        'spatialite': {'ext': ['.sqlite', '.db'], 'name': 'SpatiaLite'},
    }
}


def detect_format(filepath):
    """
    根据文件扩展名检测格式
    
    Returns:
        tuple: (format_type, format_name) 例如 ('table', 'csv') 或 ('geo', 'geojson')
    """
    ext = Path(filepath).suffix.lower()
    
    # 检查表格格式
    for fmt_name, fmt_info in SUPPORTED_FORMATS['table'].items():
        if ext in fmt_info['ext']:
            return 'table', fmt_name
    
    # 检查地理空间格式
    for fmt_name, fmt_info in SUPPORTED_FORMATS['geo'].items():
        if ext in fmt_info['ext']:
            return 'geo', fmt_name
    
    return None, None


def read_file(filepath, wkt_column='wkt_geom'):
    """
    通用文件读取函数，自动识别格式并返回GeoDataFrame
    
    Args:
        filepath: 输入文件路径
        wkt_column: WKT列名（用于表格格式）
    
    Returns:
        GeoDataFrame
    """
    filepath = Path(filepath)
    format_type, format_name = detect_format(filepath)
    
    if not format_type:
        raise ValueError(f"不支持的文件格式: {filepath.suffix}")
    
    print(f"[读取] {SUPPORTED_FORMATS[format_type][format_name]['name']} 格式: {filepath.name}")
    
    try:
        if format_type == 'table':
            return _read_table_format(filepath, format_name, wkt_column)
        else:
            return _read_geo_format(filepath, format_name)
    except Exception as e:
        print(f"✗ 读取失败: {e}")
        raise


def _read_table_format(filepath, format_name, wkt_column):
    """读取表格格式（CSV/Excel）"""
    # 读取为DataFrame
    if format_name == 'csv':
        # 尝试多种编码
        encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb18030']
        df = None
        for enc in encodings:
            try:
                df = pd.read_csv(filepath, dtype=str, keep_default_na=False, encoding=enc)
                print(f"  编码: {enc}")
                break
            except:
                continue
        if df is None:
            raise RuntimeError("无法读取CSV文件（尝试了多种编码）")
    
    elif format_name == 'excel':
        try:
            df = pd.read_excel(filepath, sheet_name=EXCEL_SHEET_NAME, dtype=str, keep_default_na=False)
        except:
            # 如果指定的sheet不存在，读取第一个sheet
            df = pd.read_excel(filepath, sheet_name=0, dtype=str, keep_default_na=False)
            print(f"  ⚠ 工作表 '{EXCEL_SHEET_NAME}' 不存在，已读取第一个工作表")
    
    print(f"  行数: {len(df)}, 列数: {len(df.columns)}")
    
    # 检查WKT列
    if wkt_column not in df.columns:
        print(f"  ⚠ 找不到几何列 '{wkt_column}'，将作为纯表格数据处理")
        return gpd.GeoDataFrame(df)
    
    # 转换WKT为geometry
    print(f"  正在解析几何列 '{wkt_column}'...")
    geometries = []
    parse_errors = 0
    
    for idx, row in df.iterrows():
        if (idx + 1) % 5000 == 0:
            print(f"    进度: {idx + 1}/{len(df)} ({(idx + 1) / len(df) * 100:.1f}%)")
        
        wkt_str = row[wkt_column]
        try:
            if wkt_str and str(wkt_str).strip():
                geom = wkt.loads(str(wkt_str))
            else:
                geom = None
        except:
            geom = None
            parse_errors += 1
        
        geometries.append(geom)
    
    # 移除WKT列
    df_clean = df.drop(columns=[wkt_column])
    
    # 创建GeoDataFrame
    gdf = gpd.GeoDataFrame(df_clean, geometry=geometries)
    
    print(f"  ✓ 成功读取 {len(gdf)} 行")
    print(f"  有效几何: {gdf.geometry.notna().sum()}")
    if parse_errors > 0:
        print(f"  ⚠ 几何解析失败: {parse_errors}")
    
    return gdf


def _read_geo_format(filepath, format_name):
    """读取地理空间格式"""
    if format_name == 'geojson':
        # 特殊处理JSON，因为可能是FeatureCollection或features数组
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 判断JSON结构
        if isinstance(data, dict) and 'features' in data:
            # 标准GeoJSON FeatureCollection
            gdf = gpd.read_file(filepath)
        elif isinstance(data, list):
            # features数组，需要包装
            geojson = {
                "type": "FeatureCollection",
                "features": data
            }
            # 临时写入文件
            temp_file = filepath.with_suffix('.temp.geojson')
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(geojson, f)
            gdf = gpd.read_file(temp_file)
            temp_file.unlink()  # 删除临时文件
        else:
            raise ValueError("不支持的JSON格式（需要FeatureCollection或features数组）")
    
    elif format_name == 'shapefile':
        gdf = gpd.read_file(filepath, encoding=SHP_ENCODING)
    
    elif format_name == 'kml':
        # KML需要特殊处理
        try:
            import fiona
            fiona.drvsupport.supported_drivers['KML'] = 'rw'
        except:
            pass
        gdf = gpd.read_file(filepath, driver='KML')
    
    else:
        # 其他格式直接用geopandas读取
        gdf = gpd.read_file(filepath)
    
    print(f"  ✓ 成功读取 {len(gdf)} 个要素")
    print(f"  几何类型: {gdf.geometry.geom_type.value_counts().to_dict()}")
    
    if gdf.crs:
        print(f"  坐标系: {gdf.crs}")
    
    return gdf


def write_file(gdf, filepath, wkt_column='wkt_geom', output_crs=None):
    """
    通用文件写入函数，自动识别格式
    
    Args:
        gdf: GeoDataFrame
        filepath: 输出文件路径
        wkt_column: WKT列名（用于表格格式）
        output_crs: 输出坐标系
    """
    filepath = Path(filepath)
    format_type, format_name = detect_format(filepath)
    
    if not format_type:
        raise ValueError(f"不支持的文件格式: {filepath.suffix}")
    
    print(f"\n[写入] {SUPPORTED_FORMATS[format_type][format_name]['name']} 格式: {filepath.name}")
    
    # 坐标转换
    if output_crs and gdf.crs and str(gdf.crs) != output_crs:
        print(f"  坐标转换: {gdf.crs} → {output_crs}")
        gdf = gdf.to_crs(output_crs)
    elif output_crs and not gdf.crs:
        gdf.crs = output_crs
        print(f"  设置坐标系: {output_crs}")
    
    try:
        if format_type == 'table':
            _write_table_format(gdf, filepath, format_name, wkt_column)
        else:
            _write_geo_format(gdf, filepath, format_name)
        
        print(f"  ✓ 写入成功: {filepath}")
        
        # 文件大小
        file_size = filepath.stat().st_size
        if file_size > 1024 * 1024:
            print(f"  文件大小: {file_size / (1024 * 1024):.2f} MB")
        else:
            print(f"  文件大小: {file_size / 1024:.2f} KB")
        
    except Exception as e:
        print(f"  ✗ 写入失败: {e}")
        raise


def _write_table_format(gdf, filepath, format_name, wkt_column):
    """写入表格格式（CSV/Excel）"""
    # 转换geometry为WKT
    df = pd.DataFrame(gdf.drop(columns='geometry'))
    
    if 'geometry' in gdf.columns and gdf.geometry is not None:
        print(f"  正在转换几何为WKT...")
        wkt_values = []
        for geom in gdf.geometry:
            if geom is not None:
                wkt_values.append(geom.wkt)
            else:
                wkt_values.append("")
        df.insert(0, wkt_column, wkt_values)
    
    # 写入文件
    if format_name == 'csv':
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
    
    elif format_name == 'excel':
        df.to_excel(filepath, sheet_name=EXCEL_SHEET_NAME, index=False, engine='openpyxl')
    
    print(f"  行数: {len(df)}, 列数: {len(df.columns)}")


def _write_geo_format(gdf, filepath, format_name):
    """写入地理空间格式"""
    if format_name == 'geojson':
        # 特殊处理GeoJSON以保持格式
        gdf.to_file(filepath, driver='GeoJSON', encoding='utf-8')
    
    elif format_name == 'shapefile':
        # Shapefile字段名长度限制
        # 检查字段名长度
        long_cols = [col for col in gdf.columns if col != 'geometry' and len(col) > 10]
        if long_cols:
            print(f"  ⚠ 以下字段名超过10字符，将被截断: {long_cols}")
        
        gdf.to_file(filepath, encoding=SHP_ENCODING)
    
    elif format_name == 'kml':
        # KML格式
        try:
            import fiona
            fiona.drvsupport.supported_drivers['KML'] = 'rw'
        except:
            pass
        gdf.to_file(filepath, driver='KML')
    
    elif format_name == 'geopackage':
        gdf.to_file(filepath, driver='GPKG')
    
    elif format_name == 'parquet':
        gdf.to_parquet(filepath)
    
    elif format_name == 'gml':
        gdf.to_file(filepath, driver='GML')
    
    elif format_name == 'spatialite':
        gdf.to_file(filepath, driver='SQLite')
    
    else:
        # 默认方法
        gdf.to_file(filepath)
    
    print(f"  要素数: {len(gdf)}")


def show_statistics(gdf):
    """显示数据统计信息"""
    print("\n" + "="*80)
    print("数据统计")
    print("="*80)
    
    print(f"总要素数: {len(gdf)}")
    print(f"字段数: {len(gdf.columns) - 1}")  # 减去geometry列
    
    # 几何统计
    if 'geometry' in gdf.columns and gdf.geometry is not None:
        valid_geom = gdf.geometry.notna().sum()
        print(f"有效几何: {valid_geom} ({valid_geom/len(gdf)*100:.1f}%)")
        print(f"空几何: {len(gdf) - valid_geom}")
        
        # 几何类型分布
        if valid_geom > 0:
            print("\n几何类型分布:")
            geom_types = gdf[gdf.geometry.notna()].geometry.geom_type.value_counts()
            for geom_type, count in geom_types.items():
                percentage = count / valid_geom * 100
                print(f"  {geom_type}: {count} ({percentage:.1f}%)")
    
    # 坐标系
    if gdf.crs:
        print(f"\n坐标系: {gdf.crs}")
    
    # 边界范围
    if 'geometry' in gdf.columns and gdf.geometry is not None and gdf.geometry.notna().any():
        bounds = gdf.total_bounds
        print(f"\n边界范围:")
        print(f"  X: [{bounds[0]:.6f}, {bounds[2]:.6f}]")
        print(f"  Y: [{bounds[1]:.6f}, {bounds[3]:.6f}]")
    
    # 字段预览
    print(f"\n字段列表:")
    for col in gdf.columns:
        if col != 'geometry':
            dtype = gdf[col].dtype
            null_count = gdf[col].isna().sum()
            print(f"  {col} ({dtype}) - 空值: {null_count}")
    
    print("="*80)


def show_supported_formats():
    """显示支持的格式列表"""
    print("\n" + "="*80)
    print("支持的文件格式")
    print("="*80)
    
    print("\n表格格式（需要WKT几何列）:")
    for fmt_name, fmt_info in SUPPORTED_FORMATS['table'].items():
        exts = ', '.join(fmt_info['ext'])
        print(f"  • {fmt_info['name']:20s} {exts}")
    
    print("\n地理空间格式（原生支持几何）:")
    for fmt_name, fmt_info in SUPPORTED_FORMATS['geo'].items():
        exts = ', '.join(fmt_info['ext'])
        print(f"  • {fmt_info['name']:20s} {exts}")
    
    print("\n" + "="*80)


def main():
    """主函数"""
    print("="*80)
    print("通用地理空间数据格式转换工具")
    print("="*80)
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 检查输入文件
    input_path = Path(INPUT_FILE)
    if not input_path.exists():
        print(f"\n✗ 错误: 找不到输入文件 {INPUT_FILE}")
        show_supported_formats()
        return
    
    output_path = Path(OUTPUT_FILE)
    
    # 显示转换信息
    in_type, in_fmt = detect_format(input_path)
    out_type, out_fmt = detect_format(output_path)
    
    if not in_type or not out_type:
        print(f"\n✗ 错误: 不支持的文件格式")
        show_supported_formats()
        return
    
    print(f"\n转换:")
    print(f"  输入: {SUPPORTED_FORMATS[in_type][in_fmt]['name']} ({input_path.name})")
    print(f"  输出: {SUPPORTED_FORMATS[out_type][out_fmt]['name']} ({output_path.name})")
    
    try:
        # 读取
        print("\n" + "-"*80)
        gdf = read_file(input_path, wkt_column=WKT_COLUMN)
        
        # 统计
        show_statistics(gdf)
        
        # 写入
        print("\n" + "-"*80)
        write_file(gdf, output_path, wkt_column=WKT_COLUMN, output_crs=OUTPUT_CRS)
        
        print("\n" + "="*80)
        print("✓ 转换完成！")
        print("="*80)
        
    except Exception as e:
        print(f"\n✗ 转换失败: {e}")
        import traceback
        traceback.print_exc()


def batch_convert_example():
    """批量转换示例"""
    print("\n批量转换示例:")
    print("-" * 80)
    
    # 将一个文件转换为多种格式
    input_file = "data.geojson"
    output_formats = [
        "output.csv",
        "output.xlsx",
        "output.shp",
        "output.gpkg",
        "output.parquet"
    ]
    
    if Path(input_file).exists():
        gdf = read_file(input_file)
        
        for output_file in output_formats:
            try:
                write_file(gdf, output_file, wkt_column=WKT_COLUMN, output_crs=OUTPUT_CRS)
            except Exception as e:
                print(f"✗ 转换 {output_file} 失败: {e}")


if __name__ == "__main__":
    # 显示支持的格式
    show_supported_formats()
    
    # 执行转换
    main()
    
    # 如果需要批量转换，取消下面的注释
    # batch_convert_example()

