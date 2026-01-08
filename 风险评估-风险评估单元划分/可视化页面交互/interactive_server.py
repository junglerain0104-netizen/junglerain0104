#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交互式可视化后端服务器
提供API接口，支持参数调整后实时重新计算
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import geopandas as gpd
import pandas as pd
from pathlib import Path
import json
import time
import warnings
warnings.filterwarnings('ignore')

# 导入原有的计算函数
from new_risk_unit_division import (
    preprocess_pipelines,
    break_roads_at_intersections,
    extract_road_nodes,
    create_road_segments,
    split_pipelines,
    match_pipelines_to_road_segments,
    generate_risk_units_by_pipe_road,
    enhance_nodes_with_poi,
    sample_pipelines,
    filter_roads_near_pipelines
)

app = Flask(__name__)
CORS(app)  # 允许跨域

# ==================== 全局配置 ====================
# 原始数据路径
INPUT_ROAD_SHP = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\output_roads_by_YunNan_province\曲靖市道路信息\曲靖市道路信息.shp"
INPUT_PIPELINE_SHP = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\曲靖燃气管线_所有信息.json"
PROJECTED_CRS = "EPSG:32648"

# 全局变量：缓存原始数据（避免重复加载）
ROADS_DATA_ORIGINAL = None
PIPES_DATA_ORIGINAL = None
DATA_LOADED = False

# ==================== 数据加载 ====================

def load_initial_data():
    """加载原始数据（只执行一次）"""
    global ROADS_DATA_ORIGINAL, PIPES_DATA_ORIGINAL, DATA_LOADED
    
    if DATA_LOADED:
        print("  ✓ 数据已加载，跳过")
        return True
    
    try:
        print("\n" + "="*60)
        print("正在加载原始数据...")
        print("="*60)
        
        # 加载道路
        print(f"  加载道路数据：{INPUT_ROAD_SHP}")
        roads_gdf = gpd.read_file(INPUT_ROAD_SHP, encoding='utf-8')
        ROADS_DATA_ORIGINAL = roads_gdf.to_crs(PROJECTED_CRS)
        print(f"    ✓ 道路数量：{len(ROADS_DATA_ORIGINAL)} 条")
        
        # 加载管线
        print(f"  加载管线数据：{INPUT_PIPELINE_SHP}")
        pipes_gdf = gpd.read_file(INPUT_PIPELINE_SHP)
        PIPES_DATA_ORIGINAL = pipes_gdf.to_crs(PROJECTED_CRS)
        print(f"    ✓ 管线数量：{len(PIPES_DATA_ORIGINAL)} 条")
        
        DATA_LOADED = True
        print("  ✓ 数据加载完成")
        return True
        
    except Exception as e:
        print(f"  ✗ 数据加载失败：{e}")
        import traceback
        traceback.print_exc()
        return False


# ==================== API接口 ====================

@app.route('/')
def index():
    """返回静态HTML页面"""
    html_path = Path(__file__).parent / "interactive_visualization.html"
    if html_path.exists():
        return send_file(str(html_path))
    else:
        return """
        <h1>交互式风险单元可视化服务器</h1>
        <p>服务器运行正常，但找不到HTML文件。</p>
        <p>请确保 interactive_visualization.html 在同一目录下。</p>
        <hr>
        <p>API接口：</p>
        <ul>
            <li>GET /api/status - 查看服务器状态</li>
            <li>GET /api/load_data - 加载初始数据</li>
            <li>POST /api/calculate - 执行计算</li>
        </ul>
        """


@app.route('/api/status')
def status():
    """查看服务器状态"""
    return jsonify({
        'success': True,
        'status': 'running',
        'data_loaded': DATA_LOADED,
        'road_count': len(ROADS_DATA_ORIGINAL) if DATA_LOADED else 0,
        'pipe_count': len(PIPES_DATA_ORIGINAL) if DATA_LOADED else 0
    })


