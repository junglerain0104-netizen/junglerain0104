#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
燃气管线缓冲区分析集成脚本
- 无需命令行参数，直接在代码中配置
- 执行缓冲区分析
- 自动合并分析结果到一个多sheet的Excel文件
- 包含管线基本信息和所有分析结果
"""

import json
import os
import sys
from pathlib import Path
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, PatternFill, Alignment
from copy import copy
from typing import List, Optional

# 导入缓冲区分析功能
from pipeline_buffer_analysis import (
    ANALYSIS_TASKS, AnalysisConfig, load_pipeline_data,
    load_poi_data, analyze_pipeline_buffer, analyze_population_buffer,
    save_to_excel, save_to_shapefile
)


# ==================== 用户配置区域 ====================

# 输入文件
INPUT_JSON = "曲靖燃气管线_已匹配管段组.json"

# 输出目录
OUTPUT_BASE_DIR = "output_ranqi"

# 最终合并的Excel文件名
FINAL_EXCEL_NAME = "曲靖燃气管线_完整分析结果.xlsx"

# 要执行的分析任务（留空则执行所有任务，或者指定任务名称列表）
SELECTED_TASKS = [
    "附近重点危险源",
    "附近重点防护目标",
    "附近重点防护目标200-500",
    "建筑物",
    "建筑物15",
    "各类专题管线",
    # "人口数量",  # 如果有人口TIF文件可以启用
]

# ==================== 配置结束 ====================


def create_base_excel_from_json(json_path: str, output_path: str) -> str:
    """
    从JSON创建基础Excel文件（包含管线基本信息）
    
    Args:
        json_path: 输入JSON文件路径
        output_path: 输出Excel文件路径
        
    Returns:
        str: 创建的Excel文件路径
    """
    print(f"\n{'='*70}")
    print("创建基础Excel文件")
    print(f"{'='*70}")
    
    # 读取JSON
    print(f"读取JSON: {json_path}")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    features = data.get('features', [])
    print(f"管线数量: {len(features)}")
    
    if not features:
        raise ValueError("JSON文件中没有要素")
    
    # 提取所有properties到DataFrame
    records = []
    for feat in features:
        properties = feat.get('properties', {})
        
        # 添加ID（优先使用feature的id，其次是properties中的id）
        feat_id = feat.get('id') or properties.get('id')
        record = {'id': feat_id}
        
        # 添加所有properties
        record.update(properties)
        
        records.append(record)
    
    df = pd.DataFrame(records)
    
    # 调整列顺序：id放在最前面
    if 'id' in df.columns:
        cols = ['id'] + [col for col in df.columns if col != 'id']
        df = df[cols]
    
    print(f"字段数量: {len(df.columns)}")
    print(f"记录数量: {len(df)}")
    
    # 保存为Excel
    print(f"保存基础Excel: {output_path}")
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='管线信息', index=False)
    
    print(f"✓ 基础Excel创建完成")
    
    return output_path


def find_column_index(sheet, column_name):
    """查找列名对应的列索引"""
    if sheet.max_row == 0:
        return None
    
    for cell in sheet[1]:
        if cell.value and str(cell.value).strip() == column_name:
            return cell.column
    
    return None


def copy_cell_style(source_cell, target_cell):
    """复制单元格样式"""
    if source_cell.has_style:
        target_cell.font = copy(source_cell.font)
        target_cell.border = copy(source_cell.border)
        target_cell.fill = copy(source_cell.fill)
        target_cell.number_format = copy(source_cell.number_format)
        target_cell.protection = copy(source_cell.protection)
        target_cell.alignment = copy(source_cell.alignment)


def merge_summary_to_base(base_sheet, summary_file: Path, task_name: str):
    """
    将一个摘要文件的数据合并到基础sheet
    
    Args:
        base_sheet: 基础工作表对象
        summary_file: 摘要Excel文件路径
        task_name: 任务名称（用于列标题）
    """
    print(f"  - 合并: {task_name}")
    
    # 读取摘要文件
    try:
        summary_wb = load_workbook(summary_file, data_only=False)
        summary_sheet = summary_wb['摘要']
    except Exception as e:
        print(f"    ! 读取失败: {e}")
        return
    
    # 找到基础sheet的id列
    base_id_col = find_column_index(base_sheet, "id")
    if base_id_col is None:
        print("    ! 错误: 基础sheet中未找到'id'列")
        return
    
    # 建立ID到行号的映射
    id_to_row = {}
    max_row = base_sheet.max_row
    for row_idx in range(2, max_row + 1):
        cell_value = base_sheet.cell(row=row_idx, column=base_id_col).value
        if cell_value:
            id_to_row[str(cell_value)] = row_idx
    
    # 找到摘要sheet的管线ID列
    summary_id_col = find_column_index(summary_sheet, "管线ID")
    if summary_id_col is None:
        print("    ! 摘要文件中未找到'管线ID'列")
        return
    
    # 当前写入列位置
    current_col = base_sheet.max_column + 1
    
    # 添加任务名称标题列
    title_col = current_col
    title_cell = base_sheet.cell(row=1, column=title_col)
    title_cell.value = task_name
    
    # 合并标题列
    if max_row > 1:
        base_sheet.merge_cells(
            start_row=1, start_column=title_col,
            end_row=max_row, end_column=title_col
        )
    
    # 设置标题样式
    title_cell.font = Font(bold=True, size=11)
    title_cell.alignment = Alignment(horizontal='center', vertical='center')
    title_cell.fill = PatternFill(start_color='E0E0E0', end_color='E0E0E0', fill_type='solid')
    base_sheet.column_dimensions[get_column_letter(title_col)].width = 15
    
    current_col += 1
    
    # 获取摘要数据列（排除管线ID）
    header_row = list(summary_sheet[1])
    data_columns = []
    for cell in header_row:
        if cell.column != summary_id_col:
            data_columns.append((cell.column, cell.value))
    
    # 复制数据列表头
    for idx, (src_col, col_name) in enumerate(data_columns):
        target_col = current_col + idx
        header_cell = base_sheet.cell(row=1, column=target_col)
        header_cell.value = col_name
        
        # 复制表头样式
        src_header_cell = summary_sheet.cell(row=1, column=src_col)
        copy_cell_style(src_header_cell, header_cell)
        
        # 复制列宽
        src_col_letter = get_column_letter(src_col)
        target_col_letter = get_column_letter(target_col)
        if src_col_letter in summary_sheet.column_dimensions:
            base_sheet.column_dimensions[target_col_letter].width = \
                summary_sheet.column_dimensions[src_col_letter].width
    
    # 合并数据
    matched_count = 0
    for row_idx in range(2, summary_sheet.max_row + 1):
        pipeline_id = summary_sheet.cell(row=row_idx, column=summary_id_col).value
        pipeline_id_str = str(pipeline_id) if pipeline_id else None
        
        if pipeline_id_str and pipeline_id_str in id_to_row:
            target_row = id_to_row[pipeline_id_str]
            matched_count += 1
            
            # 复制数据
            for idx, (src_col, _) in enumerate(data_columns):
                src_cell = summary_sheet.cell(row=row_idx, column=src_col)
                target_col = current_col + idx
                target_cell = base_sheet.cell(row=target_row, column=target_col)
                
                target_cell.value = src_cell.value
                copy_cell_style(src_cell, target_cell)
    
    print(f"    ✓ 匹配成功: {matched_count}/{summary_sheet.max_row - 1} 条")
    
    summary_wb.close()


def copy_worksheet(source_sheet, target_workbook, new_sheet_name):
    """复制工作表到目标工作簿"""
    target_sheet = target_workbook.create_sheet(title=new_sheet_name)
    
    # 复制列宽
    for col_letter in source_sheet.column_dimensions:
        if col_letter in source_sheet.column_dimensions:
            target_sheet.column_dimensions[col_letter].width = \
                source_sheet.column_dimensions[col_letter].width
    
    # 复制行高
    for row_num in source_sheet.row_dimensions:
        if row_num in source_sheet.row_dimensions:
            target_sheet.row_dimensions[row_num].height = \
                source_sheet.row_dimensions[row_num].height
    
    # 复制单元格
    for row in source_sheet.iter_rows():
        for cell in row:
            target_cell = target_sheet[cell.coordinate]
            target_cell.value = cell.value
            copy_cell_style(cell, target_cell)
    
    # 复制合并单元格
    for merged_cell_range in source_sheet.merged_cells.ranges:
        target_sheet.merge_cells(str(merged_cell_range))
    
    return target_sheet


def merge_all_results(base_excel_path: str, output_dir: Path, final_excel_path: str):
    """
    合并所有分析结果到一个Excel文件
    
    Args:
        base_excel_path: 基础Excel文件路径
        output_dir: 分析结果所在目录
        final_excel_path: 最终输出Excel路径
    """
    print(f"\n{'='*70}")
    print("合并所有分析结果")
    print(f"{'='*70}")
    
    # 打开基础Excel
    print(f"读取基础Excel: {base_excel_path}")
    base_wb = load_workbook(base_excel_path, data_only=False)
    base_sheet = base_wb[base_wb.sheetnames[0]]
    
    # 查找所有摘要文件
    print(f"\n扫描分析结果目录: {output_dir}")
    summary_files = list(output_dir.glob("*/*_摘要_详情.xlsx"))
    print(f"找到 {len(summary_files)} 个分析结果文件")
    
    if not summary_files:
        print("警告: 没有找到分析结果文件")
        base_wb.save(final_excel_path)
        base_wb.close()
        return
    
    # 合并所有摘要到基础sheet
    print(f"\n开始合并摘要数据...")
    for summary_file in summary_files:
        # 从文件名提取任务名称
        task_name = summary_file.stem.replace("_摘要_详情", "")
        merge_summary_to_base(base_sheet, summary_file, task_name)
    
    # 创建新工作簿（用于包含详情sheet）
    print(f"\n创建最终Excel文件...")
    final_wb = Workbook()
    final_wb.remove(final_wb.active)
    
    # 复制合并后的基础sheet为第一个sheet
    print("  - 复制管线信息汇总sheet")
    copy_worksheet(base_sheet, final_wb, "管线信息汇总")
    
    # 复制所有详情sheet
    print("  - 复制详情sheets")
    for summary_file in summary_files:
        try:
            task_name = summary_file.stem.replace("_摘要_详情", "")
            summary_wb = load_workbook(summary_file, data_only=False)
            
            # 复制详情sheet
            if "详情" in summary_wb.sheetnames:
                detail_sheet = summary_wb["详情"]
                copy_worksheet(detail_sheet, final_wb, f"{task_name}_详情")
                print(f"    ✓ {task_name}_详情")
            
            summary_wb.close()
        except Exception as e:
            print(f"    ! 复制详情sheet失败 ({task_name}): {e}")
    
    # 保存最终文件
    print(f"\n保存最终Excel: {final_excel_path}")
    final_wb.save(final_excel_path)
    final_wb.close()
    base_wb.close()
    
    print(f"✓ 合并完成")
    print(f"  - 总sheet数: {len(final_wb.sheetnames)}")


def run_buffer_analysis(input_json: str, output_dir: str, selected_tasks: List[str] = None):
    """
    执行缓冲区分析
    
    Args:
        input_json: 输入JSON文件路径
        output_dir: 输出目录
        selected_tasks: 要执行的任务名称列表（None表示全部）
    """
    print(f"\n{'='*70}")
    print("执行缓冲区分析")
    print(f"{'='*70}")
    
    # 加载管线数据
    pipelines_gdf = load_pipeline_data(input_json)
    
    # 筛选任务
    tasks = ANALYSIS_TASKS
    if selected_tasks:
        tasks = [t for t in ANALYSIS_TASKS if t.name in selected_tasks]
        print(f"选择执行 {len(tasks)} 个任务: {[t.name for t in tasks]}")
    else:
        print(f"执行所有 {len(tasks)} 个任务")
    
    # 执行每个分析任务
    for config in tasks:
        print(f"\n{'#'*70}")
        print(f"任务: {config.name}")
        print(f"{'#'*70}")
        
        # 判断是否为人口分析任务
        if config.is_population:
            print(f"\n查找人口TIF文件...")
            tif_files = list(Path("data/人口").glob("*.tif"))
            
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
            
            # 保存结果
            output_path = Path(output_dir) / config.output_folder
            output_path.mkdir(parents=True, exist_ok=True)
            
            print(f"\n保存结果到: {output_path}")
            save_to_excel(summary_df, details, str(output_path), config.name)
            
            print(f"\n任务 '{config.name}' 完成!")
        
        else:
            # POI分析任务
            print(f"\n加载POI数据...")
            poi_data_dict = {}
            
            for data_folder in config.data_folders:
                poi_gdf = load_poi_data(data_folder)
                
                if poi_gdf is not None:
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
            
            # 保存结果
            output_path = Path(output_dir) / config.output_folder
            output_path.mkdir(parents=True, exist_ok=True)
            
            print(f"\n保存结果到: {output_path}")
            save_to_excel(summary_df, details, str(output_path), config.name)
            
            # 各类专题管线不输出Shapefile
            if config.name != "各类专题管线":
                from pyproj import CRS
                original_crs = CRS.from_epsg(4490)
                save_to_shapefile(details, str(output_path), config.name, original_crs)
            
            print(f"\n任务 '{config.name}' 完成!")


def main():
    """主函数"""
    print("=" * 80)
    print("燃气管线缓冲区分析集成工具")
    print("=" * 80)
    
    # 检查输入文件
    input_path = Path(INPUT_JSON)
    if not input_path.exists():
        print(f"\n错误: 输入文件不存在: {INPUT_JSON}")
        return
    
    print(f"\n配置信息:")
    print(f"  输入文件: {INPUT_JSON}")
    print(f"  输出目录: {OUTPUT_BASE_DIR}")
    print(f"  最终Excel: {FINAL_EXCEL_NAME}")
    print(f"  分析任务: {len(SELECTED_TASKS) if SELECTED_TASKS else '全部'}")
    
    # 创建输出目录
    output_dir = Path(OUTPUT_BASE_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 步骤1: 创建基础Excel
    print(f"\n{'='*80}")
    print("步骤1: 创建基础Excel")
    print(f"{'='*80}")
    
    base_excel_path = output_dir / "基础信息.xlsx"
    try:
        create_base_excel_from_json(str(input_path), str(base_excel_path))
    except Exception as e:
        print(f"错误: 创建基础Excel失败 - {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 步骤2: 执行缓冲区分析
    print(f"\n{'='*80}")
    print("步骤2: 执行缓冲区分析")
    print(f"{'='*80}")
    
    try:
        run_buffer_analysis(
            str(input_path),
            str(output_dir),
            SELECTED_TASKS if SELECTED_TASKS else None
        )
    except Exception as e:
        print(f"错误: 缓冲区分析失败 - {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 步骤3: 合并所有结果
    print(f"\n{'='*80}")
    print("步骤3: 合并所有结果")
    print(f"{'='*80}")
    
    final_excel_path = output_dir / FINAL_EXCEL_NAME
    try:
        merge_all_results(str(base_excel_path), output_dir, str(final_excel_path))
    except Exception as e:
        print(f"错误: 合并结果失败 - {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 完成
    print(f"\n{'='*80}")
    print("全部完成！")
    print(f"{'='*80}")
    print(f"\n输出文件:")
    print(f"  1. 最终Excel: {final_excel_path}")
    print(f"  2. 详细结果: {output_dir}/各任务子目录/")
    print(f"\n{'='*80}\n")


if __name__ == "__main__":
    main()

