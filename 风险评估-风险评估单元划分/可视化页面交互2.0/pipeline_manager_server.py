#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
管线管理工具后端服务器
支持拆分、合并、编辑等操作
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, LineString, MultiLineString
from shapely.ops import split, linemerge
import json
import time
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

app = Flask(__name__)
CORS(app)

# ==================== 全局配置 ====================

# 数据目录配置（自动检测多个可能的路径）
POSSIBLE_DATA_DIRS = [
    Path(__file__).parent,  # 当前脚本所在目录
    Path(r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\可视化交互"),
    Path(__file__).parent.parent,  # 上级目录
]

# 尝试找到有效的数据目录
DATA_DIR = None
for dir_path in POSSIBLE_DATA_DIRS:
    if dir_path.exists():
        test_file = dir_path / "精准版_管线匹配道路结果.shp"
        if test_file.exists():
            DATA_DIR = dir_path
            break

# 如果找不到，使用当前目录
if DATA_DIR is None:
    DATA_DIR = Path(__file__).parent

PIPELINES_FILE = DATA_DIR / "精准版_管线匹配道路结果.shp"  # 管线数据
MODIFICATIONS_FILE = DATA_DIR / "管线修改记录.json"  # 修改记录
RISK_UNITS_FILE = DATA_DIR / "手动修改_风险评估单元.shp"  # 输出文件

# 全局数据缓存
PIPELINES_DATA = None
MODIFICATIONS = {
    'split_operations': [],  # 拆分操作
    'merge_operations': [],  # 合并操作
    'edit_operations': []    # 编辑操作
}

# ==================== 数据加载 ====================

def load_pipelines():
    """加载管线数据"""
    global PIPELINES_DATA
    
    # 检查文件是否存在
    if not PIPELINES_FILE.exists():
        print(f"\n✗ 错误：找不到管线数据文件")
        print(f"   期望路径：{PIPELINES_FILE}")
        print(f"\n💡 解决方案：")
        print(f"   1. 确认数据文件是否存在")
        print(f"   2. 或者先运行 new_risk_unit_division.py 生成数据")
        print(f"   3. 或者修改 pipeline_manager_server.py 中的 POSSIBLE_DATA_DIRS 配置\n")
        return False
    
    try:
        print(f"\n正在加载管线数据：{PIPELINES_FILE}")
        gdf = gpd.read_file(PIPELINES_FILE, encoding='utf-8')
        
        # 添加必要的字段
        if 'risk_unit_name' not in gdf.columns:
            gdf['risk_unit_name'] = ''
        if 'remarks' not in gdf.columns:
            gdf['remarks'] = ''
        if 'modifier' not in gdf.columns:
            gdf['modifier'] = ''
        if 'modify_time' not in gdf.columns:
            gdf['modify_time'] = ''
        
        PIPELINES_DATA = gdf
        print(f"  ✓ 成功加载 {len(gdf)} 条管线")
        return True
    except Exception as e:
        print(f"  ✗ 加载失败：{e}")
        return False


def load_modifications():
    """加载修改记录"""
    global MODIFICATIONS
    
    if MODIFICATIONS_FILE.exists():
        try:
            with open(MODIFICATIONS_FILE, 'r', encoding='utf-8') as f:
                MODIFICATIONS = json.load(f)
            print(f"  ✓ 加载修改记录：{len(MODIFICATIONS.get('split_operations', []))} 个拆分")
        except:
            pass


def save_modifications():
    """保存修改记录"""
    try:
        with open(MODIFICATIONS_FILE, 'w', encoding='utf-8') as f:
            json.dump(MODIFICATIONS, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"保存修改记录失败：{e}")
        return False


# ==================== API接口 ====================

@app.route('/')
def index():
    """返回管理界面"""
    html_path = Path(__file__).parent / "pipeline_manager.html"
    if html_path.exists():
        return send_file(str(html_path))
    else:
        return """
        <h1>管线管理工具服务器</h1>
        <p>服务器运行正常，但找不到HTML文件。</p>
        <hr>
        <p>API接口：</p>
        <ul>
            <li>GET /api/get_pipelines - 获取管线数据</li>
            <li>POST /api/split_pipeline - 拆分管线</li>
            <li>POST /api/merge_pipelines - 合并管线</li>
            <li>POST /api/update_pipeline - 更新管线信息</li>
            <li>POST /api/save_modifications - 保存修改</li>
        </ul>
        """


@app.route('/api/get_pipelines', methods=['GET'])
def get_pipelines():
    """获取管线数据（GeoJSON格式）"""
    try:
        if PIPELINES_DATA is None:
            return jsonify({'success': False, 'error': '数据未加载'}), 500
        
        # 转换为WGS84
        gdf_wgs84 = PIPELINES_DATA.to_crs("EPSG:4326")
        
        # 转换为GeoJSON
        geojson_data = json.loads(gdf_wgs84.to_json())
        
        return jsonify({
            'success': True,
            'data': geojson_data,
            'count': len(PIPELINES_DATA)
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/split_pipeline', methods=['POST'])
def split_pipeline():
    """拆分管线"""
    global PIPELINES_DATA  # 在函数开头声明
    
    try:
        data = request.json
        pipe_id = data['pipe_id']
        split_point = data['split_point']  # [lat, lng]
        name_1 = data['name_1']
        name_2 = data['name_2']
        
        print(f"\n拆分管线：{pipe_id}")
        print(f"  拆分点：{split_point}")
        
        # 找到要拆分的管线
        pipe_index = PIPELINES_DATA[PIPELINES_DATA['pipe_id'] == pipe_id].index
        if len(pipe_index) == 0:
            return jsonify({'success': False, 'error': '找不到指定管线'}), 404
        
        pipe_row = PIPELINES_DATA.loc[pipe_index[0]]
        pipe_geom = pipe_row.geometry
        
        # 创建拆分点
        split_pt = Point(split_point[1], split_point[0])  # 注意：lng, lat
        
        # 在管线上找最近点
        nearest_pt = pipe_geom.interpolate(pipe_geom.project(split_pt))
        
        # 执行拆分
        try:
            # 计算拆分点在管线上的位置（距离）
            distance_along = pipe_geom.project(nearest_pt)
            
            # 使用substring方法拆分
            from shapely.ops import substring
            segment_1 = substring(pipe_geom, 0, distance_along)
            segment_2 = substring(pipe_geom, distance_along, pipe_geom.length)
            
            # 创建两条新管线
            new_pipe_1 = pipe_row.copy()
            new_pipe_1.geometry = segment_1
            new_pipe_1['pipe_id'] = name_1
            new_pipe_1['pipe_length_m'] = segment_1.length
            
            new_pipe_2 = pipe_row.copy()
            new_pipe_2.geometry = segment_2
            new_pipe_2['pipe_id'] = name_2
            new_pipe_2['pipe_length_m'] = segment_2.length
            
            # 删除原管线，添加新管线
            PIPELINES_DATA = PIPELINES_DATA.drop(pipe_index[0])
            PIPELINES_DATA = pd.concat([
                PIPELINES_DATA,
                gpd.GeoDataFrame([new_pipe_1], crs=PIPELINES_DATA.crs),
                gpd.GeoDataFrame([new_pipe_2], crs=PIPELINES_DATA.crs)
            ], ignore_index=True)
            
            # 记录操作
            MODIFICATIONS['split_operations'].append({
                'original_id': pipe_id,
                'split_point': split_point,
                'new_id_1': name_1,
                'new_id_2': name_2,
                'time': datetime.now().isoformat()
            })
            
            print(f"  ✓ 拆分成功：{name_1}, {name_2}")
            
            return jsonify({
                'success': True,
                'message': '拆分成功',
                'new_ids': [name_1, name_2]
            })
            
        except Exception as e:
            print(f"  ✗ 拆分失败：{e}")
            return jsonify({'success': False, 'error': f'拆分失败：{str(e)}'}), 500
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/merge_pipelines', methods=['POST'])
def merge_pipelines():
    """合并管线为风险评估单元"""
    global PIPELINES_DATA  # 在函数开头声明
    
    try:
        data = request.json
        pipe_ids = data['pipe_ids']
        unit_name = data['unit_name']
        
        print(f"\n合并管线：{len(pipe_ids)} 条")
        print(f"  单元名称：{unit_name}")
        
        # 找到所有管线
        mask = PIPELINES_DATA['pipe_id'].isin(pipe_ids)
        pipes = PIPELINES_DATA[mask]
        
        if len(pipes) == 0:
            return jsonify({'success': False, 'error': '找不到指定管线'}), 404
        
        # 更新风险单元名称
        PIPELINES_DATA.loc[mask, 'risk_unit_name'] = unit_name
        PIPELINES_DATA.loc[mask, 'modify_time'] = datetime.now().isoformat()
        
        # 记录操作
        MODIFICATIONS['merge_operations'].append({
            'pipe_ids': pipe_ids,
            'unit_name': unit_name,
            'time': datetime.now().isoformat()
        })
        
        print(f"  ✓ 合并成功")
        
        return jsonify({
            'success': True,
            'message': '合并成功',
            'unit_name': unit_name,
            'pipe_count': len(pipes)
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/update_pipeline', methods=['POST'])
def update_pipeline():
    """更新管线信息"""
    global PIPELINES_DATA  # 在函数开头声明
    
    try:
        data = request.json
        pipe_id = data['pipe_id']
        risk_unit_name = data.get('risk_unit_name', '')
        remarks = data.get('remarks', '')
        modifier = data.get('modifier', '')
        modify_time = data.get('modify_time', datetime.now().isoformat())
        
        print(f"\n更新管线：{pipe_id}")
        
        # 找到管线
        mask = PIPELINES_DATA['pipe_id'] == pipe_id
        if not mask.any():
            return jsonify({'success': False, 'error': '找不到指定管线'}), 404
        
        # 更新字段
        PIPELINES_DATA.loc[mask, 'risk_unit_name'] = risk_unit_name
        PIPELINES_DATA.loc[mask, 'remarks'] = remarks
        PIPELINES_DATA.loc[mask, 'modifier'] = modifier
        PIPELINES_DATA.loc[mask, 'modify_time'] = modify_time
        
        # 记录操作
        MODIFICATIONS['edit_operations'].append({
            'pipe_id': pipe_id,
            'risk_unit_name': risk_unit_name,
            'remarks': remarks,
            'modifier': modifier,
            'time': modify_time
        })
        
        print(f"  ✓ 更新成功")
        
        return jsonify({
            'success': True,
            'message': '更新成功'
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/save_modifications', methods=['POST'])
def save_modifications_api():
    """保存所有修改"""
    try:
        data = request.json
        operations = data.get('operations', [])
        
        print(f"\n保存修改：{len(operations)} 个操作")
        
        # 保存修改记录
        save_modifications()
        
        # 保存更新后的管线数据
        output_file = DATA_DIR / f"管线修改结果_{datetime.now().strftime('%Y%m%d_%H%M%S')}.shp"
        PIPELINES_DATA.to_file(output_file, encoding='utf-8')
        
        print(f"  ✓ 保存成功：{output_file}")
        
        return jsonify({
            'success': True,
            'message': '保存成功',
            'save_path': str(output_file)
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/export_results', methods=['POST'])
def export_results():
    """导出结果"""
    try:
        import zipfile
        from io import BytesIO
        
        # 创建ZIP文件
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            # 导出Shapefile（需要导出所有相关文件）
            temp_shp = DATA_DIR / "temp_export.shp"
            PIPELINES_DATA.to_file(temp_shp, encoding='utf-8')
            
            # 添加所有shapefile相关文件
            for ext in ['.shp', '.shx', '.dbf', '.prj', '.cpg']:
                file_path = temp_shp.with_suffix(ext)
                if file_path.exists():
                    zip_file.write(file_path, f"管线数据{ext}")
            
            # 导出JSON记录
            json_data = json.dumps(MODIFICATIONS, ensure_ascii=False, indent=2)
            zip_file.writestr("修改记录.json", json_data)
            
            # 清理临时文件
            for ext in ['.shp', '.shx', '.dbf', '.prj', '.cpg']:
                file_path = temp_shp.with_suffix(ext)
                if file_path.exists():
                    file_path.unlink()
        
        zip_buffer.seek(0)
        
        return send_file(
            zip_buffer,
            mimetype='application/zip',
            as_attachment=True,
            download_name=f'管线修改结果_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip'
        )
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== 启动服务器 ====================

def main():
    """启动服务器"""
    print("="*60)
    print("🛠️ 管线管理工具服务器启动中...")
    print("="*60)
    
    # 加载数据
    print("\n加载数据...")
    if not load_pipelines():
        print("\n⚠️ 警告：管线数据加载失败")
        print(f"   请检查文件路径：{PIPELINES_FILE}")
        print("   服务器将启动，但功能可能受限")
    
    load_modifications()
    
    print("\n" + "="*60)
    print("✓ 服务器就绪")
    print("="*60)
    print("\n访问地址：")
    print("  🌐 主页：http://localhost:5001")
    print("\nAPI接口：")
    print("  GET  /api/get_pipelines      - 获取管线数据")
    print("  POST /api/split_pipeline     - 拆分管线")
    print("  POST /api/merge_pipelines    - 合并管线")
    print("  POST /api/update_pipeline    - 更新管线信息")
    print("  POST /api/save_modifications - 保存修改")
    print("  POST /api/export_results     - 导出结果")
    print("\n按 Ctrl+C 停止服务器")
    print("="*60 + "\n")
    
    # 启动Flask服务器
    app.run(
        host='0.0.0.0',
        port=5001,  # 使用不同端口避免冲突
        debug=True,
        threaded=True
    )


if __name__ == '__main__':
    main()

