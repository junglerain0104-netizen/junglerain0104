#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
根据指定字段合并地理要素（类似ArcGIS的Dissolve功能）
支持单字段或多字段组合作为合并条件
自动计算合并后的几何长度（米）
"""

# ==================== 配置区（在这里修改） ====================

# 输入文件（支持Shapefile、GeoJSON等）
INPUT_FILE = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\曲靖燃气管线_已匹配交叉口_wkt\曲靖燃气管线_已匹配交叉口_wkt.shp"

# 输出文件
OUTPUT_FILE = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\曲靖燃气管线_已匹配交叉口_wkt\曲靖燃气管线_合并结果.geojson"

# 合并字段（根据这些字段的值进行分组合并）
# 单字段示例:
# MERGE_FIELDS = "original_zh_label"
# 多字段示例（所有字段值都相同才合并）:
MERGE_FIELDS = ["int_id"]
# MERGE_FIELDS = ["original_zh_label", "original_pressure_level"]

# 输入数据的坐标系（CGCS2000地理坐标系）
INPUT_CRS = "EPSG:4490"

# 用于计算长度的投影坐标系（CGCS2000高斯-克吕格3度带投影，适合云南地区）
# 云南曲靖大约在东经103-104度，使用34带（中央经线102度）
PROJECTED_CRS = "EPSG:4527"  # CGCS2000 / 3-degree Gauss-Kruger CM 102E

# 是否显示预览
SHOW_PREVIEW = True

# 是否保存统计信息到CSV
SAVE_STATS = True

# ==================== 配置结束 ====================


import geopandas as gpd
import pandas as pd
from shapely.ops import unary_union, linemerge
from shapely.geometry import MultiLineString, MultiPoint, MultiPolygon, LineString, Point, Polygon
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


class FeatureMerger:
    """
    地理要素合并器
    """
    
    def __init__(self, input_file, output_file, merge_fields, 
                 input_crs=None, projected_crs=None):
        """
        初始化合并器
        
        Args:
            input_file: 输入文件路径（支持Shapefile、GeoJSON等）
            output_file: 输出文件路径
            merge_fields: 合并字段列表，可以是单个字段名或字段名列表
            input_crs: 输入数据的坐标系（如果数据没有坐标系定义）
            projected_crs: 用于计算长度的投影坐标系
        """
        self.input_file = input_file
        self.output_file = output_file
        self.input_crs = input_crs
        self.projected_crs = projected_crs
        
        # 确保merge_fields是列表
        if isinstance(merge_fields, str):
            self.merge_fields = [merge_fields]
        else:
            self.merge_fields = list(merge_fields)
        
        self.gdf = None
        self.result_gdf = None
    
    def read_data(self):
        """
        读取输入数据
        """
        print(f"\n[1/5] 正在读取数据: {self.input_file}")
        try:
            self.gdf = gpd.read_file(self.input_file, encoding='utf-8')
            print(f"  ✓ 成功读取 {len(self.gdf)} 个要素")
            print(f"  ✓ 几何类型: {self.gdf.geometry.geom_type.unique().tolist()}")
            
            # 设置坐标系
            if self.gdf.crs is None and self.input_crs:
                self.gdf = self.gdf.set_crs(self.input_crs)
                print(f"  ✓ 设置坐标系: {self.input_crs}")
            else:
                print(f"  ✓ 坐标系: {self.gdf.crs}")
            
            # 检查合并字段是否存在
            missing_fields = [f for f in self.merge_fields if f not in self.gdf.columns]
            if missing_fields:
                raise ValueError(f"以下字段不存在: {missing_fields}")
            
            print(f"  ✓ 合并字段: {self.merge_fields}")
            
            return True
            
        except Exception as e:
            print(f"  ✗ 读取失败: {e}")
            return False
    
    def calculate_length_meters(self, geometry):
        """
        计算几何对象的长度（米）
        
        对于CGCS2000地理坐标系(EPSG:4490)，需要先转换到投影坐标系计算
        
        Args:
            geometry: Shapely几何对象
        
        Returns:
            float: 长度（米）
        """
        if geometry is None or geometry.is_empty:
            return 0.0
        
        # 只有线类型才计算长度
        if geometry.geom_type not in ['LineString', 'MultiLineString', 'LinearRing']:
            return 0.0
        
        try:
            # 创建临时GeoDataFrame用于投影转换
            temp_gdf = gpd.GeoDataFrame(geometry=[geometry], crs=self.gdf.crs)
            
            # 转换到投影坐标系计算长度（单位：米）
            if self.projected_crs:
                temp_gdf_projected = temp_gdf.to_crs(self.projected_crs)
                length = temp_gdf_projected.geometry.iloc[0].length
            else:
                # 如果没有指定投影坐标系，尝试自动选择
                # 使用UTM投影（基于几何中心点）
                centroid = geometry.centroid
                utm_zone = int((centroid.x + 180) / 6) + 1
                hemisphere = 'north' if centroid.y >= 0 else 'south'
                utm_crs = f"+proj=utm +zone={utm_zone} +{hemisphere} +datum=WGS84"
                temp_gdf_projected = temp_gdf.to_crs(utm_crs)
                length = temp_gdf_projected.geometry.iloc[0].length
            
            return round(length, 2)
            
        except Exception as e:
            print(f"    ⚠ 计算长度时出错: {e}")
            return 0.0
    
    def merge_geometries(self, geom_series):
        """
        合并一组几何对象
        
        Args:
            geom_series: 几何对象的Series
        
        Returns:
            合并后的几何对象
        """
        # 如果只有一个几何对象，直接返回
        if len(geom_series) == 1:
            return geom_series.iloc[0]
        
        # 获取几何类型
        geom_types = geom_series.geom_type.unique()
        
        try:
            # 方法1: 尝试使用linemerge（适合相连的线段）
            if all(gt in ['LineString', 'MultiLineString'] for gt in geom_types):
                # 展开所有MultiLineString为单独的LineString
                all_lines = []
                for geom in geom_series:
                    if geom.geom_type == 'MultiLineString':
                        all_lines.extend(list(geom.geoms))
                    else:
                        all_lines.append(geom)
                
                # 尝试合并相连的线段
                merged = linemerge(all_lines)
                
                # 如果合并结果还是GeometryCollection，转换为MultiLineString
                if merged.geom_type == 'GeometryCollection':
                    lines = [g for g in merged.geoms if g.geom_type in ['LineString', 'MultiLineString']]
                    all_lines_flat = []
                    for line in lines:
                        if line.geom_type == 'MultiLineString':
                            all_lines_flat.extend(list(line.geoms))
                        else:
                            all_lines_flat.append(line)
                    merged = MultiLineString(all_lines_flat) if len(all_lines_flat) > 1 else all_lines_flat[0]
                
                return merged
            
            # 方法2: 使用unary_union（通用方法）
            else:
                merged = unary_union(geom_series.tolist())
                return merged
                
        except Exception as e:
            print(f"    ⚠ 合并几何对象时出错: {e}")
            # 如果合并失败，返回MultiGeometry
            geom_list = geom_series.tolist()
            if all(g.geom_type == 'LineString' for g in geom_list):
                return MultiLineString(geom_list)
            elif all(g.geom_type == 'Point' for g in geom_list):
                return MultiPoint(geom_list)
            elif all(g.geom_type == 'Polygon' for g in geom_list):
                return MultiPolygon(geom_list)
            else:
                return unary_union(geom_list)
    
    def aggregate_attributes(self, group_df, geom_col='geometry'):
        """
        聚合属性字段
        
        Args:
            group_df: 分组后的DataFrame
            geom_col: 几何列名
        
        Returns:
            dict: 聚合后的属性字典
        """
        result = {}
        
        # 遍历所有列（除了几何列）
        for col in group_df.columns:
            if col == geom_col:
                continue
            
            # 如果是合并字段，直接取第一个值（因为这些值都相同）
            if col in self.merge_fields:
                result[col] = group_df[col].iloc[0]
            else:
                # 其他字段：尝试不同的聚合策略
                values = group_df[col].dropna().unique()
                
                if len(values) == 0:
                    # 所有值都是NaN
                    result[col] = None
                elif len(values) == 1:
                    # 所有值都相同
                    result[col] = values[0]
                else:
                    # 值不同，根据数据类型选择聚合方式
                    if pd.api.types.is_numeric_dtype(group_df[col]):
                        # 数值型：计算总和
                        result[col] = group_df[col].sum()
                    else:
                        # 字符串型：连接所有不同的值
                        result[col] = '; '.join(str(v) for v in values)
        
        return result
    
    def merge_features(self):
        """
        执行要素合并
        """
        print(f"\n[2/5] 开始合并要素...")
        
        start_time = datetime.now()
        
        # 按指定字段分组
        print(f"  按字段分组: {self.merge_fields}")
        grouped = self.gdf.groupby(self.merge_fields)
        
        print(f"  原始要素数: {len(self.gdf)}")
        print(f"  分组数量: {len(grouped)}")
        print(f"  预计合并率: {(1 - len(grouped) / len(self.gdf)) * 100:.1f}%")
        
        # 存储合并后的结果
        merged_features = []
        
        # 遍历每个分组
        for group_keys, group_df in grouped:
            # 合并几何对象
            merged_geom = self.merge_geometries(group_df.geometry)
            
            # 聚合属性
            attrs = self.aggregate_attributes(group_df)
            
            # 添加几何对象
            attrs['geometry'] = merged_geom
            
            # 添加统计信息
            attrs['_merged_count'] = len(group_df)  # 记录合并了多少个要素
            
            merged_features.append(attrs)
        
        # 创建结果GeoDataFrame
        self.result_gdf = gpd.GeoDataFrame(merged_features, crs=self.gdf.crs)
        
        elapsed = (datetime.now() - start_time).total_seconds()
        print(f"  ✓ 合并完成！耗时: {elapsed:.2f}秒")
        print(f"  ✓ 合并后要素数: {len(self.result_gdf)}")
        
        return True
    
    def calculate_lengths(self):
        """
        计算合并后所有要素的长度
        """
        print(f"\n[3/5] 计算几何长度...")
        
        start_time = datetime.now()
        
        # 计算每个要素的长度
        lengths = []
        total = len(self.result_gdf)
        
        for idx, row in self.result_gdf.iterrows():
            length = self.calculate_length_meters(row.geometry)
            lengths.append(length)
            
            # 进度显示
            if (idx + 1) % 100 == 0:
                print(f"  进度: {idx + 1}/{total} ({(idx + 1) / total * 100:.1f}%)")
        
        # 添加length字段
        self.result_gdf['length'] = lengths
        
        elapsed = (datetime.now() - start_time).total_seconds()
        
        # 统计信息
        total_length = sum(lengths)
        avg_length = total_length / len(lengths) if lengths else 0
        max_length = max(lengths) if lengths else 0
        min_length = min(lengths) if lengths else 0
        
        print(f"  ✓ 长度计算完成！耗时: {elapsed:.2f}秒")
        print(f"  ✓ 总长度: {total_length:.2f} 米 ({total_length/1000:.2f} 公里)")
        print(f"  ✓ 平均长度: {avg_length:.2f} 米")
        print(f"  ✓ 最大长度: {max_length:.2f} 米")
        print(f"  ✓ 最小长度: {min_length:.2f} 米")
        
        return True
    
    def save_result(self):
        """
        保存结果
        """
        print(f"\n[4/5] 正在保存结果...")
        
        try:
            # 判断输出格式
            output_path = Path(self.output_file)
            driver = None
            
            if output_path.suffix.lower() == '.geojson':
                driver = 'GeoJSON'
            elif output_path.suffix.lower() == '.shp':
                driver = 'ESRI Shapefile'
            
            # 保存
            self.result_gdf.to_file(self.output_file, driver=driver, encoding='utf-8')
            print(f"  ✓ 保存成功: {self.output_file}")
            
            return True
            
        except Exception as e:
            print(f"  ✗ 保存失败: {e}")
            return False
    
    def print_statistics(self):
        """
        输出统计信息
        """
        print(f"\n[5/5] 统计信息")
        print(f"{'='*80}")
        
        # 基本统计
        print(f"原始要素数: {len(self.gdf)}")
        print(f"合并后要素数: {len(self.result_gdf)}")
        print(f"减少要素数: {len(self.gdf) - len(self.result_gdf)}")
        print(f"合并率: {(1 - len(self.result_gdf) / len(self.gdf)) * 100:.1f}%")
        
        # 合并统计
        merge_counts = self.result_gdf['_merged_count']
        print(f"\n每个合并组的要素数统计:")
        print(f"  平均: {merge_counts.mean():.2f} 个")
        print(f"  最大: {merge_counts.max()} 个")
        print(f"  最小: {merge_counts.min()} 个")
        
        # 长度统计
        if 'length' in self.result_gdf.columns:
            lengths = self.result_gdf['length']
            print(f"\n长度统计 (单位: 米):")
            print(f"  总长度: {lengths.sum():.2f} 米 ({lengths.sum()/1000:.2f} 公里)")
            print(f"  平均: {lengths.mean():.2f} 米")
            print(f"  最大: {lengths.max():.2f} 米")
            print(f"  最小: {lengths.min():.2f} 米")
        
        # 合并分布（只显示前10个）
        print(f"\n合并分布 (前10个):")
        count_dist = merge_counts.value_counts().sort_index()
        for i, (count, num) in enumerate(count_dist.items()):
            if i >= 10:
                print(f"  ... 等共 {len(count_dist)} 种分布")
                break
            percentage = num / len(self.result_gdf) * 100
            print(f"  {count:3d}个要素合并: {num:5d} 组 ({percentage:5.1f}%)")
        
        # 几何类型统计
        print(f"\n合并后的几何类型:")
        for geom_type, count in self.result_gdf.geometry.geom_type.value_counts().items():
            percentage = count / len(self.result_gdf) * 100
            print(f"  {geom_type}: {count} ({percentage:.1f}%)")
        
        # 字段统计
        print(f"\n字段数量:")
        print(f"  原始: {len(self.gdf.columns)} 列")
        print(f"  合并后: {len(self.result_gdf.columns)} 列 (+2: _merged_count, length)")
        
        print(f"{'='*80}")
    
    def run(self):
        """
        执行完整的合并流程
        """
        print("="*80)
        print("地理要素合并工具 (带长度计算)")
        print("="*80)
        print(f"坐标系: {self.input_crs or '自动检测'}")
        print(f"投影坐标系 (用于长度计算): {self.projected_crs}")
        
        # 1. 读取数据
        if not self.read_data():
            return False
        
        # 2. 合并要素
        if not self.merge_features():
            return False
        
        # 3. 计算长度
        if not self.calculate_lengths():
            return False
        
        # 4. 保存结果
        if not self.save_result():
            return False
        
        # 5. 输出统计
        self.print_statistics()
        
        print(f"\n✓ 全部完成！")
        print(f"  输出文件: {self.output_file}")
        
        return True


def merge_features_simple(input_file, output_file, merge_fields, 
                          input_crs=None, projected_crs=None,
                          show_preview=True, save_stats=True):
    """
    简化版本的要素合并函数
    
    Args:
        input_file: 输入文件路径
        output_file: 输出文件路径
        merge_fields: 合并字段（单个字段名或字段名列表）
        input_crs: 输入数据的坐标系
        projected_crs: 用于计算长度的投影坐标系
        show_preview: 是否显示预览
        save_stats: 是否保存统计信息
    
    Returns:
        GeoDataFrame: 合并后的结果
    """
    merger = FeatureMerger(
        input_file, output_file, merge_fields,
        input_crs=input_crs, projected_crs=projected_crs
    )
    
    if merger.run():
        result_gdf = merger.result_gdf
        
        # 显示预览
        if show_preview and result_gdf is not None:
            print(f"\n数据预览 (前5条):")
            preview_cols = [col for col in result_gdf.columns if col != 'geometry'][:10]
            print(result_gdf[preview_cols].head())
        
        # 保存统计信息到CSV
        if save_stats and result_gdf is not None:
            stats_file = Path(output_file).stem + "_统计信息.csv"
            stats_df = result_gdf.drop(columns='geometry')
            stats_df.to_csv(stats_file, index=False, encoding='utf-8-sig')
            print(f"\n✓ 统计信息已保存到: {stats_file}")
        
        return result_gdf
    
    return None


def example_usage():
    """
    使用示例
    """
    print("\n" + "="*80)
    print("使用示例")
    print("="*80)
    
    print("\n示例1: 单字段合并")
    print("-" * 40)
    print("""
