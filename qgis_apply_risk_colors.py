#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QGIS自动设置风险等级颜色脚本

使用方法：
1. 在QGIS中打开 曲靖燃气管线_更新风险等级.json 图层
2. 打开 QGIS Python 控制台 (Plugins -> Python Console)
3. 点击"显示编辑器"按钮
4. 复制此脚本内容并粘贴到编辑器中
5. 点击运行按钮

颜色方案：
- 重大风险: 红色 (#FF0000)
- 较大风险: 橙色 (#FF8C00)
- 一般风险: 黄色 (#FFD700)
- 低风险: 蓝色 (#1E90FF)
"""

from qgis.core import (
    QgsProject,
    QgsSymbol,
    QgsRendererCategory,
    QgsCategorizedSymbolRenderer,
    QgsLineSymbol
)
from qgis.PyQt.QtGui import QColor


def apply_risk_level_colors():
    """为当前选中的图层应用风险等级颜色"""
    
    # 获取当前活动图层
    layer = iface.activeLayer()
    
    if not layer:
        print("错误: 请先选中一个图层")
        return
    
    print(f"正在为图层应用风险等级颜色: {layer.name()}")
    
    # 定义风险等级和颜色的映射
    risk_colors = {
        '重大': '#FF0000',      # 红色
        '较大风险': '#FF8C00',   # 橙色
        '一般风险': '#FFD700',   # 黄色
        '低风险': '#1E90FF',     # 蓝色
    }
    
    # 创建分类符号列表
    categories = []
    
    for risk_level, color_hex in risk_colors.items():
        # 创建线符号
        symbol = QgsLineSymbol.createSimple({
            'color': color_hex,
            'width': '1.5',
            'capstyle': 'round'
        })
        
        # 创建分类
        category = QgsRendererCategory(
            risk_level,      # 值
            symbol,          # 符号
            risk_level       # 标签
        )
        
        categories.append(category)
        print(f"  - {risk_level}: {color_hex}")
    
    # 创建分类渲染器
    renderer = QgsCategorizedSymbolRenderer(
        'risk_level',    # 字段名
        categories       # 分类列表
    )
    
    # 应用渲染器到图层
    layer.setRenderer(renderer)
    
    # 刷新图层
    layer.triggerRepaint()
    
    # 刷新图例
    iface.layerTreeView().refreshLayerSymbology(layer.id())
    
    print(f"\n✓ 风险等级颜色应用成功！")
    print(f"  图层: {layer.name()}")
    print(f"  分类字段: risk_level")
    print(f"  分类数量: {len(categories)}")


# 执行函数
try:
    apply_risk_level_colors()
except Exception as e:
    print(f"错误: {e}")
    import traceback
    traceback.print_exc()


