#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
根据省级区划范围划分道路数据
输入: 全国道路SHP文件 + 省级区划JSON文件夹
输出: 按省划分的道路数据(SHP + JSON格式)
"""

import geopandas as gpd
import json
from pathlib import Path
from typing import List, Tuple
import warnings
warnings.filterwarnings('ignore')


# ==================== 配置区域 ====================
# 输入文件
INPUT_ROAD_SHP = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\output_roads_by_province\云南省道路信息\云南省道路信息.shp"  # 道路SHP文件路径

# 输入文件夹 - 包含省级区划JSON文件
INPUT_PROVINCE_FOLDER = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\市\云南省 (1)_split_output"  # 省级区划JSON文件夹路径

# 输出基础目录
OUTPUT_BASE_DIR = "output_roads_by_YunNan_province"

# ==================== 配置结束 ====================


def load_road_data(road_shp_path: str) -> gpd.GeoDataFrame:
    """
    加载道路SHP文件
    
    Args:
        road_shp_path: 道路SHP文件路径
        
    Returns:
        GeoDataFrame: 道路数据
    """
    print(f"\n正在加载道路数据: {road_shp_path}")
    
    try:
        roads_gdf = gpd.read_file(road_shp_path, encoding='utf-8')
    except:
        try:
            roads_gdf = gpd.read_file(road_shp_path, encoding='gbk')
        except:
            roads_gdf = gpd.read_file(road_shp_path)
    
    print(f"  ✓ 加载成功")
    print(f"  - 道路数量: {len(roads_gdf):,}")
    print(f"  - 坐标系: {roads_gdf.crs}")
    print(f"  - 几何类型: {roads_gdf.geometry.type.unique()}")
    
    return roads_gdf


def find_province_json_files(province_folder: str) -> List[Path]:
    """
    查找省级区划JSON文件
    
    Args:
        province_folder: 省级区划文件夹路径
        
    Returns:
        List[Path]: JSON文件路径列表
    """
    print(f"\n正在扫描省级区划文件夹: {province_folder}")
    
    folder_path = Path(province_folder)
    if not folder_path.exists():
        raise FileNotFoundError(f"文件夹不存在: {province_folder}")
    
    json_files = list(folder_path.glob("*.json"))
    
    print(f"  ✓ 找到 {len(json_files)} 个JSON文件")
    for json_file in json_files:
        print(f"    - {json_file.name}")
    
    return json_files


def load_province_boundary(json_path: Path) -> Tuple[str, gpd.GeoDataFrame]:
    """
    加载省级区划边界
    
    Args:
        json_path: JSON文件路径
        
    Returns:
        Tuple[str, GeoDataFrame]: (省份名称, 区划边界)
    """
    province_name = json_path.stem  # 不带扩展名的文件名
    
    print(f"\n  处理省份: {province_name}")
    
    try:
        # 尝试直接读取为GeoDataFrame
        province_gdf = gpd.read_file(json_path)
    except:
        # 如果失败，手动加载JSON并转换
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        province_gdf = gpd.GeoDataFrame.from_features(data['features'] if 'features' in data else [data])
    
    print(f"    - 区划要素数量: {len(province_gdf)}")
    print(f"    - 坐标系: {province_gdf.crs}")
    
    return province_name, province_gdf


def clip_roads_by_province(roads_gdf: gpd.GeoDataFrame, 
                           province_gdf: gpd.GeoDataFrame,
                           province_name: str) -> gpd.GeoDataFrame:
    """
    根据省级区划裁剪道路数据
    
    Args:
        roads_gdf: 道路数据
        province_gdf: 省级区划数据
        province_name: 省份名称
        
    Returns:
        GeoDataFrame: 裁剪后的道路数据
    """
    print(f"    正在裁剪道路数据...")
    
    # 确保坐标系一致
    if roads_gdf.crs != province_gdf.crs:
        print(f"    - 转换坐标系: {province_gdf.crs} -> {roads_gdf.crs}")
        province_gdf = province_gdf.to_crs(roads_gdf.crs)
    
    # 合并省级区划边界（如果有多个要素）
    if len(province_gdf) > 1:
        print(f"    - 合并 {len(province_gdf)} 个区划要素")
        province_boundary = province_gdf.unary_union
    else:
        province_boundary = province_gdf.geometry.iloc[0]
    
    # 空间相交筛选
    print(f"    - 执行空间相交筛选...")
    clipped_roads = roads_gdf[roads_gdf.intersects(province_boundary)].copy()
    
    # 精确裁剪（可选，如果需要切断跨省道路）
    # clipped_roads['geometry'] = clipped_roads.intersection(province_boundary)
    
    print(f"    ✓ 裁剪完成: {len(clipped_roads):,} 条道路")
    
    return clipped_roads


def save_output(roads_gdf: gpd.GeoDataFrame, 
                province_name: str, 
                output_base_dir: str):
    """
    保存输出文件（SHP + JSON格式）
    
    Args:
        roads_gdf: 道路数据
        province_name: 省份名称
        output_base_dir: 输出基础目录
    """
    # 创建输出文件夹
    output_folder = Path(output_base_dir) / f"{province_name}道路信息"
    output_folder.mkdir(parents=True, exist_ok=True)
    
    print(f"    正在保存输出文件...")
    
    # 保存为 SHP
    shp_path = output_folder / f"{province_name}道路信息.shp"
    roads_gdf.to_file(shp_path, encoding='utf-8')
    print(f"      ✓ SHP: {shp_path}")
    
    # 保存为 GeoJSON
    json_path = output_folder / f"{province_name}道路信息.json"
    roads_gdf.to_file(json_path, driver='GeoJSON', encoding='utf-8')
    print(f"      ✓ JSON: {json_path}")
    
    print(f"    ✓ 输出完成: {output_folder}")


def main():
    """主函数"""
    print("=" * 80)
    print("全国道路数据按省级区划划分工具")
    print("=" * 80)
    
    # 检查输入文件
    if not Path(INPUT_ROAD_SHP).exists():
        print(f"\n错误: 道路SHP文件不存在: {INPUT_ROAD_SHP}")
        print("请修改脚本顶部的 INPUT_ROAD_SHP 配置")
        return
    
    if not Path(INPUT_PROVINCE_FOLDER).exists():
        print(f"\n错误: 省级区划文件夹不存在: {INPUT_PROVINCE_FOLDER}")
        print("请修改脚本顶部的 INPUT_PROVINCE_FOLDER 配置")
        return
    
    try:
        # 1. 加载道路数据
        roads_gdf = load_road_data(INPUT_ROAD_SHP)
        
        # 2. 查找省级区划文件
        province_json_files = find_province_json_files(INPUT_PROVINCE_FOLDER)
        
        if not province_json_files:
            print("\n错误: 未找到省级区划JSON文件")
            return
        
        # 3. 处理每个省份
        print(f"\n{'=' * 80}")
        print(f"开始处理 {len(province_json_files)} 个省份")
        print(f"{'=' * 80}")
        
        success_count = 0
        fail_count = 0
        
        for i, json_file in enumerate(province_json_files, 1):
            print(f"\n[{i}/{len(province_json_files)}] 处理: {json_file.name}")
            
            try:
                # 加载省级区划
                province_name, province_gdf = load_province_boundary(json_file)
                
                # 裁剪道路
                clipped_roads = clip_roads_by_province(roads_gdf, province_gdf, province_name)
                
                if len(clipped_roads) == 0:
                    print(f"    ⚠ 警告: 该省份没有道路数据")
                    fail_count += 1
                    continue
                
                # 保存输出
                save_output(clipped_roads, province_name, OUTPUT_BASE_DIR)
                
                success_count += 1
                
            except Exception as e:
                print(f"    ✗ 错误: {e}")
                import traceback
                traceback.print_exc()
                fail_count += 1
                continue
        
        # 4. 输出统计
        print(f"\n{'=' * 80}")
        print("处理完成！")
        print(f"{'=' * 80}")
        print(f"\n成功: {success_count} 个省份")
        print(f"失败: {fail_count} 个省份")
        print(f"\n输出目录: {OUTPUT_BASE_DIR}")
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

