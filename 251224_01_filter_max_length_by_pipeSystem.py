#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Excel数据筛选脚本
功能：根据pipeSystem字段分组，保留每组中length值最大的记录
输出：在同一Excel文件中创建两个sheet页（原始数据 + 筛选后数据）
"""

import pandas as pd
from pathlib import Path

# ==================== 配置区域 ====================
# 输入Excel文件路径
INPUT_EXCEL = r"E:\0_inspur\1008YunNan\251224排水合并\合并后结果.xlsx"  # 修改为你的Excel文件路径

# 输入sheet页名称（如果不指定，默认读取第一个sheet）
INPUT_SHEET = None  # 可以设置为 "Sheet1" 或其他具体名称

# 输出Excel文件路径（如果不指定，默认在原文件名后加"_筛选结果"）
OUTPUT_EXCEL = r"E:\0_inspur\1008YunNan\251224排水合并\合并后结果_筛选结果.xlsx"  # 留空则自动生成

# 字段名称配置（如果你的列名不同，请修改）
PIPE_SYSTEM_COLUMN = "pipeSystem"  # 管道系统名称列
LENGTH_COLUMN = "length"           # 长度列
# ==================== 配置区域结束 ====================


def filter_max_length_by_pipe_system(input_file: str, input_sheet: str = None, output_file: str = None):
    """
    按pipeSystem分组，筛选每组中length最大的记录
    
    参数:
        input_file: 输入Excel文件路径
        input_sheet: 输入sheet名称（None则读取第一个sheet）
        output_file: 输出Excel文件路径（None则自动生成）
    """
    
    print("=" * 80)
    print("Excel数据筛选工具 - 按pipeSystem保留最大length")
    print("=" * 80)
    
    # 1. 检查输入文件是否存在
    input_path = Path(input_file)
    if not input_path.exists():
        print(f"❌ 错误：找不到输入文件 '{input_file}'")
        print(f"   请检查文件路径是否正确")
        return
    
    print(f"\n📂 正在读取Excel文件：{input_path.name}")
    
    try:
        # 2. 读取Excel数据
        if input_sheet:
            df_original = pd.read_excel(input_file, sheet_name=input_sheet)
            print(f"  ✅ 成功读取sheet页：{input_sheet}")
        else:
            df_original = pd.read_excel(input_file)
            print(f"  ✅ 成功读取默认sheet页")
        
        print(f"  📊 原始数据行数：{len(df_original):,} 行")
        print(f"  📊 原始数据列数：{len(df_original.columns)} 列")
        
        # 3. 检查必要的列是否存在
        if PIPE_SYSTEM_COLUMN not in df_original.columns:
            print(f"\n❌ 错误：找不到列 '{PIPE_SYSTEM_COLUMN}'")
            print(f"   当前Excel中的列名：{list(df_original.columns)}")
            return
        
        if LENGTH_COLUMN not in df_original.columns:
            print(f"\n❌ 错误：找不到列 '{LENGTH_COLUMN}'")
            print(f"   当前Excel中的列名：{list(df_original.columns)}")
            return
        
        print(f"\n✅ 找到必要的列：'{PIPE_SYSTEM_COLUMN}' 和 '{LENGTH_COLUMN}'")
        
        # 4. 数据预览
        print(f"\n📋 原始数据预览（前5行）：")
        print(df_original[[PIPE_SYSTEM_COLUMN, LENGTH_COLUMN]].head())
        
        # 5. 统计原始数据
        unique_pipe_systems = df_original[PIPE_SYSTEM_COLUMN].nunique()
        print(f"\n📊 原始数据统计：")
        print(f"  - 唯一的 {PIPE_SYSTEM_COLUMN} 数量：{unique_pipe_systems:,} 个")
        print(f"  - 总记录数：{len(df_original):,} 条")
        print(f"  - 平均每个系统的记录数：{len(df_original)/unique_pipe_systems:.1f} 条")
        
        # 6. 按pipeSystem分组，保留每组中length最大的记录
        print(f"\n🔍 正在筛选数据（保留每个 {PIPE_SYSTEM_COLUMN} 的最大 {LENGTH_COLUMN}）...")
        
        # 方法：使用groupby + idxmax
        # idxmax() 返回每组中指定列最大值所在的索引
        max_length_indices = df_original.groupby(PIPE_SYSTEM_COLUMN)[LENGTH_COLUMN].idxmax()
        df_filtered = df_original.loc[max_length_indices].copy()
        
        # 按pipeSystem排序（可选，便于查看）
        df_filtered = df_filtered.sort_values(PIPE_SYSTEM_COLUMN).reset_index(drop=True)
        
        print(f"  ✅ 筛选完成")
        print(f"  📊 筛选后数据行数：{len(df_filtered):,} 行")
        print(f"  📊 保留比例：{len(df_filtered)/len(df_original)*100:.1f}%")
        
        # 7. 筛选后数据预览
        print(f"\n📋 筛选后数据预览（前5行）：")
        print(df_filtered[[PIPE_SYSTEM_COLUMN, LENGTH_COLUMN]].head())
        
        # 8. 显示一些统计示例
        print(f"\n📊 筛选示例（展示前3个 {PIPE_SYSTEM_COLUMN}）：")
        for pipe_system in df_filtered[PIPE_SYSTEM_COLUMN].head(3):
            original_records = df_original[df_original[PIPE_SYSTEM_COLUMN] == pipe_system]
            filtered_record = df_filtered[df_filtered[PIPE_SYSTEM_COLUMN] == pipe_system]
            
            print(f"\n  🔹 {PIPE_SYSTEM_COLUMN}: {pipe_system}")
            print(f"     原始记录数: {len(original_records)} 条")
            print(f"     原始 {LENGTH_COLUMN} 值: {original_records[LENGTH_COLUMN].tolist()}")
            print(f"     保留的 {LENGTH_COLUMN} 值: {filtered_record[LENGTH_COLUMN].values[0]:.6f} ✅ (最大值)")
        
        # 9. 生成输出文件名
        if output_file is None:
            output_path = input_path.parent / f"{input_path.stem}_筛选结果{input_path.suffix}"
        else:
            output_path = Path(output_file)
        
        # 10. 保存到Excel（两个sheet页）
        print(f"\n💾 正在保存结果到：{output_path.name}")
        
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Sheet1: 原始数据
            df_original.to_excel(writer, sheet_name='原始数据', index=False)
            print(f"  ✅ 已保存 Sheet1: '原始数据' ({len(df_original):,} 行)")
            
            # Sheet2: 筛选后数据
            df_filtered.to_excel(writer, sheet_name='筛选后数据', index=False)
            print(f"  ✅ 已保存 Sheet2: '筛选后数据' ({len(df_filtered):,} 行)")
        
        print(f"\n🎉 处理完成！")
        print(f"📁 输出文件：{output_path.absolute()}")
        
        # 11. 输出详细统计
        print(f"\n" + "=" * 80)
        print("📊 详细统计报告")
        print("=" * 80)
        print(f"原始数据：")
        print(f"  - 总行数：{len(df_original):,} 行")
        print(f"  - 唯一 {PIPE_SYSTEM_COLUMN}：{unique_pipe_systems:,} 个")
        print(f"\n筛选后数据：")
        print(f"  - 总行数：{len(df_filtered):,} 行")
        print(f"  - 唯一 {PIPE_SYSTEM_COLUMN}：{df_filtered[PIPE_SYSTEM_COLUMN].nunique():,} 个")
        print(f"\n筛选效果：")
        print(f"  - 删除行数：{len(df_original) - len(df_filtered):,} 行")
        print(f"  - 保留比例：{len(df_filtered)/len(df_original)*100:.1f}%")
        print(f"  - 删除比例：{(len(df_original) - len(df_filtered))/len(df_original)*100:.1f}%")
        
        return df_original, df_filtered
    
    except Exception as e:
        print(f"\n❌ 处理失败！错误信息：")
        print(f"   {type(e).__name__}: {str(e)}")
        print(f"\n💡 排查建议：")
        print(f"   1. 检查Excel文件是否被其他程序打开（请关闭后重试）")
        print(f"   2. 检查列名是否正确（区分大小写）")
        print(f"   3. 检查 {LENGTH_COLUMN} 列的数据是否为数字类型")
        import traceback
        traceback.print_exc()


def main():
    """主函数"""
    print("\n💡 使用提示：")
    print(f"  1. 修改脚本开头的 INPUT_EXCEL 配置为你的Excel文件路径")
    print(f"  2. 如果列名不是 'pipeSystem' 或 'length'，请修改配置")
    print(f"  3. 运行脚本即可生成筛选结果\n")
    
    # 检查配置
    if INPUT_EXCEL == "your_input_file.xlsx":
        print("⚠️  警告：你还没有设置输入文件路径！")
        print("   请修改脚本开头的 INPUT_EXCEL = r'your_input_file.xlsx'")
        print("   改为你的实际文件路径，例如：")
        print("   INPUT_EXCEL = r'C:\\Users\\Desktop\\数据.xlsx'")
        print("\n按回车键退出...")
        input()
        return
    
    # 执行筛选
    filter_max_length_by_pipe_system(
        input_file=INPUT_EXCEL,
        input_sheet=INPUT_SHEET,
        output_file=OUTPUT_EXCEL
    )
    
    print("\n✅ 程序执行完毕，按回车键退出...")
    input()


if __name__ == "__main__":
    main()