# 根据道路名称合并所有线段
merge_features_simple(
    input_file='roads.geojson',
    output_file='roads_merged.geojson',
    merge_fields='road_name',
    input_crs='EPSG:4490',
    projected_crs='EPSG:4527'
)
    """)
    
    print("\n示例2: 多字段合并")
    print("-" * 40)
    print("""
# 根据道路名称和道路类型组合合并
merge_features_simple(
    input_file='roads.geojson',
    output_file='roads_merged.geojson',
    merge_fields=['road_name', 'road_type'],
    input_crs='EPSG:4490',
    projected_crs='EPSG:4527'
)
    """)


def main():
    """
    主函数 - 使用顶部配置区的设置
    """
    # 检查输入文件
    if not Path(INPUT_FILE).exists():
        print(f"✗ 错误: 找不到输入文件 {INPUT_FILE}")
        print(f"\n请修改脚本顶部配置区的INPUT_FILE路径")
        example_usage()
        return
    
    # 执行合并
    try:
        result = merge_features_simple(
            input_file=INPUT_FILE,
            output_file=OUTPUT_FILE,
            merge_fields=MERGE_FIELDS,
            input_crs=INPUT_CRS,
            projected_crs=PROJECTED_CRS,
            show_preview=SHOW_PREVIEW,
            save_stats=SAVE_STATS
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
