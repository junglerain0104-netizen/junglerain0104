#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
燃气管线分析完整工作流


处理流程：
1. 读取匹配后的管线JSON
2. 执行200m缓冲区分析 -> output_ranqi_200m
3. 执行50m缓冲区分析 -> output_ranqi_50m
4. 生成基础Excel（带ID）
5. 合并所有分析结果为多sheet Excel
"""

import json
import sys
import os
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font

# 导入缓冲区分析模块
try:
    import pipeline_buffer_analysis as analysis_200m
    import pipeline_buffer_analysis_50m as analysis_50m
except ImportError:
    print("错误：无法导入缓冲区分析模块")
    sys.exit(1)

# 导入Excel合并模块
try:
    from merge_excel_sheets import merge_excel_sheets
except ImportError:
    print("错误：无法导入Excel合并模块")
    sys.exit(1)


# === 用户可配置区域（修改这里即可） ===
# 输入文件（注意：应使用"已匹配管段组"JSON，它包含有几何信息的管线）
# 如果要分析所有471条管线，使用"曲靖燃气管线_所有信息.json"（但其中很多没有几何信息，无法做缓冲区分析）
INPUT_JSON = "曲靖燃气管线_所有信息.json"

# 输出目录
OUTPUT_DIR_200M = "output_ranqi_200m"
OUTPUT_DIR_50M = "output_ranqi_50m"

# 输出文件名
BASE_EXCEL_NAME = "曲靖燃气管线信息_基础表.xlsx"
FINAL_EXCEL_NAME = "曲靖燃气管线信息_完整分析.xlsx"
# === 配置结束 ===


def create_base_excel(json_file: str, output_file: str) -> bool:
    """
    从JSON创建基础Excel文件（包含所有属性和id列）
    
    Args:
        json_file: 输入JSON文件路径
        output_file: 输出Excel文件路径
    
    Returns:
        bool: 是否成功
    """
    print(f"\n[步骤1] 创建基础Excel文件...")
    print(f"  输入: {json_file}")
    print(f"  输出: {output_file}")
    
    try:
        # 读取JSON
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        features = data.get('features', [])
        if not features:
            print("  错误：JSON中没有features")
            return False
        
        print(f"  找到 {len(features)} 条记录")
        
        # 提取数据
        rows = []
        for feature in features:
            feat_id = feature.get('id', '')
            properties = feature.get('properties', {})
            
            # 构建行数据
            row = {'id': feat_id}
            row.update(properties)
            rows.append(row)
        
        # 创建DataFrame
        df = pd.DataFrame(rows)
        
        # 确保id列在最前面
        cols = df.columns.tolist()
        if 'id' in cols:
            cols.remove('id')
            cols.insert(0, 'id')
            df = df[cols]
        
        # 保存Excel
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='管线信息', index=False)
            
            # 设置表头样式
            workbook = writer.book
            worksheet = writer.sheets['管线信息']
            
            # 加粗表头
            for cell in worksheet[1]:
                cell.font = Font(bold=True)
            
            # 自动调整列宽
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                
                for cell in column:
                    try:
                        if cell.value:
                            max_length = max(max_length, len(str(cell.value)))
                    except:
                        pass
                
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width
        
        print(f"  成功创建基础Excel: {len(df)} 行 x {len(df.columns)} 列")
        return True
    
    except Exception as e:
        print(f"  错误：创建基础Excel失败 - {e}")
        import traceback
        traceback.print_exc()
        return False


def run_buffer_analysis_200m(json_file: str, output_dir: str) -> bool:
    """
    执行200m缓冲区分析
    
    Args:
        json_file: 输入JSON文件
        output_dir: 输出目录
    
    Returns:
        bool: 是否成功
    """
    print(f"\n[步骤2] 执行200m缓冲区分析...")
    print(f"  输入: {json_file}")
    print(f"  输出目录: {output_dir}")
    
    try:
        # 执行分析（输出到默认的output目录）
        analysis_200m.main(json_file)
        
        # 移动output目录到指定目录
        import shutil
        default_output = Path("output")
        target_output = Path(output_dir)
        
        if default_output.exists():
            if target_output.exists():
                shutil.rmtree(target_output)
            shutil.move(str(default_output), str(target_output))
            print(f"  已将结果移动到: {output_dir}")
        
        print(f"  [成功] 200m缓冲区分析完成")
        return True
    
    except Exception as e:
        print(f"  [错误] 200m缓冲区分析失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_buffer_analysis_50m(json_file: str, output_dir: str) -> bool:
    """
    执行50m缓冲区分析
    
    Args:
        json_file: 输入JSON文件
        output_dir: 输出目录
    
    Returns:
        bool: 是否成功
    """
    print(f"\n[步骤3] 执行50m缓冲区分析...")
    print(f"  输入: {json_file}")
    print(f"  输出目录: {output_dir}")
    
    try:
        # 执行分析（输出到默认的output目录）
        analysis_50m.main(json_file)
        
        # 移动output目录到指定目录
        import shutil
        default_output = Path("output")
        target_output = Path(output_dir)
        
        if default_output.exists():
            if target_output.exists():
                shutil.rmtree(target_output)
            shutil.move(str(default_output), str(target_output))
            print(f"  已将结果移动到: {output_dir}")
        
        print(f"  [成功] 50m缓冲区分析完成")
        return True
    
    except Exception as e:
        print(f"  [错误] 50m缓冲区分析失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def merge_all_results(base_excel: str, output_dirs: list, final_output: str) -> bool:
    """
    合并所有分析结果
    
    Args:
        base_excel: 基础Excel文件
        output_dirs: 输出目录列表
        final_output: 最终输出文件
    
    Returns:
        bool: 是否成功
    """
    print(f"\n[步骤4] 合并所有分析结果...")
    print(f"  基础Excel: {base_excel}")
    print(f"  输出目录: {output_dirs}")
    print(f"  最终输出: {final_output}")
    
    try:
        # 收集所有Excel文件
        from merge_excel_sheets import find_excel_files, copy_worksheet, get_unique_sheet_name
        from merge_excel_sheets import merge_summaries_by_id, copy_cell_style
        from openpyxl import load_workbook, Workbook
        
        # 读取基础Excel
        print("\n  读取基础Excel...")
        original_wb = load_workbook(base_excel, data_only=False)
        original_first_sheet = original_wb[original_wb.sheetnames[0]]
        
        # 创建新工作簿
        new_wb = Workbook()
        new_wb.remove(new_wb.active)
        
        # 复制基础sheet
        print("  复制基础数据...")
        new_first_sheet = new_wb.create_sheet(title=original_first_sheet.title, index=0)
        
        for row in original_first_sheet.iter_rows():
            for cell in row:
                new_cell = new_first_sheet.cell(row=cell.row, column=cell.column)
                new_cell.value = cell.value
                copy_cell_style(cell, new_cell)
        
        # 复制列宽
        for col_letter in original_first_sheet.column_dimensions:
            if col_letter in original_first_sheet.column_dimensions:
                new_first_sheet.column_dimensions[col_letter].width = \
                    original_first_sheet.column_dimensions[col_letter].width
        
        # 复制行高
        for row_num in original_first_sheet.row_dimensions:
            if row_num in original_first_sheet.row_dimensions:
                new_first_sheet.row_dimensions[row_num].height = \
                    original_first_sheet.row_dimensions[row_num].height
        
        # 复制合并单元格
        for merged_cell_range in original_first_sheet.merged_cells.ranges:
            new_first_sheet.merge_cells(str(merged_cell_range))
        
        # 收集所有分析结果
        print("\n  收集分析结果...")
        summary_sheets_data = []
        total_sheets_copied = 0
        
        for output_dir in output_dirs:
            print(f"\n  处理目录: {output_dir}")
            source_files = find_excel_files(output_dir)
            
            if not source_files:
                print(f"    警告：未找到Excel文件")
                continue
            
            print(f"    找到 {len(source_files)} 个Excel文件")
            
            for source_file in source_files:
                try:
                    print(f"    处理: {source_file.name}")
                    source_wb = load_workbook(source_file, data_only=False)
                    
                    # 获取文件名前缀
                    file_prefix = source_file.stem.replace("_摘要_详情", "")
                    
                    # 添加目录前缀（区分200m和50m）
                    if "200m" in output_dir or "200M" in output_dir:
                        file_prefix = f"[200m]{file_prefix}"
                    elif "50m" in output_dir or "50M" in output_dir:
                        file_prefix = f"[50m]{file_prefix}"
                    
                    for sheet_name in source_wb.sheetnames:
                        source_sheet = source_wb[sheet_name]
                        
                        if sheet_name == "摘要":
                            # 收集摘要
                            print(f"      收集摘要: {file_prefix}")
                            summary_sheets_data.append((source_sheet, file_prefix))
                        else:
                            # 复制详情
                            if sheet_name == "Sheet" or sheet_name == "Sheet1":
                                new_name = file_prefix
                            else:
                                new_name = f"{file_prefix}_{sheet_name}"
                            
                            unique_name = get_unique_sheet_name(new_wb, new_name)
                            print(f"      复制详情: {unique_name}")
                            copy_worksheet(source_sheet, new_wb, unique_name)
                            total_sheets_copied += 1
                
                except Exception as e:
                    print(f"    错误：处理文件失败 - {e}")
        
        # 合并摘要数据
        print("\n  合并摘要数据到基础sheet...")
        if summary_sheets_data:
            merge_summaries_by_id(new_first_sheet, summary_sheets_data)
            print(f"    成功合并 {len(summary_sheets_data)} 个摘要")
        else:
            print("    警告：没有找到摘要数据")
        
        # 关闭所有工作簿
        print("\n  关闭源文件...")
        original_wb.close()
        
        # 如果目标文件已存在，先删除
        final_path = Path(final_output)
        if final_path.exists():
            try:
                final_path.unlink()
                print(f"  已删除旧文件: {final_output}")
            except Exception as e:
                print(f"  警告：无法删除旧文件: {e}")
        
        # 保存最终文件
        print(f"\n  保存最终文件: {final_output}")
        new_wb.save(final_output)
        new_wb.close()
        
        print(f"\n  [成功] 合并完成")
        print(f"    总工作表数: {len(new_wb.sheetnames)}")
        print(f"    摘要数: {len(summary_sheets_data)}")
        print(f"    详情sheet数: {total_sheets_copied}")
        
        return True
    
    except Exception as e:
        print(f"  [错误] 合并失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """主函数"""
    print("=" * 80)
    print("燃气管线分析完整工作流")
    print("=" * 80)
    print()
    print(f"输入文件: {INPUT_JSON}")
    print(f"200m输出目录: {OUTPUT_DIR_200M}")
    print(f"50m输出目录: {OUTPUT_DIR_50M}")
    print(f"最终输出: {FINAL_EXCEL_NAME}")
    print()
    
    # 检查输入文件
    if not Path(INPUT_JSON).exists():
        print(f"错误：输入文件不存在 - {INPUT_JSON}")
        sys.exit(1)
    
    # 创建输出目录
    Path(OUTPUT_DIR_200M).mkdir(parents=True, exist_ok=True)
    Path(OUTPUT_DIR_50M).mkdir(parents=True, exist_ok=True)
    
    # 步骤1：创建基础Excel
    if not create_base_excel(INPUT_JSON, BASE_EXCEL_NAME):
        print("\n错误：创建基础Excel失败，终止流程")
        sys.exit(1)
    
    # 步骤2：执行200m缓冲区分析
    if not run_buffer_analysis_200m(INPUT_JSON, OUTPUT_DIR_200M):
        print("\n错误：200m缓冲区分析失败，终止流程")
        sys.exit(1)
    
    # 步骤3：执行50m缓冲区分析
    if not run_buffer_analysis_50m(INPUT_JSON, OUTPUT_DIR_50M):
        print("\n错误：50m缓冲区分析失败，终止流程")
        sys.exit(1)
    
    # 步骤4：合并所有结果
    if not merge_all_results(
        BASE_EXCEL_NAME,
        [OUTPUT_DIR_200M, OUTPUT_DIR_50M],
        FINAL_EXCEL_NAME
    ):
        print("\n错误：合并结果失败，终止流程")
        sys.exit(1)
    
    # 完成
    print()
    print("=" * 80)
    print("工作流完成！")
    print("=" * 80)
    print(f"最终输出文件: {FINAL_EXCEL_NAME}")
    print()
    print("文件说明：")
    print(f"  - {BASE_EXCEL_NAME}: 基础管线信息表")
    print(f"  - {OUTPUT_DIR_200M}/: 200m缓冲区分析结果")
    print(f"  - {OUTPUT_DIR_50M}/: 50m缓冲区分析结果")
    print(f"  - {FINAL_EXCEL_NAME}: 完整分析结果（多sheet）")
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n发生错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