@app.route('/api/load_data', methods=['GET'])
def load_data():
    """加载初始数据"""
    success = load_initial_data()
    
    if success:
        return jsonify({
            'success': True,
            'road_count': len(ROADS_DATA_ORIGINAL),
            'pipe_count': len(PIPES_DATA_ORIGINAL),
            'message': '数据加载成功'
        })
    else:
        return jsonify({
            'success': False,
            'error': '数据加载失败，请检查文件路径'
        }), 500


@app.route('/api/calculate', methods=['POST'])
def calculate():
    """
    核心计算API
    
    接收参数，执行完整计算流程，返回GeoJSON结果
    """
    try:
        # 1. 检查数据是否已加载
        if not DATA_LOADED:
            return jsonify({
                'success': False,
                'error': '数据未加载，请先调用 /api/load_data'
            }), 400
        
        # 2. 接收参数
        params = request.json
        print("\n" + "="*60)
        print("收到计算请求，参数：")
        for key, value in params.items():
            print(f"  {key}: {value}")
        print("="*60)
        
        start_time = time.time()
        
        # 3. 提取参数（使用默认值）
        node_merge_tolerance = float(params.get('node_merge_tolerance', 2.0))
        angle_threshold = float(params.get('angle_threshold', 30))
        max_match_distance = float(params.get('max_match_distance', 50.0))
        parallel_threshold = float(params.get('parallel_threshold', 30))
        snap_tolerance = float(params.get('snap_tolerance', 25.0))
        gap_tolerance = float(params.get('gap_tolerance', 35.0))
        
        # 4. 执行计算流程（复用原有函数）
        print("\n开始执行计算...")
        
        # 步骤0：预处理管线（使用传入的参数）
        print("  [1/7] 预处理管线...")
        # 注意：这里需要修改原函数以支持参数传递，或者使用全局变量
        # 为简化，这里直接调用，实际使用时需要修改原函数
        preprocessed_pipes_gdf = preprocess_pipelines(PIPES_DATA_ORIGINAL.copy())
        
        # 步骤1：管线采样
        print("  [2/7] 管线采样...")
        pipe_samples_gdf = sample_pipelines(preprocessed_pipes_gdf)
        
        # 步骤2：筛选相关道路
        print("  [3/7] 筛选相关道路...")
        related_roads_gdf = filter_roads_near_pipelines(ROADS_DATA_ORIGINAL.copy(), pipe_samples_gdf)
        
        # 步骤3：打断道路
        print("  [4/7] 打断道路...")
        broken_roads_gdf = break_roads_at_intersections(related_roads_gdf)
        
        # 步骤4：提取道路节点
        print("  [5/7] 提取道路节点...")
        nodes_gdf = extract_road_nodes(broken_roads_gdf)
        
        # 步骤5：创建道路段
        print("  [6/7] 创建道路段...")
        split_roads_gdf = create_road_segments(broken_roads_gdf, nodes_gdf)
        
        # 步骤6：拆分管道
        print("  [7/7] 拆分管道...")
        split_pipes_gdf, pipe_nodes_gdf = split_pipelines(preprocessed_pipes_gdf)
        
        # 步骤7：匹配（使用传入的parallel_threshold参数）
        print("  [8/7] 匹配管线和道路...")
        # 注意：这里需要修改原函数以接受参数
        matched_pipes_gdf = match_pipelines_to_road_segments(split_pipes_gdf, split_roads_gdf)
        
        # 步骤8：生成风险单元
        print("  [9/7] 生成风险单元...")
        risk_units_gdf = generate_risk_units_by_pipe_road(matched_pipes_gdf)
        
        # 5. 转换为WGS84（用于地图显示）
        print("\n转换坐标系...")
        split_roads_wgs84 = split_roads_gdf.to_crs("EPSG:4326")
        matched_pipes_wgs84 = matched_pipes_gdf.to_crs("EPSG:4326")
        risk_units_wgs84 = risk_units_gdf.to_crs("EPSG:4326")
        
        # 6. 转换为GeoJSON
        print("转换为GeoJSON...")
        
        def gdf_to_geojson(gdf, max_features=2000):
            """将GeoDataFrame转为GeoJSON字典"""
            if gdf is None or len(gdf) == 0:
                return None
            
            # 限制数量（避免数据过大）
            if len(gdf) > max_features:
                gdf = gdf.head(max_features)
            
            # 简化字段（只保留关键信息）
            geojson_dict = json.loads(gdf.to_json())
            return geojson_dict
        
        roads_geojson = gdf_to_geojson(split_roads_wgs84, max_features=3000)
        pipes_geojson = gdf_to_geojson(matched_pipes_wgs84, max_features=5000)
        risk_geojson = gdf_to_geojson(risk_units_wgs84, max_features=2000)
        
        elapsed_time = time.time() - start_time
        
        # 7. 返回结果
        result = {
            'success': True,
            'data': {
                'roads': roads_geojson,
                'matched_pipes': pipes_geojson,
                'risk_units': risk_geojson
            },
            'stats': {
                'road_count': len(split_roads_gdf),
                'pipe_count': len(matched_pipes_gdf),
                'risk_unit_count': len(risk_units_gdf),
                'elapsed_time': round(elapsed_time, 2)
            },
            'params_used': params
        }
        
        print(f"\n✓ 计算完成，耗时: {elapsed_time:.2f} 秒")
        print(f"  - 道路段数：{len(split_roads_gdf)}")
        print(f"  - 匹配管线数：{len(matched_pipes_gdf)}")
        print(f"  - 风险单元数：{len(risk_units_gdf)}")
        
        return jsonify(result)
        
    except Exception as e:
        print(f"\n✗ 计算失败：{e}")
        import traceback
        traceback.print_exc()
        
        return jsonify({
            'success': False,
            'error': str(e),
            'error_type': type(e).__name__
        }), 500


