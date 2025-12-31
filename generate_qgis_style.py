#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成QGIS样式文件 (QML)
用于燃气管线风险等级颜色划分

生成的QML文件可以直接在QGIS中加载：
右键图层 -> Properties -> Style -> Load Style
"""

import xml.etree.ElementTree as ET
from xml.dom import minidom


# 风险等级和颜色映射
RISK_COLORS = {
    '重大': {
        'color': '255,0,0,255',       # 红色 (R,G,B,Alpha)
        'hex': '#FF0000',
        'width': '2.0'                 # 线宽
    },
    '较大风险': {
        'color': '255,140,0,255',     # 橙色
        'hex': '#FF8C00',
        'width': '1.8'
    },
    '一般风险': {
        'color': '255,215,0,255',     # 黄色
        'hex': '#FFD700',
        'width': '1.5'
    },
    '低风险': {
        'color': '30,144,255,255',    # 蓝色
        'hex': '#1E90FF',
        'width': '1.2'
    }
}

OUTPUT_QML_FILE = "燃气管线风险等级样式.qml"


def create_qml_style():
    """创建QGIS QML样式文件"""
    
    print("=" * 70)
    print("生成QGIS样式文件")
    print("=" * 70)
    
    # 创建根元素
    qgis = ET.Element('qgis', {
        'version': '3.28.0',
        'styleCategories': 'Symbology'
    })
    
    # 创建renderer元素
    renderer = ET.SubElement(qgis, 'renderer-v2', {
        'type': 'categorizedSymbol',
        'attr': 'risk_level',
        'symbollevels': '0',
        'enableorderby': '0',
        'forceraster': '0'
    })
    
    # 为每个风险等级创建分类
    for idx, (risk_level, style_info) in enumerate(RISK_COLORS.items()):
        category = ET.SubElement(renderer, 'category', {
            'value': risk_level,
            'label': risk_level,
            'render': 'true',
            'symbol': str(idx)
        })
    
    # 创建symbols元素
    symbols = ET.SubElement(renderer, 'symbols')
    
    for idx, (risk_level, style_info) in enumerate(RISK_COLORS.items()):
        symbol = ET.SubElement(symbols, 'symbol', {
            'type': 'line',
            'name': str(idx),
            'alpha': '1',
            'clip_to_extent': '1',
            'force_rhr': '0'
        })
        
        # 添加数据定义属性
        data_defined_properties = ET.SubElement(symbol, 'data_defined_properties')
        ET.SubElement(data_defined_properties, 'Option', {'type': 'Map'})
        
        # 添加线图层
        layer = ET.SubElement(symbol, 'layer', {
            'class': 'SimpleLine',
            'enabled': '1',
            'locked': '0',
            'pass': '0'
        })
        
        # 添加线属性
        ET.SubElement(layer, 'Option', {'type': 'Map'}).append(
            create_property('line_color', style_info['color'])
        )
        ET.SubElement(layer, 'Option', {'type': 'Map'}).append(
            create_property('line_width', style_info['width'])
        )
        ET.SubElement(layer, 'Option', {'type': 'Map'}).append(
            create_property('line_style', 'solid')
        )
        ET.SubElement(layer, 'Option', {'type': 'Map'}).append(
            create_property('capstyle', 'round')
        )
        ET.SubElement(layer, 'Option', {'type': 'Map'}).append(
            create_property('joinstyle', 'round')
        )
        
        # 添加数据定义属性
        layer_ddp = ET.SubElement(layer, 'data_defined_properties')
        ET.SubElement(layer_ddp, 'Option', {'type': 'Map'})
    
    # 格式化XML
    xml_str = ET.tostring(qgis, encoding='utf-8')
    dom = minidom.parseString(xml_str)
    pretty_xml = dom.toprettyxml(indent='  ', encoding='UTF-8')
    
    # 保存到文件
    with open(OUTPUT_QML_FILE, 'wb') as f:
        f.write(pretty_xml)
    
    print(f"\n✓ QML样式文件生成成功: {OUTPUT_QML_FILE}")
    print(f"\n风险等级颜色方案:")
    for risk_level, style_info in RISK_COLORS.items():
        print(f"  - {risk_level:8s}: {style_info['hex']} (线宽: {style_info['width']})")
    
    print(f"\n使用方法:")
    print(f"  1. 在QGIS中加载图层: 曲靖燃气管线_更新风险等级.json")
    print(f"  2. 右键图层 -> Properties -> Symbology")
    print(f"  3. 点击 Style -> Load Style")
    print(f"  4. 选择文件: {OUTPUT_QML_FILE}")
    print(f"  5. 点击 OK")
    
    print("=" * 70)


def create_property(name, value):
    """创建属性元素"""
    prop = ET.Element('Option', {'type': 'Map'})
    prop_name = ET.SubElement(prop, 'Option', {
        'type': 'QString',
        'name': name,
        'value': str(value)
    })
    return prop


def main():
    """主函数"""
    try:
        create_qml_style()
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()


