#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试脚本：处理单个省份
用于快速验证数据格式和处理逻辑
"""

import geopandas as gpd
from pathlib import Path


# ==================== 配置区域 ====================
# 测试用的输入文件
TEST_ROAD_SHP = "全国道路.shp"
TEST_PROVINCE_JSON = "省级区划/云南省.json"  # 选择一个省份测试

# 输出文件
OUTPUT_DIR = "test_output"
# ==================== 配置结束 ====================


def main():
    """测试单个省份的处理流程"""
    print("=" * 60)
    print("测试：单个省份道路划分")
    print("=" * 60)
    
    # 检查文件
    if not Path(TEST_ROAD_SHP).exists():
        print(f"\n错误: 找不到道路文件: {TEST_ROAD_SHP}")
        return
    
    if not Path(TEST_PROVINCE_JSON).exists():
        print(f"\n错误: 找不到省份文件: {TEST_PROVINCE_JSON}")
        return
    
    try:
        # 1. 加载道路数据
        print(f"\n1. 加载道路数据: {TEST_ROAD_SHP}")
        roads = gpd.read_file(TEST_ROAD_SHP)
        print(f"   道路数量: {len(roads):,}")
        print(f"   坐标系: {roads.crs}")
        print(f"   边界范围: {roads.total_bounds}")
        
        # 显示前几条数据
        print(f"\n   前3条数据预览:")
        print(roads.head(3))
        
        # 2. 加载省级区划
        print(f"\n2. 加载省级区划: {TEST_PROVINCE_JSON}")
        province = gpd.read_file(TEST_PROVINCE_JSON)
        print(f"   区划要素数量: {len(province)}")
        print(f"   坐标系: {province.crs}")
        print(f"   边界范围: {province.total_bounds}")
        
        # 3. 坐标系检查
        print(f"\n3. 坐标系检查")
        if roads.crs != province.crs:
            print(f"   ⚠ 坐标系不一致，需要转换")
            print(f"   道路坐标系: {roads.crs}")
            print(f"   区划坐标系: {province.crs}")
            province = province.to_crs(roads.crs)
            print(f"   ✓ 已转换区划坐标系为: {province.crs}")
        else:
            print(f"   ✓ 坐标系一致: {roads.crs}")
        
        # 4. 空间相交筛选
        print(f"\n4. 执行空间相交筛选...")
        province_boundary = province.unary_union
        clipped_roads = roads[roads.intersects(province_boundary)].copy()
        print(f"   ✓ 筛选完成")
        print(f"   原始道路数量: {len(roads):,}")
        print(f"   省内道路数量: {len(clipped_roads):,}")
        print(f"   占比: {len(clipped_roads)/len(roads)*100:.2f}%")
        
        # 5. 保存输出
        print(f"\n5. 保存输出文件到: {OUTPUT_DIR}")
        output_path = Path(OUTPUT_DIR)
        output_path.mkdir(exist_ok=True)
        
        province_name = Path(TEST_PROVINCE_JSON).stem
        
        # 保存 SHP
        shp_file = output_path / f"{province_name}道路_测试.shp"
        clipped_roads.to_file(shp_file, encoding='utf-8')
        print(f"   ✓ SHP: {shp_file}")
        
        # 保存 JSON
        json_file = output_path / f"{province_name}道路_测试.json"
        clipped_roads.to_file(json_file, driver='GeoJSON')
        print(f"   ✓ JSON: {json_file}")
        
        print(f"\n{'=' * 60}")
        print("测试成功！")
        print(f"{'=' * 60}")
        print(f"\n如果测试结果正常，可以运行完整脚本:")
        print(f"  python split_roads_by_province.py")
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        
        print(f"\n{'=' * 60}")
        print("调试建议:")
        print(f"{'=' * 60}")
        print("1. 检查文件路径是否正确")
        print("2. 检查文件是否损坏")
        print("3. 确认已安装 geopandas: pip install geopandas")
        print("4. 检查文件编码和坐标系")


if __name__ == "__main__":
    main()

