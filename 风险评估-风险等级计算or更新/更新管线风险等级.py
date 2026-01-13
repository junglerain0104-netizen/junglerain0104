#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
管线风险等级更新工具
根据Excel文件更新JSON中的风险等级
"""

import json
import pandas as pd
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


# ==================== 输入配置 ====================
# JSON文件配置
INPUT_JSON_FILE = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\曲靖燃气管线合并后251227-with_id.json"  # 输入JSON文件名

# JSON中的ID字段名（可能的字段：id, original_feature_id, original_int_id）
JSON_ID_FIELD = "id"  # 主要ID字段
JSON_ID_FIELDS_FALLBACK = ["original_feature_id", "original_int_id"]  # 备用ID字段（按优先级）

# Excel文件配置
INPUT_EXCEL_FILE = r"E:\0_inspur\1008YunNan\260110燃气四色图\曲靖燃气最新风险清单20260106.xlsx"  # Excel文件名（留空则自动查找）
EXCEL_GIS_COLUMN = "GIS编号"  # Excel中的GIS编号列名
EXCEL_RISK_COLUMN = "风险等级"  # Excel中的风险等级列名

# JSON更新字段配置
JSON_RISK_FIELD = "original_risk_level"  # JSON中要更新的风险等级字段名

# ==================== 输出配置 ====================
# 输出目录配置
OUTPUT_DIR = r"E:\0_inspur\1008YunNan\260110燃气四色图"  # 输出文件夹目录（留空则运行时手动输入）

# 输出文件命名
OUTPUT_JSON_SUFFIX = "_更新风险等级"  # 输出JSON文件后缀
OUTPUT_REPORT_PREFIX = "更新报告"  # 更新报告文件前缀

# 输出选项
SAVE_UPDATE_REPORT = True  # 是否保存更新报告
ADD_TIMESTAMP = True  # 输出文件是否添加时间戳

# ==================== 其他配置 ====================
AUTO_MODE = False  # 自动模式（不询问用户，直接使用配置）
SHOW_SAMPLE_UPDATES = 5  # 显示更新示例的数量
SHOW_NOT_FOUND_SAMPLES = 10  # 显示未找到ID的数量


def load_json_file(json_path):
    """加载JSON文件"""
    print(f"\n📖 正在加载JSON文件：{json_path}")
    
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if data.get('type') != 'FeatureCollection':
            print(f"  ⚠️  警告：JSON文件格式可能不正确")
        
        feature_count = len(data.get('features', []))
        print(f"  ✅ 成功加载 {feature_count} 个要素")
        
        return data
        
    except Exception as e:
        print(f"  ❌ 加载失败：{e}")
        return None


def load_excel_file(excel_path, gis_column='GIS编号', risk_column='风险等级'):
    """加载Excel文件"""
    print(f"\n📊 正在加载Excel文件：{excel_path}")
    
    try:
        # 尝试读取Excel文件（支持.xlsx和.xls）
        if excel_path.suffix == '.xlsx':
            df = pd.read_excel(excel_path, engine='openpyxl')
        elif excel_path.suffix == '.xls':
            df = pd.read_excel(excel_path, engine='xlrd')
        else:
            df = pd.read_excel(excel_path)
        
        print(f"  ✅ 成功加载 {len(df)} 行数据")
        
        # 检查必要的列是否存在
        if gis_column not in df.columns:
            print(f"  ❌ 错误：找不到列 '{gis_column}'")
            print(f"  可用的列：{', '.join(df.columns.tolist())}")
            return None
        
        if risk_column not in df.columns:
            print(f"  ❌ 错误：找不到列 '{risk_column}'")
            print(f"  可用的列：{', '.join(df.columns.tolist())}")
            return None
        
        # 只保留需要的列，并移除空值
        df_filtered = df[[gis_column, risk_column]].copy()
        df_filtered = df_filtered.dropna(subset=[gis_column])
        
        # 处理GIS编号：统一转换为字符串格式
        def normalize_gis_id(value):
            """标准化GIS编号格式"""
            if pd.isna(value):
                return None
            # 如果是数字类型，先转为整数（去除小数点）
            try:
                if isinstance(value, (int, float)):
                    # 如果是浮点数且是整数（如 792788242180214786.0），转为整数
                    if isinstance(value, float) and value.is_integer():
                        value = int(value)
                    else:
                        value = int(value)
            except (ValueError, OverflowError):
                pass
            # 转为字符串并去除空格
            result = str(value).strip()
            # 去除可能的.0后缀
            if result.endswith('.0'):
                result = result[:-2]
            return result
        
        df_filtered[gis_column] = df_filtered[gis_column].apply(normalize_gis_id)
        df_filtered[risk_column] = df_filtered[risk_column].astype(str).str.strip()
        
        # 移除空风险等级
        df_filtered = df_filtered[df_filtered[risk_column] != '']
        df_filtered = df_filtered[df_filtered[risk_column] != 'nan']
        
        print(f"  ✅ 有效数据：{len(df_filtered)} 条（包含GIS编号和风险等级）")
        
        # 显示前几个GIS编号的格式（调试用）
        if len(df_filtered) > 0:
            print(f"\n  🔍 Excel中GIS编号格式示例（前3个）：")
            for idx, gis_id in enumerate(df_filtered[gis_column].head(3), 1):
                print(f"     {idx}. '{gis_id}' (类型: {type(gis_id).__name__})")
        
        # 创建字典映射
        risk_mapping = dict(zip(df_filtered[gis_column], df_filtered[risk_column]))
        
        # 显示风险等级分布
        risk_counts = df_filtered[risk_column].value_counts()
        print(f"\n  📊 风险等级分布：")
        for risk_level, count in risk_counts.items():
            print(f"     {risk_level}: {count} 条")
        
        return risk_mapping
        
    except Exception as e:
        print(f"  ❌ 加载失败：{e}")
        import traceback
        traceback.print_exc()
        return None


def update_risk_levels(geojson_data, risk_mapping, id_field=None):
    """更新风险等级"""
    if id_field is None:
        id_field = JSON_ID_FIELD
    
    print(f"\n🔄 正在更新风险等级...")
    
    features = geojson_data.get('features', [])
    
    if not features:
        print(f"  ❌ JSON文件中没有features")
        return geojson_data, {}
    
    # 调试：显示前几个ID和Excel中的GIS编号进行对比
    print(f"\n  🔍 数据格式检查：")
    print(f"     JSON中的ID字段名：{id_field}")
    
    # 收集JSON中的前5个ID
    json_ids_sample = []
    for i, feature in enumerate(features[:5]):
        properties = feature.get('properties', {})
        feature_id = properties.get(id_field)
        if feature_id is not None:
            json_ids_sample.append({
                'raw': feature_id,
                'type': type(feature_id).__name__,
                'str': str(feature_id).strip()
            })
    
    if json_ids_sample:
        print(f"\n     JSON中的ID示例（前{len(json_ids_sample)}个）：")
        for idx, sample in enumerate(json_ids_sample, 1):
            print(f"       {idx}. 原始值: {sample['raw']} (类型: {sample['type']}) -> 字符串: '{sample['str']}'")
    
    # 显示Excel中的前5个GIS编号
    excel_ids_sample = list(risk_mapping.keys())[:5]
    if excel_ids_sample:
        print(f"\n     Excel中的GIS编号示例（前{len(excel_ids_sample)}个）：")
        for idx, excel_id in enumerate(excel_ids_sample, 1):
            print(f"       {idx}. '{excel_id}' (类型: {type(excel_id).__name__})")
    
    # 收集所有JSON中的ID（用于对比分析）
    # 尝试多个ID字段
    all_json_ids = set()
    id_field_stats = {}  # 统计每个字段能找到多少ID
    
    # 准备要尝试的所有ID字段
    id_fields_to_try = [id_field] + JSON_ID_FIELDS_FALLBACK
    
    for test_field in id_fields_to_try:
        field_ids = set()
        for feature in features:
            properties = feature.get('properties', {})
            feature_id = properties.get(test_field)
            if feature_id is not None:
                feature_id_str = str(feature_id).strip()
                if feature_id_str.endswith('.0'):
                    feature_id_str = feature_id_str[:-2]
                field_ids.add(feature_id_str)
        
        # 计算这个字段能匹配多少Excel中的ID
        matched_count = len(field_ids & set(risk_mapping.keys()))
        id_field_stats[test_field] = {
            'total_ids': len(field_ids),
            'matched_count': matched_count,
            'match_rate': matched_count / len(field_ids) * 100 if field_ids else 0
        }
        
        # 如果不是主字段且匹配率更高，记录下来
        if test_field == id_field:
            all_json_ids = field_ids
    
    # 找出匹配率最高的字段
    best_field = max(id_field_stats.items(), key=lambda x: x[1]['matched_count'])
    
    print(f"\n     🔍 尝试不同的ID字段：")
    for field_name, stats in id_field_stats.items():
        marker = "✅ 推荐" if field_name == best_field[0] and stats['matched_count'] > 0 else ""
        print(f"       字段 '{field_name}': 共{stats['total_ids']}个ID, 能匹配{stats['matched_count']}个 ({stats['match_rate']:.1f}%) {marker}")
    
    # 如果最佳字段不是当前使用的字段，给出提示
    if best_field[0] != id_field and best_field[1]['matched_count'] > id_field_stats[id_field]['matched_count']:
        print(f"\n     💡 提示：字段 '{best_field[0]}' 的匹配率更高！")
        print(f"       建议修改配置：JSON_ID_FIELD = \"{best_field[0]}\"")
        
        # 更新使用的字段
        id_field = best_field[0]
        all_json_ids = set()
        for feature in features:
            properties = feature.get('properties', {})
            feature_id = properties.get(id_field)
            if feature_id is not None:
                feature_id_str = str(feature_id).strip()
                if feature_id_str.endswith('.0'):
                    feature_id_str = feature_id_str[:-2]
                all_json_ids.add(feature_id_str)
    
    all_excel_ids = set(risk_mapping.keys())
    
    # 找出交集和差集
    matched_ids = all_json_ids & all_excel_ids
    json_only_ids = all_json_ids - all_excel_ids
    excel_only_ids = all_excel_ids - all_json_ids
    
    print(f"\n     📊 数据对比分析：")
    print(f"       JSON中的ID总数：{len(all_json_ids)}")
    print(f"       Excel中的GIS编号总数：{len(all_excel_ids)}")
    print(f"       能够匹配的ID数：{len(matched_ids)}")
    print(f"       只在JSON中存在的ID数：{len(json_only_ids)}")
    print(f"       只在Excel中存在的GIS编号数：{len(excel_only_ids)}")
    
    # 尝试匹配示例
    if json_ids_sample and excel_ids_sample:
        print(f"\n     🔍 尝试匹配示例：")
        for json_sample in json_ids_sample[:3]:
            json_id_str = json_sample['str']
            if json_id_str.endswith('.0'):
                json_id_str = json_id_str[:-2]
            if json_id_str in risk_mapping:
                print(f"       ✅ '{json_id_str}' 匹配成功")
            else:
                print(f"       ❌ '{json_id_str}' 未找到")
    
    # 显示一些不匹配的示例
    if json_only_ids:
        print(f"\n     ⚠️  JSON中存在但Excel中不存在的ID示例（前10个）：")
        for idx, json_id in enumerate(list(json_only_ids)[:10], 1):
            print(f"       {idx}. '{json_id}'")
    
    if excel_only_ids:
        print(f"\n     ⚠️  Excel中存在但JSON中不存在的GIS编号示例（前10个）：")
        for idx, excel_id in enumerate(list(excel_only_ids)[:10], 1):
            print(f"       {idx}. '{excel_id}'")
    
    # 统计信息
    stats = {
        'total': len(features),
        'matched': 0,
        'updated': 0,
        'not_found': 0,
        'no_id': 0,
        'unchanged': 0
    }
    
    # 记录更新详情
    update_details = []
    not_found_ids = []
    
    for i, feature in enumerate(features):
        properties = feature.get('properties', {})
        
        # 获取ID
        feature_id = properties.get(id_field)
        
        if not feature_id:
            stats['no_id'] += 1
            continue
        
        # 转换为字符串以便匹配
        feature_id_str = str(feature_id).strip()
        
        # 处理可能的格式问题：去除小数点后的.0
        if feature_id_str.endswith('.0'):
            feature_id_str = feature_id_str[:-2]
        
        # 查找对应的风险等级
        if feature_id_str in risk_mapping:
            stats['matched'] += 1
            
            new_risk_level = risk_mapping[feature_id_str]
            old_risk_level = properties.get(JSON_RISK_FIELD, '')
            
            # 更新风险等级
            if old_risk_level != new_risk_level:
                properties[JSON_RISK_FIELD] = new_risk_level
                stats['updated'] += 1
                
                # 记录更新详情
                update_details.append({
                    'id': feature_id_str,
                    'old_risk': old_risk_level,
                    'new_risk': new_risk_level
                })
            else:
                stats['unchanged'] += 1
        else:
            stats['not_found'] += 1
            not_found_ids.append(feature_id_str)
    
    # 打印统计信息
    print(f"\n  📊 更新统计：")
    print(f"     总要素数：{stats['total']}")
    print(f"     匹配成功：{stats['matched']}")
    print(f"     实际更新：{stats['updated']}")
    print(f"     未改变：{stats['unchanged']}")
    print(f"     未找到：{stats['not_found']}")
    print(f"     无ID：{stats['no_id']}")
    
    # 显示部分更新详情
    if update_details and SHOW_SAMPLE_UPDATES > 0:
        print(f"\n  📝 更新示例（前{min(SHOW_SAMPLE_UPDATES, len(update_details))}条）：")
        for detail in update_details[:SHOW_SAMPLE_UPDATES]:
            print(f"     ID: {detail['id']}")
            print(f"       {detail['old_risk']} → {detail['new_risk']}")
    
    # 显示部分未找到的ID
    if not_found_ids and SHOW_NOT_FOUND_SAMPLES > 0:
        print(f"\n  ⚠️  未找到的ID示例（前{min(SHOW_NOT_FOUND_SAMPLES, len(not_found_ids))}个）：")
        for nf_id in not_found_ids[:SHOW_NOT_FOUND_SAMPLES]:
            print(f"     {nf_id}")
    
    return geojson_data, {
        'stats': stats,
        'update_details': update_details,
        'not_found_ids': not_found_ids
    }


def save_json_file(data, output_path):
    """保存JSON文件"""
    print(f"\n💾 正在保存更新后的JSON文件：{output_path}")
    
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        file_size_mb = output_path.stat().st_size / (1024 * 1024)
        print(f"  ✅ 保存成功！文件大小：{file_size_mb:.2f} MB")
        return True
        
    except Exception as e:
        print(f"  ❌ 保存失败：{e}")
        return False


def save_update_report(report_data, output_path):
    """保存更新报告"""
    print(f"\n📄 正在保存更新报告：{output_path}")
    
    try:
        stats = report_data['stats']
        update_details = report_data['update_details']
        not_found_ids = report_data['not_found_ids']
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write("管线风险等级更新报告\n")
            f.write("=" * 80 + "\n\n")
            
            f.write(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            f.write("更新统计：\n")
            f.write(f"  总要素数：{stats['total']}\n")
            f.write(f"  匹配成功：{stats['matched']}\n")
            f.write(f"  实际更新：{stats['updated']}\n")
            f.write(f"  未改变：{stats['unchanged']}\n")
            f.write(f"  未找到：{stats['not_found']}\n")
            f.write(f"  无ID：{stats['no_id']}\n\n")
            
            if update_details:
                f.write("=" * 80 + "\n")
                f.write(f"更新详情（共 {len(update_details)} 条）：\n")
                f.write("=" * 80 + "\n\n")
                for i, detail in enumerate(update_details, 1):
                    f.write(f"{i}. ID: {detail['id']}\n")
                    f.write(f"   旧风险等级：{detail['old_risk']}\n")
                    f.write(f"   新风险等级：{detail['new_risk']}\n\n")
            
            if not_found_ids:
                f.write("=" * 80 + "\n")
                f.write(f"未找到的ID（共 {len(not_found_ids)} 个）：\n")
                f.write("=" * 80 + "\n\n")
                for i, nf_id in enumerate(not_found_ids, 1):
                    f.write(f"{i}. {nf_id}\n")
        
        print(f"  ✅ 报告保存成功")
        return True
        
    except Exception as e:
        print(f"  ❌ 保存报告失败：{e}")
        return False


def main():
    """主函数"""
    print("=" * 80)
    print("🔧 管线风险等级更新工具")
    print("=" * 80)
    
    # 当前目录
    current_dir = Path(__file__).parent
    
    # 1. 确定JSON文件
    print("\n[步骤 1/4] 确定JSON文件...")
    json_file = current_dir / INPUT_JSON_FILE
    
    if not json_file.exists():
        print(f"  ❌ 找不到JSON文件：{INPUT_JSON_FILE}")
        
        if not AUTO_MODE:
            # 列出当前目录下的JSON文件
            json_files = list(current_dir.glob("*.json"))
            if json_files:
                print(f"\n  当前目录下的JSON文件：")
                for i, jf in enumerate(json_files, 1):
                    print(f"    {i}. {jf.name}")
                
                choice = input(f"\n  请输入要使用的文件编号（1-{len(json_files)}），或按Enter退出：")
                if choice.strip():
                    try:
                        json_file = json_files[int(choice) - 1]
                    except:
                        print("  ❌ 无效的选择")
                        return
                else:
                    return
            else:
                print("  ❌ 当前目录下没有JSON文件")
                return
        else:
            print("  ❌ 自动模式下找不到指定文件")
            return
    
    print(f"  ✅ 使用JSON文件：{json_file.name}")
    
    # 2. 确定Excel文件
    print("\n[步骤 2/4] 确定Excel文件...")
    
    if INPUT_EXCEL_FILE:
        excel_file = current_dir / INPUT_EXCEL_FILE
        if not excel_file.exists():
            print(f"  ❌ 找不到指定的Excel文件：{INPUT_EXCEL_FILE}")
            return
    else:
        excel_files = list(current_dir.glob("*.xlsx")) + list(current_dir.glob("*.xls"))
        
        if not excel_files:
            print(f"  ❌ 当前目录下没有Excel文件")
            if not AUTO_MODE:
                excel_path = input("\n  请输入Excel文件的完整路径：").strip().strip('"')
                if not excel_path:
                    return
                excel_file = Path(excel_path)
            else:
                return
        elif len(excel_files) == 1:
            excel_file = excel_files[0]
        else:
            if AUTO_MODE:
                excel_file = excel_files[0]
                print(f"  ℹ️  自动选择第一个Excel文件")
            else:
                print(f"\n  找到 {len(excel_files)} 个Excel文件：")
                for i, ef in enumerate(excel_files, 1):
                    print(f"    {i}. {ef.name}")
                
                choice = input(f"\n  请输入要使用的文件编号（1-{len(excel_files)}）：")
                try:
                    excel_file = excel_files[int(choice) - 1]
                except:
                    print("  ❌ 无效的选择")
                    return
    
    if not excel_file.exists():
        print(f"  ❌ 文件不存在：{excel_file}")
        return
    
    print(f"  ✅ 使用Excel文件：{excel_file.name}")
    
    # 3. 使用配置的列名
    gis_column = EXCEL_GIS_COLUMN
    risk_column = EXCEL_RISK_COLUMN
    
    print(f"\n[步骤 3/4] 使用配置的列名：")
    print(f"  ✅ GIS编号列：{gis_column}")
    print(f"  ✅ 风险等级列：{risk_column}")
    
    # 4. 加载和更新数据
    print("\n[步骤 4/4] 加载和更新数据...")
    
    # 加载JSON
    geojson_data = load_json_file(json_file)
    if geojson_data is None:
        return
    
    # 加载Excel
    risk_mapping = load_excel_file(excel_file, gis_column, risk_column)
    if risk_mapping is None:
        return
    
    # 更新风险等级
    updated_data, report_data = update_risk_levels(geojson_data, risk_mapping)
    
    # 5. 确定输出目录
    print("\n" + "=" * 80)
    print("💾 保存结果")
    print("=" * 80)
    
    # 获取输出目录
    if OUTPUT_DIR:
        output_dir = Path(OUTPUT_DIR)
    else:
        if AUTO_MODE:
            # 自动模式使用JSON文件所在目录
            output_dir = json_file.parent
            print(f"\n  ℹ️  自动模式：使用JSON文件所在目录")
        else:
            # 手动输入输出目录
            while True:
                output_path = input("\n  请输入输出文件夹目录（留空使用JSON文件所在目录）：").strip().strip('"')
                if not output_path:
                    output_dir = json_file.parent
                    print(f"  ✅ 使用JSON文件所在目录：{output_dir}")
                    break
                else:
                    output_dir = Path(output_path)
                    if output_dir.exists() and output_dir.is_dir():
                        print(f"  ✅ 输出目录：{output_dir}")
                        break
                    else:
                        create = input(f"  ⚠️  目录不存在，是否创建？(Y/N)：").strip().upper()
                        if create == 'Y':
                            try:
                                output_dir.mkdir(parents=True, exist_ok=True)
                                print(f"  ✅ 已创建目录：{output_dir}")
                                break
                            except Exception as e:
                                print(f"  ❌ 创建目录失败：{e}")
                                continue
                        else:
                            print("  ⚠️  请重新输入有效的目录路径")
                            continue
    
    # 生成输出文件名
    if ADD_TIMESTAMP:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_json = output_dir / f"{json_file.stem}{OUTPUT_JSON_SUFFIX}_{timestamp}.json"
        output_report = output_dir / f"{OUTPUT_REPORT_PREFIX}_{timestamp}.txt"
    else:
        output_json = output_dir / f"{json_file.stem}{OUTPUT_JSON_SUFFIX}.json"
        output_report = output_dir / f"{OUTPUT_REPORT_PREFIX}.txt"
    
    # 保存JSON
    if save_json_file(updated_data, output_json):
        print(f"\n  ✅ 更新后的JSON文件：{output_json}")
    
    # 保存报告
    if SAVE_UPDATE_REPORT:
        if save_update_report(report_data, output_report):
            print(f"  ✅ 更新报告：{output_report}")
    
    # 总结
    print("\n" + "=" * 80)
    print("✅ 更新完成！")
    print("=" * 80)
    print(f"\n📝 总结：")
    print(f"  - 总要素：{report_data['stats']['total']}")
    print(f"  - 成功更新：{report_data['stats']['updated']}")
    print(f"  - 原JSON文件：保留（未修改）")
    print(f"  - 输出目录：{output_dir}")
    print(f"  - 新JSON文件：{output_json}")
    if SAVE_UPDATE_REPORT:
        print(f"  - 更新报告：{output_report}")
    print("\n")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  用户取消操作")
    except Exception as e:
        print(f"\n\n❌ 发生错误：{e}")
        import traceback
        traceback.print_exc()

