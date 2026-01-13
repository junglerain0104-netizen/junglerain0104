#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WGS84 转 GCJ-02 坐标转换工具
用于解决管线数据与高德地图的偏移问题
"""

import math

# 常量定义
X_PI = 3.14159265358979324 * 3000.0 / 180.0
PI = 3.1415926535897932384626
A = 6378245.0  # 长半轴
EE = 0.00669342162296594323  # 偏心率平方


def out_of_china(lng, lat):
    """判断是否在中国境外"""
    return not (73.66 < lng < 135.05 and 3.86 < lat < 53.55)


def transform_lat(lng, lat):
    """纬度转换"""
    ret = -100.0 + 2.0 * lng + 3.0 * lat + 0.2 * lat * lat + \
          0.1 * lng * lat + 0.2 * math.sqrt(abs(lng))
    ret += (20.0 * math.sin(6.0 * lng * PI) + 20.0 *
            math.sin(2.0 * lng * PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lat * PI) + 40.0 *
            math.sin(lat / 3.0 * PI)) * 2.0 / 3.0
    ret += (160.0 * math.sin(lat / 12.0 * PI) + 320 *
            math.sin(lat * PI / 30.0)) * 2.0 / 3.0
    return ret


def transform_lng(lng, lat):
    """经度转换"""
    ret = 300.0 + lng + 2.0 * lat + 0.1 * lng * lng + \
          0.1 * lng * lat + 0.1 * math.sqrt(abs(lng))
    ret += (20.0 * math.sin(6.0 * lng * PI) + 20.0 *
            math.sin(2.0 * lng * PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lng * PI) + 40.0 *
            math.sin(lng / 3.0 * PI)) * 2.0 / 3.0
    ret += (150.0 * math.sin(lng / 12.0 * PI) + 300.0 *
            math.sin(lng / 30.0 * PI)) * 2.0 / 3.0
    return ret


def wgs84_to_gcj02(lng, lat):
    """
    WGS84 转 GCJ-02（火星坐标系）
    
    参数:
        lng: WGS84经度
        lat: WGS84纬度
    
    返回:
        (gcj_lng, gcj_lat): GCJ-02坐标
    """
    if out_of_china(lng, lat):
        return lng, lat
    
    dlat = transform_lat(lng - 105.0, lat - 35.0)
    dlng = transform_lng(lng - 105.0, lat - 35.0)
    radlat = lat / 180.0 * PI
    magic = math.sin(radlat)
    magic = 1 - EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A * (1 - EE)) / (magic * sqrtmagic) * PI)
    dlng = (dlng * 180.0) / (A / sqrtmagic * math.cos(radlat) * PI)
    mglat = lat + dlat
    mglng = lng + dlng
    return mglng, mglat


def convert_shapefile_wgs84_to_gcj02(input_shp, output_shp):
    """
    将Shapefile从WGS84转换为GCJ-02
    
    参数:
        input_shp: 输入Shapefile路径（WGS84）
        output_shp: 输出Shapefile路径（GCJ-02）
    """
    import geopandas as gpd
    from shapely.geometry import Point, LineString, Polygon, mapping
    from shapely.ops import transform
    import functools
    
    print(f"\n正在转换坐标系统...")
    print(f"  输入: {input_shp}")
    print(f"  输出: {output_shp}")
    
    # 读取数据
    gdf = gpd.read_file(input_shp, encoding='utf-8')
    print(f"  ✓ 读取 {len(gdf)} 个要素")
    
    # 确保是WGS84
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        print(f"  → 先转换为WGS84（当前: {gdf.crs}）")
        gdf = gdf.to_crs("EPSG:4326")
    
    # 定义转换函数
    def transform_coords(x, y, z=None):
        """转换单个坐标"""
        gcj_lng, gcj_lat = wgs84_to_gcj02(x, y)
        if z is not None:
            return gcj_lng, gcj_lat, z
        return gcj_lng, gcj_lat
    
    # 转换几何
    print("  → 正在转换坐标...")
    gdf['geometry'] = gdf['geometry'].apply(
        lambda geom: transform(transform_coords, geom)
    )
    
    # 保存（保持WGS84的CRS标记，因为没有GCJ-02的标准EPSG代码）
    gdf.crs = "EPSG:4326"  # 仍标记为WGS84，但实际是GCJ-02
    gdf.to_file(output_shp, encoding='utf-8')
    
    print(f"  ✓ 转换完成！")
    print(f"\n输出文件: {output_shp}")
    print("\n⚠️ 注意: 输出文件的坐标系标记仍为WGS84，")
    print("   但实际坐标已转换为GCJ-02（火星坐标系）")
    print("   该文件适用于高德地图、腾讯地图等使用GCJ-02的地图。")


if __name__ == '__main__':
    import sys
    from pathlib import Path
    
    print("="*60)
    print("🗺️ WGS84 → GCJ-02 坐标转换工具")
    print("="*60)
    
    # 示例用法
    if len(sys.argv) > 2:
        input_file = sys.argv[1]
        output_file = sys.argv[2]
    else:
        # 默认转换
        current_dir = Path(__file__).parent
        input_file = current_dir / "精准版_管线匹配道路结果.shp"
        output_file = current_dir / "精准版_管线匹配道路结果_GCJ02.shp"
        
        if not input_file.exists():
            print("\n❌ 错误: 找不到输入文件")
            print(f"   期望路径: {input_file}")
            print("\n用法:")
            print("  python 坐标转换工具.py <输入文件.shp> <输出文件.shp>")
            print("\n示例:")
            print('  python 坐标转换工具.py "管线数据.shp" "管线数据_GCJ02.shp"')
            sys.exit(1)
        
        print(f"\n使用默认文件:")
        print(f"  输入: {input_file.name}")
        print(f"  输出: {output_file.name}")
        print()
    
    # 执行转换
    try:
        convert_shapefile_wgs84_to_gcj02(str(input_file), str(output_file))
        
        print("\n" + "="*60)
        print("✅ 转换成功！")
        print("="*60)
        print("\n下一步:")
        print("  1. 在 pipeline_manager_server.py 中修改数据文件路径:")
        print(f'     PIPELINES_FILE = DATA_DIR / "{Path(output_file).name}"')
        print("  2. 重启服务器")
        print("  3. 刷新浏览器，管线应该与高德地图对齐了")
        
    except Exception as e:
        print(f"\n❌ 转换失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


