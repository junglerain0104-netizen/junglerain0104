#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险单元划分 - 简化测试脚本
用于快速验证数据格式和处理前几步
"""

import geopandas as gpd
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')


# ==================== 配置区域 ====================
# 测试数据
TEST_ROAD_SHP = "道路数据.shp"
TEST_PIPELINE_SHP = "管线数据.shp"

# 测试输出
TEST_OUTPUT_DIR = "test_output"
# ==================== 配置结束 ====================


def test_data_loading():
    """测试数据加载"""
    print("=" * 60)
    print("测试1: 数据加载")
    print("=" * 60)
    
    # 检查文件存在
    if not Path(TEST_ROAD_SHP).exists():
        print(f"✗ 道路数据文件不存在: {TEST_ROAD_SHP}")
        return None, None
    
    if not Path(TEST_PIPELINE_SHP).exists():
        print(f"✗ 管线数据文件不存在: {TEST_PIPELINE_SHP}")
        return None, None
    
    try:
        # 加载道路数据
        print(f"\n加载道路数据: {TEST_ROAD_SHP}")
        roads = gpd.read_file(TEST_ROAD_SHP)
        print(f"  ✓ 成功")
        print(f"  - 数量: {len(roads)}")
        print(f"  - 坐标系: {roads.crs}")
        print(f"  - 几何类型: {roads.geometry.type.unique()}")
        print(f"  - 字段: {list(roads.columns)}")
        print(f"\n  前3条数据:")
        print(roads.head(3)[['geometry'] + [c for c in roads.columns if c != 'geometry'][:5]])
        
        # 加载管线数据
        print(f"\n加载管线数据: {TEST_PIPELINE_SHP}")
        pipelines = gpd.read_file(TEST_PIPELINE_SHP)
        print(f"  ✓ 成功")
        print(f"  - 数量: {len(pipelines)}")
        print(f"  - 坐标系: {pipelines.crs}")
        print(f"  - 几何类型: {pipelines.geometry.type.unique()}")
        print(f"  - 字段: {list(pipelines.columns)}")
        print(f"\n  前3条数据:")
        print(pipelines.head(3)[['geometry'] + [c for c in pipelines.columns if c != 'geometry'][:5]])
        
        # 坐标系检查
        print(f"\n坐标系检查:")
        if roads.crs == pipelines.crs:
            print(f"  ✓ 坐标系一致: {roads.crs}")
        else:
            print(f"  ⚠ 坐标系不一致")
            print(f"    道路: {roads.crs}")
            print(f"    管线: {pipelines.crs}")
            print(f"    建议: 在ArcGIS或QGIS中统一坐标系")
        
        return roads, pipelines
        
    except Exception as e:
        print(f"✗ 加载失败: {e}")
        import traceback
        traceback.print_exc()
        return None, None


def test_extract_points(roads, sample_size=5):
    """测试提取交叉点（仅测试前几条）"""
    print(f"\n{'=' * 60}")
    print(f"测试2: 提取交叉点（仅测试前{sample_size}条道路）")
    print("=" * 60)
    
    if roads is None:
        print("跳过测试（数据加载失败）")
        return
    
    try:
        # 只处理前几条道路
        sample_roads = roads.head(sample_size)
        
        print(f"\n提取端点和拐点...")
        all_points = []
        point_info = {}
        
        for idx, row in sample_roads.iterrows():
            geom = row.geometry
            road_name = row.get('NAME', row.get('name', f'Road_{idx}'))
            
            coords = list(geom.coords)
            print(f"  道路 {road_name}: {len(coords)} 个点")
            
            for coord in coords:
                point_key = (round(coord[0], 6), round(coord[1], 6))
                if point_key not in point_info:
                    point_info[point_key] = []
                if road_name not in point_info[point_key]:
                    point_info[point_key].append(road_name)
        
        print(f"\n统计:")
        print(f"  - 总点数: {len(point_info)}")
        
        # 找交叉点
        intersections = [k for k, v in point_info.items() if len(v) >= 2]
        print(f"  - 交叉点数: {len(intersections)}")
        
        if intersections:
            print(f"\n  交叉点示例:")
            for i, point_key in enumerate(intersections[:3]):
                roads_at_point = point_info[point_key]
                print(f"    {i+1}. {point_key}")
                print(f"       道路: {', '.join(roads_at_point)}")
                print(f"       命名: {'与'.join(roads_at_point)}交叉点")
        
        print(f"\n  ✓ 交叉点提取逻辑正常")
        
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


def test_split_pipeline(pipelines, split_length=10.0):
    """测试管线拆分（仅测试第一条）"""
    print(f"\n{'=' * 60}")
    print(f"测试3: 管线拆分（仅测试第1条管线，拆分长度{split_length}m）")
    print("=" * 60)
    
    if pipelines is None:
        print("跳过测试（数据加载失败）")
        return
    
    try:
        # 只处理第一条管线
        first_pipe = pipelines.iloc[0]
        geom = first_pipe.geometry
        
        print(f"\n原始管线:")
        print(f"  - 长度: {geom.length:.2f}")
        print(f"  - 预计拆分段数: {int(geom.length / split_length) + 1}")
        
        # 拆分
        segments = []
        total_length = geom.length
        
        if total_length <= split_length:
            print(f"\n  管线长度 ≤ {split_length}m，不需要拆分")
            segments.append({'index': 1, 'length': total_length})
        else:
            num_segments = int(total_length / split_length) + (1 if total_length % split_length > 0 else 0)
            
            for i in range(num_segments):
                start_dist = i * split_length
                end_dist = min((i + 1) * split_length, total_length)
                
                segment_length = end_dist - start_dist
                segments.append({
                    'index': i + 1,
                    'start': start_dist,
                    'end': end_dist,
                    'length': segment_length
                })
        
        print(f"\n拆分结果:")
        print(f"  - 拆分段数: {len(segments)}")
        for seg in segments[:5]:  # 只显示前5段
            if 'start' in seg:
                print(f"    段{seg['index']}: {seg['start']:.2f}m ~ {seg['end']:.2f}m, 长度 {seg['length']:.2f}m")
            else:
                print(f"    段{seg['index']}: 长度 {seg['length']:.2f}m")
        
        if len(segments) > 5:
            print(f"    ... (还有 {len(segments) - 5} 段)")
        
        print(f"\n  ✓ 管线拆分逻辑正常")
        
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


def test_distance_calculation(roads, pipelines):
    """测试距离计算"""
    print(f"\n{'=' * 60}")
    print(f"测试4: 距离计算（第1条管线到前3条道路）")
    print("=" * 60)
    
    if roads is None or pipelines is None:
        print("跳过测试（数据加载失败）")
        return
    
    try:
        first_pipe = pipelines.iloc[0].geometry
        sample_roads = roads.head(3)
        
        print(f"\n计算距离:")
        for idx, road_row in sample_roads.iterrows():
            road_geom = road_row.geometry
            road_name = road_row.get('NAME', road_row.get('name', f'Road_{idx}'))
            distance = first_pipe.distance(road_geom)
            
            print(f"  - 到 {road_name}: {distance:.2f}")
        
        # 找最近的道路
        distances = roads.geometry.distance(first_pipe)
        nearest_idx = distances.idxmin()
        nearest_distance = distances.min()
        nearest_road = roads.loc[nearest_idx]
        nearest_name = nearest_road.get('NAME', nearest_road.get('name', f'Road_{nearest_idx}'))
        
        print(f"\n最近道路:")
        print(f"  - 道路: {nearest_name}")
        print(f"  - 距离: {nearest_distance:.2f}")
        
        print(f"\n  ✓ 距离计算逻辑正常")
        
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


def main():
    """主测试函数"""
    print("=" * 60)
    print("风险单元划分 - 简化测试")
    print("=" * 60)
    print("\n本测试将验证:")
    print("  1. 数据能否正常加载")
    print("  2. 交叉点提取逻辑")
    print("  3. 管线拆分逻辑")
    print("  4. 距离计算逻辑")
    print("\n注意: 这只是小规模测试，不会生成完整输出")
    
    # 测试1: 数据加载
    roads, pipelines = test_data_loading()
    
    if roads is not None and pipelines is not None:
        # 测试2: 提取交叉点
        test_extract_points(roads, sample_size=5)
        
        # 测试3: 管线拆分
        test_split_pipeline(pipelines, split_length=10.0)
        
        # 测试4: 距离计算
        test_distance_calculation(roads, pipelines)
    
    print(f"\n{'=' * 60}")
    print("测试完成")
    print("=" * 60)
    
    if roads is not None and pipelines is not None:
        print("\n✓ 数据格式正常，可以运行完整脚本:")
        print("  python risk_unit_division.py")
    else:
        print("\n✗ 数据存在问题，请检查:")
        print("  1. 文件路径是否正确")
        print("  2. 文件格式是否正确（SHP或GeoJSON）")
        print("  3. 文件是否损坏")


if __name__ == "__main__":
    main()

