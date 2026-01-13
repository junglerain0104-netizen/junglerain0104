#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据准备脚本
检查数据文件是否存在，如果不存在则提示用户
"""

from pathlib import Path
import sys

print("="*60)
print("🔍 数据文件检查工具")
print("="*60)

# 检查可能的数据位置
possible_locations = [
    Path(__file__).parent / "精准版_管线匹配道路结果.shp",
    Path(r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\可视化交互\精准版_管线匹配道路结果.shp"),
]

print("\n正在检查数据文件...")
found = False

for i, location in enumerate(possible_locations, 1):
    print(f"\n位置 {i}: {location}")
    if location.exists():
        print(f"  ✓ 文件存在")
        found = True
        
        # 检查相关文件
        for ext in ['.shx', '.dbf', '.prj']:
            related_file = location.with_suffix(ext)
            if related_file.exists():
                print(f"  ✓ {ext} 文件存在")
            else:
                print(f"  ✗ {ext} 文件缺失")
    else:
        print(f"  ✗ 文件不存在")

print("\n" + "="*60)

if found:
    print("✅ 数据文件检查通过！")
    print("\n可以启动管线管理工具了：")
    print("  python pipeline_manager_server.py")
    print("\n或双击运行：")
    print("  启动管线管理工具.bat")
else:
    print("❌ 未找到数据文件！")
    print("\n💡 解决方案：")
    print("\n方案1：生成新数据")
    print("  运行以下命令生成数据：")
    print("  python new_risk_unit_division.py")
    print()
    print("方案2：复制现有数据")
    print("  将以下文件复制到当前目录：")
    print("  - 精准版_管线匹配道路结果.shp")
    print("  - 精准版_管线匹配道路结果.shx")
    print("  - 精准版_管线匹配道路结果.dbf")
    print("  - 精准版_管线匹配道路结果.prj")
    print()
    print("方案3：修改配置")
    print("  编辑 pipeline_manager_server.py 文件")
    print("  修改 POSSIBLE_DATA_DIRS 列表，添加您的数据路径")

print("="*60)

# 暂停，让用户看到输出
input("\n按回车键退出...")


