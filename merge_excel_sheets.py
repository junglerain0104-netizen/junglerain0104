#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
合并Excel工作表脚本

将output目录下所有子目录中的Excel文件的工作表复制到马龙区管网信息_with_id.xlsx中
保留原有工作表，处理名称冲突
"""

import os
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, Border, Side, Alignment, PatternFill
from copy import copy


# === 用户可配置区域（修改这里即可） ===
# 目标Excel文件路径（包含管线基础信息和id列）
TARGET_FILE = "曲靖燃气管线合并后251227-with_id.xlsx"
# 源目录（分析结果所在目录，通常是output）
SOURCE_DIRECTORY = "output-燃气管线251227"
# === 配置结束 ===


def find_excel_files(directory):
    """
    递归查找指定目录下的所有Excel文件
    
    Args:
        directory: 要搜索的目录路径
        
    Returns:
        list: Excel文件路径列表
    """
    excel_files = []
    directory_path = Path(directory)
    
    if not directory_path.exists():
        print(f"警告：目录不存在 - {directory}")
        return excel_files
    
    # 递归查找所有.xlsx文件
    for file_path in directory_path.rglob("*.xlsx"):
        # 排除临时文件和隐藏文件
        if not file_path.name.startswith('~$') and not file_path.name.startswith('.'):
            excel_files.append(file_path)
    
    return excel_files


def get_unique_sheet_name(workbook, base_name, max_length=31):
    """
    生成唯一的工作表名称，避免冲突
    
    Args:
        workbook: 目标工作簿对象
        base_name: 基础名称
        max_length: Excel工作表名称最大长度限制
        
    Returns:
        str: 唯一的工作表名称
    """
    existing_names = workbook.sheetnames
    
    # 截断过长的名称
    if len(base_name) > max_length:
        base_name = base_name[:max_length]
    
    # 如果名称不冲突，直接返回
    if base_name not in existing_names:
        return base_name
    
    # 处理冲突：添加序号
    counter = 1
    while True:
        # 为序号预留空间
        suffix = f"_{counter}"
        max_base_length = max_length - len(suffix)
        new_name = base_name[:max_base_length] + suffix
        
        if new_name not in existing_names:
            return new_name
        
        counter += 1
        
        # 防止无限循环
        if counter > 1000:
            raise Exception(f"无法为工作表生成唯一名称: {base_name}")


def copy_cell_style(source_cell, target_cell):
    """
    复制单元格样式
    
    Args:
        source_cell: 源单元格
        target_cell: 目标单元格
    """
    if source_cell.has_style:
        target_cell.font = copy(source_cell.font)
        target_cell.border = copy(source_cell.border)
        target_cell.fill = copy(source_cell.fill)
        target_cell.number_format = copy(source_cell.number_format)
        target_cell.protection = copy(source_cell.protection)
        target_cell.alignment = copy(source_cell.alignment)


def copy_worksheet(source_sheet, target_workbook, new_sheet_name):
    """
    复制工作表到目标工作簿
    
    Args:
        source_sheet: 源工作表对象
        target_workbook: 目标工作簿对象
        new_sheet_name: 新工作表名称
        
    Returns:
        Worksheet: 新创建的工作表对象
    """
    # 创建新工作表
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
    
    # 复制单元格数据和样式
    for row in source_sheet.iter_rows():
        for cell in row:
            target_cell = target_sheet[cell.coordinate]
            
            # 复制值
            target_cell.value = cell.value
            
            # 复制样式
            copy_cell_style(cell, target_cell)
    
    # 复制合并单元格
    for merged_cell_range in source_sheet.merged_cells.ranges:
        target_sheet.merge_cells(str(merged_cell_range))
    
    return target_sheet


def find_column_index(sheet, column_name):
    """
    查找列名对应的列索引
    
    Args:
        sheet: 工作表对象
        column_name: 列名（如"id"、"管线ID"）
        
    Returns:
        int: 列索引（1-based），未找到返回None
    """
    if sheet.max_row == 0:
        return None
    
    # 在第一行查找列名
    for cell in sheet[1]:
        if cell.value and str(cell.value).strip() == column_name:
            return cell.column
    
    return None


def merge_summaries_by_id(target_sheet, summary_sheets_data):
    """
    基于ID关联合并摘要数据到原有sheet
    
    Args:
        target_sheet: 目标工作表对象（包含原有数据）
        summary_sheets_data: 摘要数据列表，每项包含 (sheet对象, 文件名前缀)
    """
    # 1. 读取原有数据并建立ID映射
    print("  - 读取原有数据...")
    id_col_idx = find_column_index(target_sheet, "id")
    
    if id_col_idx is None:
        print("  ! 错误：未找到'id'列")
        return
    
    # 建立ID到行号的映射
    id_to_row = {}
    max_row = target_sheet.max_row
    for row_idx in range(2, max_row + 1):  # 从第2行开始（跳过表头）
        cell_value = target_sheet.cell(row=row_idx, column=id_col_idx).value
        if cell_value:
            id_to_row[str(cell_value)] = row_idx
    
    print(f"  - 找到 {len(id_to_row)} 条原有数据")
    
    # 2. 当前写入列位置（原有数据的最后一列+1）
    current_col = target_sheet.max_column + 1
    
    # 3. 遍历每个摘要sheet
    for summary_sheet, file_prefix in summary_sheets_data:
        print(f"  - 合并摘要: {file_prefix}")
        
        # 找到"管线ID"列
        pipeline_id_col = find_column_index(summary_sheet, "管线ID")
        
        if pipeline_id_col is None:
            print(f"    ! 警告：{file_prefix} 中未找到'管线ID'列，跳过")
            continue
        
        # 添加标题列
        title_col = current_col
        title_cell = target_sheet.cell(row=1, column=title_col)
        title_cell.value = file_prefix
        
        # 合并标题列的所有单元格
        if max_row > 1:
            target_sheet.merge_cells(
                start_row=1, start_column=title_col,
                end_row=max_row, end_column=title_col
            )
        
        # 设置标题样式（垂直居中、加粗）
        from openpyxl.styles import Alignment
        title_cell.font = Font(bold=True, size=11)
        title_cell.alignment = Alignment(horizontal='center', vertical='center')
        title_cell.fill = PatternFill(start_color='E0E0E0', end_color='E0E0E0', fill_type='solid')
        
        # 设置标题列宽度
        target_sheet.column_dimensions[get_column_letter(title_col)].width = 15
        
        current_col += 1
        
        # 获取摘要sheet的列信息（排除管线ID列）
        header_row = list(summary_sheet[1])
        data_columns = []  # [(源列索引, 列名)]
        
        for cell in header_row:
            if cell.column != pipeline_id_col:
                data_columns.append((cell.column, cell.value))
        
        # 复制表头（数据列）
        for idx, (src_col, col_name) in enumerate(data_columns):
            target_col = current_col + idx
            header_cell = target_sheet.cell(row=1, column=target_col)
            header_cell.value = col_name
            
            # 复制表头样式
            src_header_cell = summary_sheet.cell(row=1, column=src_col)
            copy_cell_style(src_header_cell, header_cell)
            
            # 复制列宽
            src_col_letter = get_column_letter(src_col)
            target_col_letter = get_column_letter(target_col)
            if src_col_letter in summary_sheet.column_dimensions:
                target_sheet.column_dimensions[target_col_letter].width = \
                    summary_sheet.column_dimensions[src_col_letter].width
        
        # 遍历摘要数据的每一行（从第2行开始）
        matched_count = 0
        for row_idx in range(2, summary_sheet.max_row + 1):
            pipeline_id_cell = summary_sheet.cell(row=row_idx, column=pipeline_id_col)
            pipeline_id = str(pipeline_id_cell.value) if pipeline_id_cell.value else None
            
            if pipeline_id and pipeline_id in id_to_row:
                target_row = id_to_row[pipeline_id]
                matched_count += 1
                
                # 复制数据（跳过管线ID列）
                for idx, (src_col, _) in enumerate(data_columns):
                    src_cell = summary_sheet.cell(row=row_idx, column=src_col)
                    target_col = current_col + idx
                    target_cell = target_sheet.cell(row=target_row, column=target_col)
                    
                    # 复制值
                    target_cell.value = src_cell.value
                    
                    # 复制样式
                    copy_cell_style(src_cell, target_cell)
        
        print(f"    匹配成功: {matched_count}/{summary_sheet.max_row - 1} 条数据")
        
        # 更新当前列位置
        current_col += len(data_columns)


def merge_excel_sheets(target_file, source_directory):
    """
    将源目录下所有Excel文件的工作表合并到目标文件
    
    Args:
        target_file: 目标Excel文件路径
        source_directory: 源文件所在目录
    """
    print("=" * 60)
    print("Excel工作表合并工具")
    print("=" * 60)
    print()
    
    # 检查目标文件是否存在
    target_path = Path(target_file)
    if not target_path.exists():
        print(f"错误：目标文件不存在 - {target_file}")
        return
    
    # 查找所有源Excel文件
    print(f"正在扫描目录: {source_directory}")
    source_files = find_excel_files(source_directory)
    
    if not source_files:
        print(f"警告：在 {source_directory} 目录下没有找到Excel文件")
        return
    
    print(f"找到 {len(source_files)} 个Excel文件:")
    for i, file_path in enumerate(source_files, 1):
        print(f"  {i}. {file_path.relative_to(Path(source_directory).parent)}")
    print()
    
    # 打开原有文件（只读）
    print(f"正在读取原有文件: {target_file}")
    original_wb = load_workbook(target_file, data_only=False)
    original_first_sheet = original_wb[original_wb.sheetnames[0]]
    print(f"原有文件第一个sheet: {original_first_sheet.title}")
    print()
    
    # 创建新的工作簿
    from openpyxl import Workbook
    new_wb = Workbook()
    new_wb.remove(new_wb.active)  # 删除默认sheet
    
    # 统计信息
    total_sheets_copied = 0
    failed_files = []
    summary_sheets_data = []  # 收集所有摘要sheet数据
    
    # 第一阶段：复制原有第一个sheet的数据
    print("第一阶段：复制原有数据")
    print("-" * 60)
    
    new_first_sheet = new_wb.create_sheet(title=original_first_sheet.title, index=0)
    
    # 复制原有数据
    print(f"  - 复制原有sheet数据...")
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
    
    print(f"  - 原有数据: {original_first_sheet.max_row}行 x {original_first_sheet.max_column}列")
    print()
    
    # 第二阶段：收集所有摘要和详情数据
    print("第二阶段：收集摘要和详情数据")
    print("-" * 60)
    
    for source_file in source_files:
        try:
            print(f"处理文件: {source_file.name}")
            source_wb = load_workbook(source_file, data_only=False)
            
            # 获取文件名前缀（用于工作表命名）
            file_prefix = source_file.stem.replace("_摘要_详情", "")
            
            # 分别处理摘要和详情sheet
            for sheet_name in source_wb.sheetnames:
                try:
                    source_sheet = source_wb[sheet_name]
                    
                    if sheet_name == "摘要":
                        # 收集摘要数据（不立即复制）
                        print(f"  - 收集摘要: {file_prefix}")
                        summary_sheets_data.append((source_sheet, file_prefix))
                    else:
                        # 详情sheet直接复制
                        # 生成新的工作表名称
                        if sheet_name == "Sheet" or sheet_name == "Sheet1":
                            new_name = file_prefix
                        else:
                            new_name = f"{file_prefix}_{sheet_name}"
                        
                        # 确保名称唯一
                        unique_name = get_unique_sheet_name(new_wb, new_name)
                        
                        # 复制工作表
                        print(f"  - 复制详情: {sheet_name} -> {unique_name}")
                        copy_worksheet(source_sheet, new_wb, unique_name)
                        total_sheets_copied += 1
                    
                except Exception as e:
                    print(f"  ! 处理工作表失败 ({sheet_name}): {e}")
            
            # 注意：不要关闭source_wb，因为summary_sheets_data中还引用了它的sheet
            print(f"  [成功] 完成")
            print()
            
        except Exception as e:
            print(f"  [失败] 处理文件失败: {e}")
            failed_files.append((source_file.name, str(e)))
            print()
    
    # 第三阶段：基于ID关联合并所有摘要到第一个sheet
    print("\n第三阶段：基于ID关联合并摘要数据")
    print("-" * 60)
    
    if summary_sheets_data:
        # 基于ID关联合并摘要
        merge_summaries_by_id(new_first_sheet, summary_sheets_data)
        print(f"[成功] 已合并 {len(summary_sheets_data)} 个摘要")
    else:
        print("[警告] 没有找到摘要数据")
    
    # 关闭原有文件和所有源文件
    print("\n清理资源...")
    original_wb.close()
    for source_file in source_files:
        try:
            source_wb = load_workbook(source_file, data_only=False)
            source_wb.close()
        except:
            pass
    
    # 保存新文件
    output_file = target_file.replace(".xlsx", "_汇总.xlsx")
    print(f"\n正在保存新文件: {output_file}")
    try:
        new_wb.save(output_file)
        print("[成功] 保存成功")
    except Exception as e:
        print(f"[失败] 保存失败: {e}")
        return
    finally:
        new_wb.close()
    
    # 输出统计信息
    print()
    print("=" * 60)
    print("处理完成！")
    print("=" * 60)
    print(f"源文件数量: {len(source_files)}")
    print(f"合并摘要数量: {len(summary_sheets_data)}")
    print(f"复制详情工作表数量: {total_sheets_copied}")
    print(f"新文件工作表数量: {len(new_wb.sheetnames)}")
    
    if failed_files:
        print(f"\n失败的文件 ({len(failed_files)}):")
        for file_name, error in failed_files:
            print(f"  - {file_name}: {error}")
    else:
        print("\n所有文件处理成功！")
    
    print("=" * 60)


def main():
    """主函数"""
    # 检查文件和目录是否存在
    if not os.path.exists(TARGET_FILE):
        print(f"错误：目标文件不存在 - {TARGET_FILE}")
        print("请确保文件在当前目录下")
        print("\n提示：")
        print("1. 基础Excel文件必须包含 'id' 列（小写，无空格）")
        print("2. id值必须与 add_snowflake_id.py 生成的ID一致")
        print("3. 详细使用说明请查看: docs/merge_excel_sheets使用说明.md")
        return
    
    if not os.path.exists(SOURCE_DIRECTORY):
        print(f"错误：源目录不存在 - {SOURCE_DIRECTORY}")
        print("请确保output目录存在")
        print("\n提示：")
        print("1. 需要先运行 pipeline_buffer_analysis.py 生成分析结果")
        print("2. 分析结果应保存在 output/ 目录下")
        return
    
    # 执行合并
    try:
        merge_excel_sheets(TARGET_FILE, SOURCE_DIRECTORY)
    except Exception as e:
        print(f"\n发生错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