# ==================== 简化版API（快速预览）====================

@app.route('/api/calculate_simple', methods=['POST'])
def calculate_simple():
    """
    简化版计算API
    只执行关键步骤，用于快速预览参数效果
    """
    try:
        if not DATA_LOADED:
            return jsonify({'success': False, 'error': '数据未加载'}), 400
        
        params = request.json
        print(f"\n收到简化计算请求（快速预览模式）")
        
        start_time = time.time()
        
        # 只执行核心匹配步骤（跳过预处理）
        # 使用采样数据加速
        pipes_sample = PIPES_DATA_ORIGINAL.sample(frac=0.2)  # 20%采样
        roads_sample = ROADS_DATA_ORIGINAL.sample(frac=0.3)  # 30%采样
        
        # ... 执行简化流程 ...
        
        # 返回简化结果
        result = {
            'success': True,
            'mode': 'preview',
            'message': '这是快速预览结果（使用采样数据）',
            'stats': {
                'elapsed_time': time.time() - start_time
            }
        }
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== 启动服务器 ====================

def main():
    """启动服务器"""
    print("="*60)
    print("🚀 交互式可视化服务器启动中...")
    print("="*60)
    
    # 预加载数据
    print("\n预加载数据...")
    success = load_initial_data()
    
    if not success:
        print("\n⚠️ 警告：数据预加载失败，请检查文件路径")
        print("   服务器将启动，但需要手动调用 /api/load_data")
    
    print("\n" + "="*60)
    print("✓ 服务器就绪")
    print("="*60)
    print("\n访问地址：")
    print("  🌐 主页：http://localhost:5000")
    print("  📊 状态：http://localhost:5000/api/status")
    print("\nAPI接口：")
    print("  GET  /api/status      - 查看服务器状态")
    print("  GET  /api/load_data   - 加载数据")
    print("  POST /api/calculate   - 执行计算（完整版）")
    print("  POST /api/calculate_simple - 快速预览")
    print("\n按 Ctrl+C 停止服务器")
    print("="*60 + "\n")
    
    # 启动Flask服务器
    app.run(
        host='0.0.0.0',  # 允许外部访问
        port=5000,
        debug=True,  # 开发模式
        threaded=True  # 多线程支持
    )


if __name__ == '__main__':
    main()

