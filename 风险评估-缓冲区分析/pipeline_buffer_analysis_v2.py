#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
管线缓冲区多类型分析系统 V2
支持多种POI类型的缓冲区分析,输出Excel和Shapefile格式
自动生成汇总总表
"""

import json
import os
from pathlib import Path
import pandas as pd
import geopandas as gpd
from shapely.geometry import MultiLineString
from pyproj import CRS
import warnings
from typing import List, Dict, Optional
import numpy as np

# 尝试导入rasterio用于人口分析
try:
    import rasterio
    from rasterio.mask import mask
    from rasterio.features import geometry_mask
    RASTERIO_AVAILABLE = True
except ImportError:
    RASTERIO_AVAILABLE = False
    print("警告: rasterio未安装,人口分析功能将不可用")
    print("安装命令: pip install rasterio")

warnings.filterwarnings('ignore')


# ==================== 配置区域 ====================
# ⭐ 输入配置
INPUT_PIPELINE_FILE = r"曲靖燃气管线合并后251227-with_id.json"  # 修改为你的管线文件路径

# ⭐ 输出配置
OUTPUT_BASE_DIR = "output-燃气管线251227"  # 输出基础目录
OUTPUT_SUMMARY_EXCEL = "管线缓冲区分析_总表.xlsx"  # 总表文件名

# ⭐ 数据源目录
DATA_BASE_DIR = "data"  # POI数据所在目录
# ==================== 配置区域结束 ====================


# ==================== 分析任务配置类 ====================

class AnalysisConfig:
    """分析任务配置类"""
    
    def __init__(self, name: str, data_folders: List[str], buffer_distance: float, 
                 output_folder: str, is_ring: bool = False, inner_distance: float = 0,
                 is_population: bool = False):
        """
        初始化分析配置
        
        Args:
            name: 任务名称
            data_folders: 数据源文件夹列表(相对于data目录)
            buffer_distance: 缓冲区距离(米)
            output_folder: 输出文件夹名称
            is_ring: 是否为环形缓冲区
            inner_distance: 环形缓冲区内圈距离(米)
            is_population: 是否为人口分析任务
        """
        self.name = name
        self.data_folders = data_folders
        self.buffer_distance = buffer_distance
        self.output_folder = output_folder
        self.is_ring = is_ring
        self.inner_distance = inner_distance
        self.is_population = is_population
    
    def __repr__(self):
        return f"AnalysisConfig(name='{self.name}', buffer={self.buffer_distance}m, ring={self.is_ring}, population={self.is_population})"


# 定义所有分析任务
ANALYSIS_TASKS = [
    AnalysisConfig(
        name="附近重点危险源",
        data_folders=["加油站", "加气站"],
        buffer_distance=200,
        output_folder="附近重点危险源"
    ),
    AnalysisConfig(
        name="附近重点防护目标",
        data_folders=["学校", "医疗机构", "餐饮场所", "住宿场所", "宗教活动场所", 
                     "党政军机关", "火车站", "客运站", "商场", "体育场馆"],
        buffer_distance=200,
        output_folder="附近重点防护目标"
    ),
    AnalysisConfig(
        name="附近重点防护目标200-500",
        data_folders=["学校", "医疗机构", "餐饮场所", "住宿场所", "宗教活动场所", 
                     "党政军机关", "火车站", "客运站", "商场", "体育场馆"],
        buffer_distance=500,
        output_folder="附近重点防护目标200-500",
        is_ring=True,
        inner_distance=200
    ),
    AnalysisConfig(
        name="建筑物",
        data_folders=["建筑物"],
        buffer_distance=200,
        output_folder="建筑物"
    ),
    AnalysisConfig(
        name="建筑物15",
        data_folders=["建筑物"],
        buffer_distance=15,
        output_folder="建筑物15"
    ),
    AnalysisConfig(
        name="各类专题管线",
        data_folders=["各类专题管线"],
        buffer_distance=15,
        output_folder="各类专题管线"
    ),
    AnalysisConfig(
        name="人口数量",
        data_folders=["人口"],
        buffer_distance=200,
        output_folder="人口",
        is_population=True
    ),
]


# ==================== 数据加载模块 ====================

def load_poi_data(data_folder: str, base_path: str = DATA_BASE_DIR) -> Optional[gpd.GeoDataFrame]:
    """
    从指定文件夹加载POI数据(支持递归查找子文件夹)
    
    Args:
        data_folder: 数据文件夹名称
        base_path: 基础路径
        
    Returns:
        GeoDataFrame或None(如果文件夹为空或无有效数据)
    """
    folder_path = Path(base_path) / data_folder
    
    if not folder_path.exists():
        print(f"  警告: 文件夹不存在 - {folder_path}")
        return None
    
    # 递归查找所有支持的文件格式(包括子文件夹)
    geojson_files = list(folder_path.glob("**/*.json")) + list(folder_path.glob("**/*.geojson"))
    shp_files = list(folder_path.glob("**/*.shp"))
    
    all_files = geojson_files + shp_files
    
    if not all_files:
        print(f"  警告: 文件夹为空或无支持的文件格式 - {folder_path}")
        return None
    
    # 加载所有找到的文件并合并
    gdfs = []
    for file_path in all_files:
        try:
            gdf = gpd.read_file(file_path)
            # 添加来源标识(子文件夹名称)
            relative_path = file_path.relative_to(folder_path)
            category_name = relative_path.parent.name if relative_path.parent.name else file_path.stem
            gdf['子类别'] = category_name
            gdfs.append(gdf)
            print(f"    - {category_name}: {len(gdf)} 条记录 (来源: {file_path.name})")
        except Exception as e:
            print(f"  错误: 无法加载 {file_path} - {e}")
    
    if not gdfs:
        print(f"  警告: 未能成功加载任何数据文件 - {folder_path}")
        return None
    
    # 合并所有GeoDataFrame
    combined_gdf = pd.concat(gdfs, ignore_index=True)
    print(f"  加载 {data_folder}: 总计 {len(combined_gdf)} 条记录 (来自{len(gdfs)}个文件)")
    
    return combined_gdf


def load_pipeline_data(input_file: str) -> gpd.GeoDataFrame:
    """
    加载管线数据
    
    Args:
        input_file: 管线GeoJSON文件路径
        
    Returns:
        GeoDataFrame
    """
    print(f"正在读取管线数据: {input_file}")
    pipelines_gdf = gpd.read_file(input_file)
    print(f"管线总数: {len(pipelines_gdf)} 条")
    print(f"管线坐标系: {pipelines_gdf.crs}")
    
    # 处理坐标系
    if pipelines_gdf.crs is None:
        with open(input_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            crs_info = data.get('crs', {})
            if 'properties' in crs_info:
                crs_name = crs_info['properties'].get('name', '')
                if 'EPSG::4490' in crs_name:
                    pipelines_gdf.set_crs(epsg=4490, inplace=True)
    
    # 转换为投影坐标系
    if pipelines_gdf.crs and pipelines_gdf.crs.is_geographic:
        print("管线数据为地理坐标系，转换为投影坐标系...")
        target_crs = CRS.from_epsg(4527)  # CGCS2000适合云南地区
        pipelines_gdf = pipelines_gdf.to_crs(target_crs)
        print(f"管线数据已转换为: {pipelines_gdf.crs}")
    
    return pipelines_gdf


# ==================== 缓冲区分析模块 ====================

def create_buffer(geometry, distance: float, is_ring: bool = False, inner_distance: float = 0):
    """
    创建缓冲区(支持环形缓冲区)
    
    Args:
        geometry: 几何对象
        distance: 外圈缓冲区距离
        is_ring: 是否为环形缓冲区
        inner_distance: 内圈缓冲区距离
        
    Returns:
        缓冲区几何对象
    """
    outer_buffer = geometry.buffer(distance)
    
    if is_ring and inner_distance > 0:
        inner_buffer = geometry.buffer(inner_distance)
        return outer_buffer.difference(inner_buffer)
    
    return outer_buffer


def analyze_population_buffer(pipelines_gdf: gpd.GeoDataFrame, 
                              tif_file: str,
                              config: AnalysisConfig) -> tuple:
    """
    执行管线缓冲区人口分析
    
    Args:
        pipelines_gdf: 管线GeoDataFrame
        tif_file: 人口TIF文件路径
        config: 分析配置
        
    Returns:
        (统计结果DataFrame, 详情列表)
    """
    if not RASTERIO_AVAILABLE:
        print("错误: rasterio未安装,无法执行人口分析")
        return pd.DataFrame(), []
    
    print(f"\n{'='*60}")
    print(f"开始分析: {config.name}")
    print(f"缓冲区: {config.buffer_distance}米")
    print(f"人口数据: {tif_file}")
    print(f"{'='*60}")
    
    # 打开TIF文件
    try:
        with rasterio.open(tif_file) as src:
            print(f"TIF信息: {src.width}x{src.height}, CRS: {src.crs}")
            
            # 初始化统计数据
            summary_data = {'管线ID': [], '人口数量': []}
            details = []
            
            # 遍历每条管线
            total_pipelines = len(pipelines_gdf)
            for idx, pipeline in pipelines_gdf.iterrows():
                if idx % 50 == 0:
                    print(f"处理进度: {idx + 1}/{total_pipelines}")
                
                # 优先使用id字段,其次OBJECTID,最后使用索引
                pipeline_id = pipeline.get('id', pipeline.get('OBJECTID', idx))
                summary_data['管线ID'].append(pipeline_id)
                
                try:
                    # 创建缓冲区
                    buffer = create_buffer(
                        pipeline.geometry,
                        config.buffer_distance,
                        config.is_ring,
                        config.inner_distance
                    )
                    
                    # 确保缓冲区与TIF坐标系一致
                    buffer_gdf = gpd.GeoDataFrame([{'geometry': buffer}], crs=pipelines_gdf.crs)
                    if buffer_gdf.crs != src.crs:
                        buffer_gdf = buffer_gdf.to_crs(src.crs)
                    
                    buffer_geom = buffer_gdf.geometry.iloc[0]
                    
                    # 裁剪栅格
                    try:
                        out_image, out_transform = mask(src, [buffer_geom], crop=True, nodata=0)
                        
                        # 计算人口总数(排除nodata值)
                        population = np.sum(out_image[out_image > 0])
                        population = int(population) if not np.isnan(population) else 0
                        
                        summary_data['人口数量'].append(population)
                        
                        # 记录详情(人口分析的详情就是统计值)
                        if population > 0:
                            details.append({
                                '管线ID': pipeline_id,
                                '人口数量': population,
                                '缓冲区面积_平方米': buffer.area
                            })
                    
                    except ValueError as e:
                        # 缓冲区可能在栅格范围外
                        print(f"  警告: 管线 {pipeline_id} 的缓冲区超出栅格范围")
                        summary_data['人口数量'].append(0)
                
                except Exception as e:
                    print(f"处理管线 {pipeline_id} 时出错: {e}")
                    summary_data['人口数量'].append(0)
            
            # 转换为DataFrame
            summary_df = pd.DataFrame(summary_data)
            
            # 输出统计信息
            print(f"\n处理完成! 共处理 {total_pipelines} 条管线")
            print(f"总人口数: {summary_df['人口数量'].sum():.0f} 人")
            print(f"有人口的管线: {(summary_df['人口数量'] > 0).sum()} 条")
            print(f"平均人口数: {summary_df['人口数量'].mean():.2f} 人/管线")
            
            return summary_df, details
    
    except Exception as e:
        print(f"错误: 无法打开TIF文件 {tif_file} - {e}")
        return pd.DataFrame(), []


def analyze_pipeline_buffer(pipelines_gdf: gpd.GeoDataFrame, 
                            poi_data_dict: Dict[str, gpd.GeoDataFrame],
                            config: AnalysisConfig,
                            task_name: str = "") -> tuple:
    """
    执行管线缓冲区分析
    
    Args:
        pipelines_gdf: 管线GeoDataFrame
        poi_data_dict: POI数据字典 {类别名: GeoDataFrame}
        config: 分析配置
        task_name: 任务名称（用于特殊处理）
        
    Returns:
        (统计结果DataFrame, 详情列表)
    """
    print(f"\n{'='*60}")
    print(f"开始分析: {config.name}")
    print(f"缓冲区: {config.buffer_distance}米" + 
          (f" (环形: {config.inner_distance}-{config.buffer_distance}米)" if config.is_ring else ""))
    print(f"{'='*60}")
    
    # 检查是否有子类别(用于各类专题管线等有子分类的情况)
    has_subcategory = False
    subcategory_columns = {}
    for category, poi_gdf in poi_data_dict.items():
        if '子类别' in poi_gdf.columns:
            has_subcategory = True
            # 获取该类别下的所有子类别
            subcategories = poi_gdf['子类别'].unique()
            for subcat in subcategories:
                if subcat and str(subcat) != 'nan':
                    subcategory_columns[f'{subcat}数量'] = category
    
    # 初始化统计字段
    summary_data = {'管线ID': []}
    
    # 针对"各类专题管线"使用距离分段统计
    is_pipeline_task = (task_name == "各类专题管线")
    
    if is_pipeline_task:
        # 距离分段统计字段
        summary_data['15m内无相邻管道及地下闸室'] = []
        summary_data['距离相邻管道及地下闸室距离为12.5-15m'] = []
        summary_data['距离相邻管道及地下闸室距离为8-12.5m'] = []
        summary_data['距离相邻管道及地下闸室距离为4-8m'] = []
        summary_data['距离相邻管道及地下闸室距离为1-4m'] = []
        summary_data['距离相邻管道及地下闸室距离<1m'] = []
    elif has_subcategory and subcategory_columns:
        # 如果有子类别,使用子类别作为列名
        for subcat_col in subcategory_columns.keys():
            summary_data[subcat_col] = []
    else:
        # 否则使用类别名
        for category in poi_data_dict.keys():
            summary_data[f'{category}数量'] = []
    
    # 详情记录
    details = []
    
    # 遍历每条管线
    total_pipelines = len(pipelines_gdf)
    for idx, pipeline in pipelines_gdf.iterrows():
        if idx % 50 == 0:
            print(f"处理进度: {idx + 1}/{total_pipelines}")
        
        # 优先使用id字段,其次OBJECTID,最后使用索引
        pipeline_id = pipeline.get('id', pipeline.get('OBJECTID', idx))
        summary_data['管线ID'].append(pipeline_id)
        
        try:
            # 创建缓冲区
            buffer = create_buffer(
                pipeline.geometry, 
                config.buffer_distance,
                config.is_ring,
                config.inner_distance
            )
            
            # 针对"各类专题管线"任务的特殊处理
            if is_pipeline_task:
                # 距离分段计数器
                distance_counts = {
                    '<1m': 0,
                    '1-4m': 0,
                    '4-8m': 0,
                    '8-12.5m': 0,
                    '12.5-15m': 0
                }
                
                # 对每个类别进行统计
                for category, poi_gdf in poi_data_dict.items():
                    # 使用空间索引优化
                    if hasattr(poi_gdf, 'sindex') and poi_gdf.sindex is not None:
                        possible_matches_index = list(poi_gdf.sindex.intersection(buffer.bounds))
                        possible_matches = poi_gdf.iloc[possible_matches_index]
                        matched = possible_matches[possible_matches.geometry.intersects(buffer)]
                    else:
                        matched = poi_gdf[poi_gdf.geometry.intersects(buffer)]
                    
                    # 计算距离并分段统计
                    for _, poi in matched.iterrows():
                        # 计算管线到管线的距离
                        distance = pipeline.geometry.distance(poi.geometry)
                        
                        # 距离分段
                        if distance < 1:
                            distance_counts['<1m'] += 1
                        elif distance < 4:
                            distance_counts['1-4m'] += 1
                        elif distance < 8:
                            distance_counts['4-8m'] += 1
                        elif distance < 12.5:
                            distance_counts['8-12.5m'] += 1
                        elif distance <= 15:
                            distance_counts['12.5-15m'] += 1
                        
                        # 记录详情（只保留3个字段）
                        details.append({
                            '管线ID': pipeline_id,
                            '子类别': poi.get('子类别', ''),
                            '距离': round(distance, 2)
                        })
                
                # 填充摘要数据
                total_count = sum(distance_counts.values())
                if total_count == 0:
                    # 15m内无相邻管道
                    summary_data['15m内无相邻管道及地下闸室'].append(0)
                else:
                    summary_data['15m内无相邻管道及地下闸室'].append('')
                
                summary_data['距离相邻管道及地下闸室距离<1m'].append(distance_counts['<1m'])
                summary_data['距离相邻管道及地下闸室距离为1-4m'].append(distance_counts['1-4m'])
                summary_data['距离相邻管道及地下闸室距离为4-8m'].append(distance_counts['4-8m'])
                summary_data['距离相邻管道及地下闸室距离为8-12.5m'].append(distance_counts['8-12.5m'])
                summary_data['距离相邻管道及地下闸室距离为12.5-15m'].append(distance_counts['12.5-15m'])
            
            else:
                # 原有的POI分析逻辑
                # 对每个类别进行统计
                for category, poi_gdf in poi_data_dict.items():
                    # 使用空间索引优化
                    if hasattr(poi_gdf, 'sindex') and poi_gdf.sindex is not None:
                        possible_matches_index = list(poi_gdf.sindex.intersection(buffer.bounds))
                        possible_matches = poi_gdf.iloc[possible_matches_index]
                        matched = possible_matches[possible_matches.geometry.intersects(buffer)]
                    else:
                        matched = poi_gdf[poi_gdf.geometry.intersects(buffer)]
                    
                    # 如果有子类别,按子类别分别统计
                    if has_subcategory and subcategory_columns and '子类别' in matched.columns:
                        # 按子类别分组统计
                        subcat_counts = matched['子类别'].value_counts().to_dict()
                        for subcat_col in subcategory_columns.keys():
                            if subcategory_columns[subcat_col] == category:
                                subcat_name = subcat_col.replace('数量', '')
                                count = subcat_counts.get(subcat_name, 0)
                                summary_data[subcat_col].append(count)
                    else:
                        count = len(matched)
                        summary_data[f'{category}数量'].append(count)
                    
                    # 记录详情
                    for _, poi in matched.iterrows():
                        details.append({
                            '管线ID': pipeline_id,
                            '类别': category,
                            '子类别': poi.get('子类别', ''),
                            'name': poi.get('name', ''),
                            'address': poi.get('address', ''),
                            '行业大': poi.get('行业大', ''),
                            '行业中': poi.get('行业中', ''),
                            '行业小': poi.get('行业小', ''),
                            'geometry': poi.geometry
                        })
        
        except Exception as e:
            print(f"处理管线 {pipeline_id} 时出错: {e}")
            # 填充0
            if is_pipeline_task:
                summary_data['15m内无相邻管道及地下闸室'].append(0)
                summary_data['距离相邻管道及地下闸室距离<1m'].append(0)
                summary_data['距离相邻管道及地下闸室距离为1-4m'].append(0)
                summary_data['距离相邻管道及地下闸室距离为4-8m'].append(0)
                summary_data['距离相邻管道及地下闸室距离为8-12.5m'].append(0)
                summary_data['距离相邻管道及地下闸室距离为12.5-15m'].append(0)
            elif has_subcategory and subcategory_columns:
                for subcat_col in subcategory_columns.keys():
                    if len(summary_data[subcat_col]) < len(summary_data['管线ID']):
                        summary_data[subcat_col].append(0)
            else:
                for category in poi_data_dict.keys():
                    if len(summary_data[f'{category}数量']) < len(summary_data['管线ID']):
                        summary_data[f'{category}数量'].append(0)
    
    # 转换为DataFrame
    summary_df = pd.DataFrame(summary_data)
    
    # 输出统计信息
    print(f"\n处理完成! 共处理 {total_pipelines} 条管线")
    print(f"匹配详情总数: {len(details)} 条")
    
    # 输出统计(根据任务类型决定输出格式)
    if is_pipeline_task:
        # 各类专题管线的距离分段统计
        print(f"  15m内无相邻管道: {(summary_df['15m内无相邻管道及地下闸室'] == 0).sum()} 条管线")
        print(f"  距离<1m: {summary_df['距离相邻管道及地下闸室距离<1m'].sum()} 个")
        print(f"  距离1-4m: {summary_df['距离相邻管道及地下闸室距离为1-4m'].sum()} 个")
        print(f"  距离4-8m: {summary_df['距离相邻管道及地下闸室距离为4-8m'].sum()} 个")
        print(f"  距离8-12.5m: {summary_df['距离相邻管道及地下闸室距离为8-12.5m'].sum()} 个")
        print(f"  距离12.5-15m: {summary_df['距离相邻管道及地下闸室距离为12.5-15m'].sum()} 个")
    elif has_subcategory and subcategory_columns:
        for subcat_col in subcategory_columns.keys():
            total = summary_df[subcat_col].sum()
            affected = (summary_df[subcat_col] > 0).sum()
            subcat_name = subcat_col.replace('数量', '')
            print(f"  {subcat_name}: 总数{total}个, 影响{affected}条管线")
    else:
        for category in poi_data_dict.keys():
            total = summary_df[f'{category}数量'].sum()
            affected = (summary_df[f'{category}数量'] > 0).sum()
            print(f"  {category}: 总数{total}个, 影响{affected}条管线")
    
    return summary_df, details


# ==================== 输出模块 ====================

def save_to_excel(summary_df: pd.DataFrame, details: List[Dict], 
                 output_path: str, task_name: str):
    """
    保存为Excel文件(包含摘要和详情两个sheet)
    
    Args:
        summary_df: 摘要DataFrame
        details: 详情列表
        output_path: 输出路径
        task_name: 任务名称
    """
    excel_file = Path(output_path) / f"{task_name}_摘要_详情.xlsx"
    
    # 准备详情DataFrame(移除geometry列)
    details_data = []
    for detail in details:
        detail_copy = detail.copy()
        detail_copy.pop('geometry', None)
        details_data.append(detail_copy)
    
    details_df = pd.DataFrame(details_data) if details_data else pd.DataFrame()
    
    # 写入Excel
    with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
        summary_df.to_excel(writer, sheet_name='摘要', index=False)
        if not details_df.empty:
            details_df.to_excel(writer, sheet_name='详情', index=False)
    
    print(f"Excel已保存: {excel_file}")


def save_to_shapefile(details: List[Dict], output_path: str, task_name: str, 
                     original_crs: CRS):
    """
    保存为Shapefile
    
    Args:
        details: 详情列表(包含geometry)
        output_path: 输出路径
        task_name: 任务名称
        original_crs: 原始坐标系
    """
    if not details:
        print("无详情数据,跳过Shapefile输出")
        return
    
    shp_file = Path(output_path) / f"{task_name}_详情.shp"
    
    # 创建GeoDataFrame,需要从details中提取第一个geometry的CRS
    # 因为details中的geometry来自POI数据,已经转换为投影坐标系
    gdf = gpd.GeoDataFrame(details, geometry='geometry')
    
    # 设置当前坐标系(投影坐标系EPSG:4527)
    if gdf.crs is None:
        gdf.set_crs(epsg=4527, inplace=True)
    
    # 转换回原始坐标系(通常是4490)
    if gdf.crs != original_crs:
        gdf = gdf.to_crs(original_crs)
    
    # Shapefile字段名限制为10个字符,需要重命名
    gdf = gdf.rename(columns={
        '管线ID': 'PIPE_ID',
        '类别': 'CATEGORY',
        '子类别': 'SUBCATE',
        'name': 'NAME',
        'address': 'ADDRESS',
        '行业大': 'IND_L1',
        '行业中': 'IND_L2',
        '行业小': 'IND_L3'
    })
    
    # 保存
    gdf.to_file(shp_file, encoding='utf-8')
    print(f"Shapefile已保存: {shp_file}")


def save_summary_excel(all_summaries: Dict[str, pd.DataFrame], output_dir: str):
    """
    保存所有任务的摘要到一个总表Excel文件
    
    Args:
        all_summaries: 所有任务的摘要字典 {任务名称: 摘要DataFrame}
        output_dir: 输出目录
    """
    summary_file = Path(output_dir) / OUTPUT_SUMMARY_EXCEL
    
    print(f"\n{'='*80}")
    print(f"正在生成汇总总表: {summary_file.name}")
    print(f"{'='*80}")
    
    # 写入Excel,每个任务一个sheet页
    with pd.ExcelWriter(summary_file, engine='openpyxl') as writer:
        for task_name, summary_df in all_summaries.items():
            # 截断sheet名称(Excel限制31个字符)
            sheet_name = task_name[:31] if len(task_name) > 31 else task_name
            summary_df.to_excel(writer, sheet_name=sheet_name, index=False)
            print(f"  ✅ 已添加sheet: '{sheet_name}' ({len(summary_df)} 行)")
    
    print(f"\n🎉 汇总总表已保存: {summary_file}")
    print(f"   包含 {len(all_summaries)} 个任务的摘要数据")


# ==================== 主函数 ====================

def main():
    """
    主函数 - 执行所有分析任务并生成汇总总表
    """
    print("="*80)
    print("管线缓冲区多类型分析系统 V2")
    print("="*80)
    
    # 检查输入文件
    if not Path(INPUT_PIPELINE_FILE).exists():
        print(f"\n❌ 错误: 找不到管线文件 '{INPUT_PIPELINE_FILE}'")
        print("   请修改脚本开头的 INPUT_PIPELINE_FILE 配置")
        return
    
    # 加载管线数据
    pipelines_gdf = load_pipeline_data(INPUT_PIPELINE_FILE)
    original_crs = CRS.from_epsg(4490)  # 保存原始坐标系用于输出
    
    # 创建输出目录
    output_base = Path(OUTPUT_BASE_DIR)
    output_base.mkdir(exist_ok=True)
    
    # 存储所有任务的摘要结果
    all_summaries = {}
    
    # 执行每个分析任务
    for config in ANALYSIS_TASKS:
        print(f"\n{'#'*80}")
        print(f"任务: {config.name}")
        print(f"{'#'*80}")
        
        # 判断是否为人口分析任务
        if config.is_population:
            # 人口分析任务
            print(f"\n查找人口TIF文件...")
            tif_files = list((Path(DATA_BASE_DIR) / "人口").glob("*.tif"))
            
            if not tif_files:
                print(f"警告: 未找到人口TIF文件,跳过任务 '{config.name}'")
                continue
            
            tif_file = str(tif_files[0])
            print(f"找到TIF文件: {tif_file}")
            
            # 执行人口分析
            summary_df, details = analyze_population_buffer(
                pipelines_gdf, tif_file, config
            )
            
            if summary_df.empty:
                print(f"警告: 任务 '{config.name}' 分析失败,跳过")
                continue
            
            # 保存到任务专属文件夹
            output_path = output_base / config.output_folder
            output_path.mkdir(parents=True, exist_ok=True)
            
            print(f"\n保存结果到: {output_path}")
            save_to_excel(summary_df, details, str(output_path), config.name)
            
            # 添加到汇总
            all_summaries[config.name] = summary_df
            
            print(f"\n任务 '{config.name}' 完成!")
        
        else:
            # POI分析任务
            print(f"\n加载POI数据...")
            poi_data_dict = {}
            
            for data_folder in config.data_folders:
                poi_gdf = load_poi_data(data_folder)
                
                if poi_gdf is not None:
                    # 转换坐标系以匹配管线
                    if poi_gdf.crs != pipelines_gdf.crs:
                        poi_gdf = poi_gdf.to_crs(pipelines_gdf.crs)
                    
                    poi_data_dict[data_folder] = poi_gdf
            
            if not poi_data_dict:
                print(f"警告: 任务 '{config.name}' 没有可用的POI数据,跳过")
                continue
            
            # 执行分析
            summary_df, details = analyze_pipeline_buffer(
                pipelines_gdf, poi_data_dict, config, task_name=config.name
            )
            
            # 保存到任务专属文件夹
            output_path = output_base / config.output_folder
            output_path.mkdir(parents=True, exist_ok=True)
            
            print(f"\n保存结果到: {output_path}")
            save_to_excel(summary_df, details, str(output_path), config.name)
            
            # 各类专题管线不输出Shapefile
            if config.name != "各类专题管线":
                save_to_shapefile(details, str(output_path), config.name, original_crs)
            
            # 添加到汇总
            all_summaries[config.name] = summary_df
            
            print(f"\n任务 '{config.name}' 完成!")
    
    # 生成汇总总表
    if all_summaries:
        save_summary_excel(all_summaries, str(output_base))
    else:
        print("\n⚠️  警告: 没有成功完成的任务,无法生成汇总总表")
    
    print(f"\n{'='*80}")
    print("所有分析任务完成!")
    print(f"{'='*80}")
    print(f"\n📁 输出目录: {output_base.absolute()}")
    print(f"   - 各任务结果保存在对应的子文件夹中")
    print(f"   - 汇总总表: {OUTPUT_SUMMARY_EXCEL}")


if __name__ == "__main__":
    main()

