"""
管线风险评估单元划分工具 - Streamlit界面
方案2：保留原脚本，只加交互界面
"""

import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
import os
import json
import zipfile
import tempfile
from pathlib import Path
import importlib.util
import sys

# 导入你原来的脚本
# 注意：因为文件名以数字开头，需要用importlib动态导入
script_name = "251223_01_new_risk_unit_division"
script_path = os.path.join(os.path.dirname(__file__), f"{script_name}.py")

# 动态加载模块
spec = importlib.util.spec_from_file_location(script_name, script_path)
script_module = importlib.util.module_from_spec(spec)
sys.modules[script_name] = script_module
spec.loader.exec_module(script_module)

# 导入需要的函数
preprocess_pipelines = script_module.preprocess_pipelines
sample_pipelines = script_module.sample_pipelines
break_roads_at_intersections = script_module.break_roads_at_intersections
extract_road_nodes = script_module.extract_road_nodes
sample_roads = script_module.sample_roads
create_road_segments = script_module.create_road_segments
split_pipelines = script_module.split_pipelines
match_pipelines_to_road_segments = script_module.match_pipelines_to_road_segments
enhance_nodes_with_poi = script_module.enhance_nodes_with_poi
generate_risk_units_by_pipe_road = script_module.generate_risk_units_by_pipe_road
generate_visualization_html = script_module.generate_visualization_html
filter_roads_near_pipelines = script_module.filter_roads_near_pipelines

# 创建编辑模式HTML生成函数

def generate_visualization_with_editing(output_path, roads_gdf=None, pipes_gdf=None,
                                         matched_pipes_gdf=None, risk_units_gdf=None,
                                         nodes_gdf=None):
    """
    增强版可视化 - 集成编辑模式
    保留所有原始功能，添加拆分/合并/改名功能
    """
    import json
    import geopandas as gpd
    import pandas as pd

    # 准备图层数据
    layers_data = {}
    center_lat, center_lon = 25.5, 103.8

    def gdf_to_geojson(gdf, max_features=2000, simplify_tolerance=0.0001):
        """将GeoDataFrame转为GeoJSON字符串"""
        if gdf is None or len(gdf) == 0:
            return None

        gdf_wgs84 = gdf.to_crs("EPSG:4326")

        if len(gdf_wgs84) > max_features:
            gdf_wgs84 = gdf_wgs84.head(max_features)

        if simplify_tolerance > 0:
            gdf_wgs84 = gdf_wgs84.copy()
            gdf_wgs84["geometry"] = gdf_wgs84["geometry"].simplify(simplify_tolerance)

        gdf_wgs84 = gdf_wgs84[gdf_wgs84.geometry.notna() & ~gdf_wgs84.geometry.is_empty]

        if len(gdf_wgs84) == 0:
            return None

        features = []
        for idx, row in gdf_wgs84.iterrows():
            try:
                geom = row.geometry
                if geom is None or geom.is_empty:
                    continue

                props = {}
                for col in gdf_wgs84.columns:
                    if col == "geometry":
                        continue
                    val = row[col]
                    if pd.isna(val):
                        props[col] = ""
                    elif isinstance(val, (int, float, str, bool)):
                        props[col] = val
                    else:
                        props[col] = str(val)

                feature = {
                    "type": "Feature",
                    "geometry": json.loads(gpd.GeoSeries([geom]).to_json())["features"][0]["geometry"],
                    "properties": props
                }
                features.append(feature)
            except:
                continue

        if len(features) == 0:
            return None

        return json.dumps({"type": "FeatureCollection", "features": features})

    # 转换各图层
    try:
        if roads_gdf is not None and len(roads_gdf) > 0:
            roads_json = gdf_to_geojson(roads_gdf, max_features=3000)
            if roads_json:
                layers_data["roads"] = roads_json
                bounds = roads_gdf.to_crs("EPSG:4326").total_bounds
                center_lon = (bounds[0] + bounds[2]) / 2
                center_lat = (bounds[1] + bounds[3]) / 2
    except Exception as e:
        pass

    try:
        if pipes_gdf is not None and len(pipes_gdf) > 0:
            pipes_json = gdf_to_geojson(pipes_gdf, max_features=5000)
            if pipes_json:
                layers_data["pipes"] = pipes_json
    except Exception as e:
        pass

    try:
        if matched_pipes_gdf is not None and len(matched_pipes_gdf) > 0:
            matched_json = gdf_to_geojson(matched_pipes_gdf, max_features=5000)
            if matched_json:
                layers_data["matched"] = matched_json
    except Exception as e:
        pass

    try:
        if risk_units_gdf is not None and len(risk_units_gdf) > 0:
            risk_json = gdf_to_geojson(risk_units_gdf, max_features=2000)
            if risk_json:
                layers_data["risk_units"] = risk_json
    except Exception as e:
        pass

    try:
        if nodes_gdf is not None and len(nodes_gdf) > 0:
            nodes_json = gdf_to_geojson(nodes_gdf, max_features=1000, simplify_tolerance=0)
            if nodes_json:
                layers_data["nodes"] = nodes_json
    except Exception as e:
        pass

    # 生成增强版HTML
    html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>管线风险单元可视化（含编辑）</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", sans-serif; }}
        #map {{ width: 100%; height: 100vh; }}
        
        /* 原始面板样式 */
        .info-panel {{
            position: absolute; top: 10px; right: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 380px;
            max-height: 90vh; overflow-y: auto;
        }}
        .info-panel h3 {{ margin-bottom: 10px; color: #333; }}
        .stats {{ font-size: 13px; color: #666; margin-bottom: 15px; }}
        .stats div {{ margin: 3px 0; }}
        .legend {{ margin-top: 15px; }}
        .legend-item {{ display: flex; align-items: center; margin: 5px 0; font-size: 12px; }}
        .legend-color {{ width: 20px; height: 4px; margin-right: 8px; }}
        .legend-circle {{ width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; }}
        .filter-section {{ margin-top: 15px; padding-top: 15px; border-top: 1px solid #eee; }}
        .filter-section label {{ display: block; margin: 5px 0; font-size: 13px; cursor: pointer; }}
        
        /* 编辑模式开关 */
        .edit-mode-toggle {{
            margin-top: 15px; padding-top: 15px; border-top: 2px solid #3498db;
        }}
        .edit-mode-toggle strong {{ font-size: 14px; color: #2c3e50; display: block; margin-bottom: 10px; }}
        .toggle-btn {{
            width: 100%; padding: 10px; border: none; border-radius: 6px;
            cursor: pointer; font-size: 13px; font-weight: bold; margin: 5px 0;
        }}
        .btn-edit-on {{ background: #27ae60; color: white; }}
        .btn-edit-off {{ background: #e74c3c; color: white; }}
        
        /* 编辑工具 */
        .edit-tools {{
            display: none; margin-top: 10px; padding-top: 10px; border-top: 1px solid #eee;
        }}
        .edit-tools button {{
            width: 100%; padding: 8px; margin: 5px 0;
            border: none; border-radius: 5px; cursor: pointer;
            font-size: 12px; font-weight: bold;
        }}
        .btn-rename {{ background: #3498db; color: white; }}
        .btn-split {{ background: #e74c3c; color: white; }}
        .btn-merge {{ background: #9b59b6; color: white; }}
        .btn-clear {{ background: #95a5a6; color: white; }}
        .edit-info {{ background: #ecf0f1; padding: 8px; border-radius: 4px; margin: 8px 0; font-size: 11px; }}
        
        /* 详情面板 */
        .detail-panel {{
            position: absolute; top: 10px; left: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 420px;
            max-height: 80vh; overflow-y: auto; display: none;
        }}
        .detail-panel h4 {{ margin-bottom: 10px; color: #333; display: flex; justify-content: space-between; }}
        .close-btn {{ cursor: pointer; font-size: 18px; color: #999; }}
        .close-btn:hover {{ color: #333; }}
        .detail-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        .detail-table td {{ padding: 6px 8px; border-bottom: 1px solid #eee; }}
        .detail-table td:first-child {{ font-weight: bold; color: #666; white-space: nowrap; width: 100px; }}
        .section-title {{ background: #f5f5f5; font-weight: bold; color: #333; }}
        .confidence-high {{ color: #27ae60; font-weight: bold; }}
        .confidence-low {{ color: #e74c3c; font-weight: bold; }}
        
        /* 编辑面板 */
        .edit-panel {{
            position: absolute; bottom: 10px; right: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 350px;
            display: none;
        }}
        .edit-panel h4 {{ margin-bottom: 10px; color: #333; }}
        .edit-panel label {{ display: block; margin: 8px 0 3px; font-size: 12px; font-weight: bold; }}
        .edit-panel input {{ width: 100%; padding: 6px; border: 1px solid #ddd; border-radius: 4px; }}
        .edit-panel button {{ width: 100%; margin-top: 8px; padding: 8px; }}
    </style>
</head>
<body>
    <div id="map"></div>
    
    <!-- 右侧信息面板 -->
    <div class="info-panel">
        <h3>🗺️ 管线风险单元可视化</h3>
        <div class="stats" id="stats"></div>
        
        <div class="filter-section">
            <strong>图层控制</strong>
            <label><input type="checkbox" id="layer-roads" checked> 🛣️ 道路</label>
            <label><input type="checkbox" id="layer-pipes"> 🔵 预处理后管线</label>
            <label><input type="checkbox" id="layer-matched"> 🟢 匹配结果（高置信度）</label>
            <label><input type="checkbox" id="layer-matched-low"> 🟡 匹配结果（低置信度）</label>
            <label><input type="checkbox" id="layer-risk" checked> 🟣 风险单元</label>
            <label><input type="checkbox" id="layer-nodes"> 📍 节点</label>
        </div>
        
        <div class="legend">
            <strong>图例</strong>
            <div class="legend-item"><div class="legend-color" style="background:#888"></div>道路</div>
            <div class="legend-item"><div class="legend-color" style="background:#3498db"></div>预处理后管线</div>
            <div class="legend-item"><div class="legend-color" style="background:#27ae60"></div>匹配（高置信度）</div>
            <div class="legend-item"><div class="legend-color" style="background:#f39c12"></div>匹配（低置信度）</div>
            <div class="legend-item"><div class="legend-color" style="background:#9b59b6; height:8px"></div>风险单元（高置信）</div>
            <div class="legend-item"><div class="legend-color" style="background:#c0392b; height:8px"></div>风险单元（低置信）</div>
        </div>
        
        <!-- 编辑模式开关 -->
        <div class="edit-mode-toggle">
            <strong>✏️ 编辑模式</strong>
            <button class="toggle-btn btn-edit-on" id="toggleEditMode" onclick="toggleEditMode()">开启编辑模式</button>
            
            <div class="edit-tools" id="editTools">
                <button class="btn-rename" onclick="startRenameMode()">✏️ 改名风险单元</button>
                <button class="btn-split" onclick="startSplitMode()">🔪 拆分风险单元</button>
                <button class="btn-merge" onclick="mergeRiskUnits()">🔗 合并风险单元</button>
                <button class="btn-clear" onclick="clearEditSelection()">✕ 清除选择</button>
                <button class="btn-export" onclick="exportEditLog()">💾 导出编辑日志</button>
                <div class="edit-info">
                    <div id="editSelectedCount">已选: 0 个</div>
                    <div>模式: <span id="editCurrentMode">查看</span></div>
                </div>
            </div>
        </div>
    </div>
    
    <!-- 左侧详情面板 -->
    <div class="detail-panel" id="detailPanel">
        <h4><span>📋 风险单元详情</span><span class="close-btn" onclick="closeDetailPanel()">✕</span></h4>
        <div id="detailContent"></div>
    </div>
    
    <!-- 底部编辑面板 -->
    <div class="edit-panel" id="editPanel">
        <h4>✏️ 编辑风险单元</h4>
        <label>风险单元ID:</label>
        <input type="text" id="editId" readonly style="background:#f5f5f5;">
        <label>名称:</label>
        <input type="text" id="editName" placeholder="输入新名称">
        <label>置信度:</label>
        <select id="editConf" style="width:100%; padding:6px;">
            <option value="高">高</option>
            <option value="低">低</option>
        </select>
        <button class="btn-rename" onclick="saveRename()">💾 保存</button>
        <button class="btn-clear" onclick="closeEditPanel()">✕ 关闭</button>
    </div>
    
    <script>
        // 坐标转换函数
        var PI = 3.1415926535897932384626;
        var a = 6378245.0;
        var ee = 0.00669342162296594323;
        function outOfChina(lng, lat) {{ return (lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271); }}
        function transformLat(x, y) {{ var ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x)); ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0; ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0; ret += (160.0 * Math.sin(y / 12.0 * PI) + 320 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0; return ret; }}
        function transformLng(x, y) {{ var ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x)); ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0; ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0; ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0; return ret; }}
        function wgs84ToGcj02(lng, lat) {{ if (outOfChina(lng, lat)) return [lng, lat]; var dLat = transformLat(lng - 105.0, lat - 35.0); var dLng = transformLng(lng - 105.0, lat - 35.0); var radLat = lat / 180.0 * PI; var magic = Math.sin(radLat); magic = 1 - ee * magic * magic; var sqrtMagic = Math.sqrt(magic); dLat = (dLat * 180.0) / ((a * (1 - ee)) / (magic * sqrtMagic) * PI); dLng = (dLng * 180.0) / (a / sqrtMagic * Math.cos(radLat) * PI); return [lng + dLng, lat + dLat]; }}
        function convertGeoJSON(geojson) {{ if (!geojson || !geojson.features) return geojson; geojson.features.forEach(function(feature) {{ if (feature.geometry) {{ convertGeometry(feature.geometry); }} }}); return geojson; }}
        function convertGeometry(geom) {{ if (geom.type === 'Point') {{ var converted = wgs84ToGcj02(geom.coordinates[0], geom.coordinates[1]); geom.coordinates = converted; }} else if (geom.type === 'LineString') {{ geom.coordinates = geom.coordinates.map(function(coord) {{ return wgs84ToGcj02(coord[0], coord[1]); }}); }} else if (geom.type === 'MultiLineString' || geom.type === 'Polygon') {{ geom.coordinates = geom.coordinates.map(function(ring) {{ return ring.map(function(coord) {{ return wgs84ToGcj02(coord[0], coord[1]); }}); }}); }} else if (geom.type === 'MultiPolygon') {{ geom.coordinates = geom.coordinates.map(function(polygon) {{ return polygon.map(function(ring) {{ return ring.map(function(coord) {{ return wgs84ToGcj02(coord[0], coord[1]); }}); }}); }}); }} }}
        
        // 初始化地图
        var centerConverted = wgs84ToGcj02({center_lon}, {center_lat});
        var map = L.map('map').setView([centerConverted[1], centerConverted[0]], 14);
        L.tileLayer('https://webrd0{{s}}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={{x}}&y={{y}}&z={{z}}', {{
            subdomains: ['1', '2', '3', '4'],
            attribution: '© 高德地图'
        }}).addTo(map);
        
        // 数据和状态
        var layersData = {json.dumps(layers_data)};
        var layers = {{}};
        var stats = {{}};
        var selectedLayer = null;
        var highlightedRoad = null;
        var roadsById = {{}};
        
        // 编辑模式状态
        var editMode = false;
        var editSubMode = 'view';  // 'view', 'rename', 'split'
        var editSelectedRisks = [];
        var editRiskLayers = {{}};
        var editingRisk = null;
        
        // 编辑历史记录
        var editHistory = {{
            renames: [],      // {{id, old_name, new_name, confidence}}
            splits: [],       // {{id, lat, lng, timestamp}}
            merges: [],       // {{ids: [], new_name, timestamp}}
            deletions: []     // {{id, timestamp}}
        }};
        
        // ============ 原始功能 ============
        function closeDetailPanel() {{
            document.getElementById('detailPanel').style.display = 'none';
            clearSelection();
        }}
        
        function clearSelection() {{
            if (selectedLayer) {{
                if (selectedLayer._originalStyle) {{
                    selectedLayer.setStyle(selectedLayer._originalStyle);
                }}
                selectedLayer = null;
            }}
            if (highlightedRoad) {{
                highlightedRoad.setStyle({{ color: '#888', weight: 2, opacity: 0.7 }});
                highlightedRoad = null;
            }}
        }}
        
        function createRiskUnitDetail(props) {{
            var html = '<table class="detail-table">';
            html += '<tr class="section-title"><td colspan="2">📍 基本信息</td></tr>';
            html += '<tr><td>单元ID</td><td>' + (props.risk_unit_id || '-') + '</td></tr>';
            html += '<tr><td>单元名称</td><td>' + (props.risk_unit_name || '-') + '</td></tr>';
            html += '<tr class="section-title"><td colspan="2">🛣️ 匹配道路</td></tr>';
            html += '<tr><td>道路名称</td><td><strong>' + (props.matched_road_name || '-') + '</strong></td></tr>';
            html += '<tr><td>路段ID</td><td>' + (props.matched_road_segment_id || '-') + '</td></tr>';
            html += '<tr class="section-title"><td colspan="2">📊 管线统计</td></tr>';
            html += '<tr><td>管线数量</td><td>' + (props.total_pipe_count || 0) + ' 条</td></tr>';
            html += '<tr><td>管线总长</td><td>' + (props.total_pipe_length_m ? props.total_pipe_length_m.toFixed(1) : 0) + ' 米</td></tr>';
            html += '<tr class="section-title"><td colspan="2">📈 匹配质量</td></tr>';
            var confLevel = props.confidence_level;
            html += '<tr><td>置信度</td><td>' + (confLevel === '高' ? '<span class="confidence-high">高</span>' : '<span class="confidence-low">低</span>') + '</td></tr>';
            html += '</table>';
            return html;
        }}
        
        function onRiskUnitClick(e) {{
            if (editMode) {{
                handleEditModeClick(e);
                return;
            }}
            
            // 原始查看模式
            var layer = e.target;
            var props = layer.feature.properties;
            clearSelection();
            layer._originalStyle = {{
                color: props.confidence_level === '高' ? '#9b59b6' : '#c0392b',
                weight: 5,
                opacity: 0.8
            }};
            layer.setStyle({{ color: '#00ff00', weight: 8, opacity: 1 }});
            selectedLayer = layer;
            
            var roadSegmentId = props.matched_road_segment_id;
            if (roadSegmentId && roadsById[roadSegmentId]) {{
                highlightedRoad = roadsById[roadSegmentId];
                highlightedRoad.setStyle({{ color: '#00ff00', weight: 6, opacity: 1 }});
                highlightedRoad.bringToFront();
            }}
            
            document.getElementById('detailContent').innerHTML = createRiskUnitDetail(props);
            document.getElementById('detailPanel').style.display = 'block';
            layer.bringToFront();
        }}
        
        // ============ 编辑模式功能 ============
        function toggleEditMode() {{
            editMode = !editMode;
            var btn = document.getElementById('toggleEditMode');
            var tools = document.getElementById('editTools');
            
            if (editMode) {{
                btn.textContent = '关闭编辑模式';
                btn.className = 'toggle-btn btn-edit-off';
                tools.style.display = 'block';
                alert('✅ 编辑模式已开启\\n\\n可以：\\n- 改名风险单元\\n- 拆分风险单元\\n- 合并风险单元');
            }} else {{
                btn.textContent = '开启编辑模式';
                btn.className = 'toggle-btn btn-edit-on';
                tools.style.display = 'none';
                clearEditSelection();
                editSubMode = 'view';
                document.getElementById('editCurrentMode').textContent = '查看';
            }}
        }}
        
        function handleEditModeClick(e) {{
            var layer = e.target;
            var props = layer.feature.properties;
            var riskId = props.risk_unit_id;
            
            if (editSubMode === 'rename') {{
                // 改名模式 - 点击后弹出编辑面板
                editingRisk = {{ id: riskId, layer: layer, props: props }};
                document.getElementById('editId').value = riskId;
                document.getElementById('editName').value = props.risk_unit_name || '';
                document.getElementById('editConf').value = props.confidence_level || '高';
                document.getElementById('editPanel').style.display = 'block';
                editSubMode = 'view';
                document.getElementById('editCurrentMode').textContent = '查看';
            }} else if (editSubMode === 'split') {{
                // 拆分模式
                if (editSelectedRisks.length === 0) {{
                    alert('请先选择一个风险单元！');
                    return;
                }}
                // 检查是否点击的是已选中的风险单元
                if (editSelectedRisks.includes(riskId)) {{
                    // 在已选中的风险单元上点击 -> 执行拆分
                    if (confirm('确定在此位置拆分风险单元？\\n\\n单元ID: ' + riskId)) {{
                        splitRiskUnit(riskId, e.latlng);
                    }}
                }} else {{
                    alert('请在已选中的风险单元上点击位置！');
                }}
            }} else {{
                // 选择模式 - 切换选中状态
                toggleRiskSelection(riskId, layer);
            }}
        }}
        
        function toggleRiskSelection(riskId, layer) {{
            var idx = editSelectedRisks.indexOf(riskId);
            if (idx > -1) {{
                // 取消选中
                editSelectedRisks.splice(idx, 1);
                var props = layer.feature.properties;
                layer.setStyle({{
                    color: props.confidence_level === '高' ? '#9b59b6' : '#c0392b',
                    weight: 5
                }});
            }} else {{
                // 选中
                editSelectedRisks.push(riskId);
                layer.setStyle({{ color: '#ffff00', weight: 7 }});
            }}
            document.getElementById('editSelectedCount').textContent = editSelectedRisks.length;
        }}
        
        function startRenameMode() {{
            editSubMode = 'rename';
            document.getElementById('editCurrentMode').textContent = '改名';
            clearEditSelection();
            alert('💡 改名模式已启动\\n\\n请点击任意风险单元进行改名');
        }}
        
        function startSplitMode() {{
            if (editSelectedRisks.length !== 1) {{
                alert('❌ 请先选择一个风险单元！');
                return;
            }}
            editSubMode = 'split';
            document.getElementById('editCurrentMode').textContent = '拆分';
            alert('💡 拆分模式已启动\\n\\n请在选中的风险单元上点击位置进行拆分');
        }}
        
        function splitRiskUnit(riskId, latlng) {{
            // 记录拆分操作
            editHistory.splits.push({{
                id: riskId,
                lat: latlng.lat,
                lng: latlng.lng,
                timestamp: new Date().toISOString()
            }});
            
            alert('✅ 拆分位置已记录\\n\\n坐标: ' + latlng.lat.toFixed(6) + ', ' + latlng.lng.toFixed(6) + '\\n\\n💡 导出编辑日志后可在Streamlit中应用');
            editSubMode = 'view';
            document.getElementById('editCurrentMode').textContent = '查看';
            clearEditSelection();
            updateEditCount();
        }}
        
        function mergeRiskUnits() {{
            if (editSelectedRisks.length < 2) {{
                alert('❌ 请至少选择2个风险单元！');
                return;
            }}
            var newName = prompt('请输入合并后的风险单元名称:', '合并风险单元');
            if (newName) {{
                // 记录合并操作
                editHistory.merges.push({{
                    ids: editSelectedRisks.slice(), // 复制数组
                    new_name: newName,
                    timestamp: new Date().toISOString()
                }});
                
                alert('✅ 合并操作已记录\\n合并单元数: ' + editSelectedRisks.length + '\\n新名称: ' + newName + '\\n\\n💡 导出编辑日志后可在Streamlit中应用');
                clearEditSelection();
                updateEditCount();
            }}
        }}
        
        function saveRename() {{
            if (!editingRisk) return;
            var newName = document.getElementById('editName').value;
            var newConf = document.getElementById('editConf').value;
            if (!newName) {{
                alert('❌ 请输入名称！');
                return;
            }}
            
            var oldName = editingRisk.props.risk_unit_name || '';
            var oldConf = editingRisk.props.confidence_level || '高';
            
            // 记录到编辑历史
            editHistory.renames.push({{
                id: editingRisk.id,
                old_name: oldName,
                new_name: newName,
                old_confidence: oldConf,
                new_confidence: newConf,
                timestamp: new Date().toISOString()
            }});
            
            // 应用修改
            editingRisk.props.risk_unit_name = newName;
            editingRisk.props.confidence_level = newConf;
            
            alert('✅ 已保存修改\\n新名称: ' + newName + '\\n\\n💡 记得导出编辑日志！');
            closeEditPanel();
            updateEditCount();
        }}
        
        function closeEditPanel() {{
            document.getElementById('editPanel').style.display = 'none';
            editingRisk = null;
        }}
        
        function clearEditSelection() {{
            editSelectedRisks.forEach(function(riskId) {{
                var layer = editRiskLayers[riskId];
                if (layer) {{
                    var props = layer.feature.properties;
                    layer.setStyle({{
                        color: props.confidence_level === '高' ? '#9b59b6' : '#c0392b',
                        weight: 5
                    }});
                }}
            }});
            editSelectedRisks = [];
            document.getElementById('editSelectedCount').textContent = '0';
        }}
        
        // 更新编辑计数
        function updateEditCount() {{
            var total = editHistory.renames.length + editHistory.splits.length + editHistory.merges.length;
            var msg = '已选: ' + editSelectedRisks.length + ' 个 | 编辑: ' + total + ' 次';
            document.getElementById('editSelectedCount').textContent = msg;
        }}
        
        // 导出编辑日志
        function exportEditLog() {{
            var total = editHistory.renames.length + editHistory.splits.length + editHistory.merges.length;
            if (total === 0) {{
                alert('❌ 没有任何编辑记录！');
                return;
            }}
            
            var log = {{
                version: '1.0',
                created_at: new Date().toISOString(),
                total_edits: total,
                renames: editHistory.renames,
                splits: editHistory.splits,
                merges: editHistory.merges
            }};
            
            var json = JSON.stringify(log, null, 2);
            var blob = new Blob([json], {{type: 'application/json'}});
            var url = URL.createObjectURL(blob);
            var link = document.createElement('a');
            link.href = url;
            link.download = 'risk_units_edit_log_' + Date.now() + '.json';
            link.click();
            
            alert('✅ 编辑日志已导出\\n\\n共 ' + total + ' 项编辑：\\n- 改名: ' + editHistory.renames.length + '\\n- 拆分: ' + editHistory.splits.length + '\\n- 合并: ' + editHistory.merges.length + '\\n\\n💡 请上传到Streamlit应用编辑');
        }}
        
        // ============ 加载图层 ============
        if (layersData.roads) {{
            var roadsData = convertGeoJSON(JSON.parse(layersData.roads));
            stats.roads = roadsData.features.length;
            layers.roads = L.geoJSON(roadsData, {{
                style: {{ color: '#888', weight: 2, opacity: 0.7 }},
                onEachFeature: function(f, l) {{
                    if (f.properties.road_segment_id) {{
                        roadsById[f.properties.road_segment_id] = l;
                    }}
                }}
            }});
            layers.roads.addTo(map);
        }}
        
        if (layersData.pipes) {{
            var pipesData = convertGeoJSON(JSON.parse(layersData.pipes));
            stats.pipes = pipesData.features.length;
            layers.pipes = L.geoJSON(pipesData, {{
                style: {{ color: '#3498db', weight: 3, opacity: 0.8 }}
            }});
        }}
        
        if (layersData.matched) {{
            var matchedData = convertGeoJSON(JSON.parse(layersData.matched));
            var highConf = {{ type: 'FeatureCollection', features: [] }};
            var lowConf = {{ type: 'FeatureCollection', features: [] }};
            matchedData.features.forEach(function(f) {{
                if (f.properties.confidence_level === '高') {{
                    highConf.features.push(f);
                }} else {{
                    lowConf.features.push(f);
                }}
            }});
            stats.matched_high = highConf.features.length;
            stats.matched_low = lowConf.features.length;
            layers.matched = L.geoJSON(highConf, {{
                style: {{ color: '#27ae60', weight: 3, opacity: 0.9 }}
            }});
            layers.matched_low = L.geoJSON(lowConf, {{
                style: {{ color: '#f39c12', weight: 3, opacity: 0.9 }}
            }});
        }}
        
        if (layersData.risk_units) {{
            var riskData = convertGeoJSON(JSON.parse(layersData.risk_units));
            stats.risk_units = riskData.features.length;
            stats.risk_high = 0;
            stats.risk_low = 0;
            riskData.features.forEach(function(f) {{
                if (f.properties.confidence_level === '高') stats.risk_high++;
                else stats.risk_low++;
            }});
            layers.risk = L.geoJSON(riskData, {{
                style: function(f) {{
                    return {{
                        color: f.properties.confidence_level === '高' ? '#9b59b6' : '#c0392b',
                        weight: 5,
                        opacity: 0.8
                    }};
                }},
                onEachFeature: function(f, l) {{
                    l.on('click', onRiskUnitClick);
                    l.on('mouseover', function(e) {{
                        if (l !== selectedLayer && !editMode) {{
                            l.setStyle({{ weight: 7, opacity: 1 }});
                        }}
                    }});
                    l.on('mouseout', function(e) {{
                        if (l !== selectedLayer && !editMode) {{
                            l.setStyle({{
                                color: f.properties.confidence_level === '高' ? '#9b59b6' : '#c0392b',
                                weight: 5,
                                opacity: 0.8
                            }});
                        }}
                    }});
                    editRiskLayers[f.properties.risk_unit_id] = l;
                }}
            }});
            layers.risk.addTo(map);
        }}
        
        if (layersData.nodes) {{
            var nodesData = convertGeoJSON(JSON.parse(layersData.nodes));
            stats.nodes = nodesData.features.length;
            layers.nodes = L.geoJSON(nodesData, {{
                pointToLayer: function(f, latlng) {{
                    return L.circleMarker(latlng, {{
                        radius: 5,
                        fillColor: '#e74c3c',
                        color: '#fff',
                        weight: 1,
                        opacity: 1,
                        fillOpacity: 0.8
                    }});
                }}
            }});
        }}
        
        // 统计信息
        var statsHtml = '';
        if (stats.roads) statsHtml += '<div>🛣️ 道路段：' + stats.roads + ' 条</div>';
        if (stats.pipes) statsHtml += '<div>🔵 管线：' + stats.pipes + ' 条</div>';
        if (stats.matched_high !== undefined) statsHtml += '<div>🟢 匹配（高置信）：' + stats.matched_high + ' 条</div>';
        if (stats.matched_low !== undefined) statsHtml += '<div>🟡 匹配（低置信）：' + stats.matched_low + ' 条</div>';
        if (stats.risk_units) {{
            statsHtml += '<div>🟣 风险单元：' + stats.risk_units + ' 个</div>';
            statsHtml += '<div style="padding-left:20px;font-size:11px;">高置信：' + stats.risk_high + ' / 低置信：' + stats.risk_low + '</div>';
        }}
        if (stats.nodes) statsHtml += '<div>📍 节点：' + stats.nodes + ' 个</div>';
        document.getElementById('stats').innerHTML = statsHtml;
        
        // 图层控制
        document.getElementById('layer-roads').onchange = function() {{
            if (this.checked && layers.roads) map.addLayer(layers.roads);
            else if (layers.roads) map.removeLayer(layers.roads);
        }};
        document.getElementById('layer-pipes').onchange = function() {{
            if (this.checked && layers.pipes) map.addLayer(layers.pipes);
            else if (layers.pipes) map.removeLayer(layers.pipes);
        }};
        document.getElementById('layer-matched').onchange = function() {{
            if (this.checked && layers.matched) map.addLayer(layers.matched);
            else if (layers.matched) map.removeLayer(layers.matched);
        }};
        document.getElementById('layer-matched-low').onchange = function() {{
            if (this.checked && layers.matched_low) map.addLayer(layers.matched_low);
            else if (layers.matched_low) map.removeLayer(layers.matched_low);
        }};
        document.getElementById('layer-risk').onchange = function() {{
            if (this.checked && layers.risk) map.addLayer(layers.risk);
            else if (layers.risk) map.removeLayer(layers.risk);
        }};
        document.getElementById('layer-nodes').onchange = function() {{
            if (this.checked && layers.nodes) map.addLayer(layers.nodes);
            else if (layers.nodes) map.removeLayer(layers.nodes);
        }};
        
        // 点击地图空白处关闭详情面板
        map.on('click', function(e) {{
            if (!e.originalEvent.target.closest('.leaflet-interactive')) {{
                if (!editMode) closeDetailPanel();
            }}
        }});
        
        // 自动定位
        var allLayers = [];
        if (layers.roads) allLayers.push(layers.roads);
        if (layers.risk) allLayers.push(layers.risk);
        if (allLayers.length > 0) {{
            var group = L.featureGroup(allLayers);
            map.fitBounds(group.getBounds().pad(0.1));
        }}
    </script>
</body>
</html>'''

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    return True
    """
    生成编辑模式的交互式HTML界面
    支持拆分管线、合并风险单元、编辑属性
    """
    import json
    import geopandas as gpd

    def gdf_to_geojson(gdf):
        """转换GeoDataFrame为GeoJSON字符串"""
        if gdf is None or len(gdf) == 0:
            return "{}"
        gdf_wgs84 = gdf.to_crs("EPSG:4326")
        return gdf_wgs84.to_json()

    # 准备数据
    pipes_json = gdf_to_geojson(matched_pipes_gdf)
    risk_json = gdf_to_geojson(risk_units_gdf)
    roads_json = gdf_to_geojson(road_segments)

    # 计算中心点
    if risk_units_gdf is not None and len(risk_units_gdf) > 0:
        bounds = risk_units_gdf.to_crs("EPSG:4326").total_bounds
        center_lon = (bounds[0] + bounds[2]) / 2
        center_lat = (bounds[1] + bounds[3]) / 2
    else:
        center_lon, center_lat = 103.8, 25.5

    html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>管线编辑器</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", sans-serif; }}
        #map {{ width: 100%; height: 100vh; }}
        .toolbar {{
            position: absolute; top: 10px; left: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2);
        }}
        .toolbar button {{
            display: block; width: 100%; padding: 8px; margin: 5px 0;
            border: none; border-radius: 4px; cursor: pointer;
            font-size: 14px; font-weight: bold;
        }}
        .btn-split {{ background: #e74c3c; color: white; }}
        .btn-merge {{ background: #3498db; color: white; }}
        .btn-clear {{ background: #95a5a6; color: white; }}
        .btn-export {{ background: #27ae60; color: white; }}
        button:hover {{ opacity: 0.8; }}
        .edit-panel {{
            position: absolute; top: 10px; right: 10px; z-index: 1000;
            background: white; padding: 15px; border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2); max-width: 350px;
            display: none;
        }}
        .edit-panel h4 {{ margin-bottom: 10px; }}
        .edit-panel label {{ display: block; margin: 8px 0 3px; font-size: 13px; }}
        .edit-panel input, .edit-panel select {{ width: 100%; padding: 6px; border: 1px solid #ddd; border-radius: 4px; }}
        .edit-panel button {{ width: 100%; margin-top: 10px; padding: 8px; }}
        .status {{ position: absolute; bottom: 10px; left: 10px; z-index: 1000;
                  background: rgba(255,255,255,0.9); padding: 10px; border-radius: 4px;
                  font-size: 12px; }}
    </style>
</head>
<body>
    <div id="map"></div>
    <div class="toolbar">
        <h4>🛠️ 编辑工具</h4>
        <button class="btn-split" onclick="enableSplitMode()">🔪 拆分管线</button>
        <button class="btn-merge" onclick="mergeSelected()">🔗 合并选中管线</button>
        <button class="btn-clear" onclick="clearSelection()">✕ 清除选择</button>
        <button class="btn-export" onclick="exportData()">💾 导出数据</button>
        <div style="margin-top:15px; padding-top:10px; border-top:1px solid #eee; font-size:12px;">
            <div>已选择: <span id="selectedCount">0</span> 条</div>
            <div style="margin-top:5px;">模式: <span id="currentMode">查看</span></div>
        </div>
    </div>
    <div class="edit-panel" id="editPanel">
        <h4>✏️ 编辑属性</h4>
        <label>对象ID:</label>
        <input type="text" id="editId" readonly>
        <label>名称:</label>
        <input type="text" id="editName" placeholder="输入名称">
        <label>置信度:</label>
        <select id="editConfidence">
            <option value="高">高</option>
            <option value="低">低</option>
        </select>
        <button class="btn-export" onclick="saveEdit()">💾 保存修改</button>
        <button class="btn-clear" onclick="closeEditPanel()">✕ 关闭</button>
    </div>
    <div class="status" id="status">准备就绪</div>
    <script>
        var map = L.map('map').setView([{center_lat}, {center_lon}], 14);
        L.tileLayer('https://webrd0{{s}}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={{x}}&y={{y}}&z={{z}}', {{
            subdomains: ['1', '2', '3', '4']
        }}).addTo(map);
        
        var pipesData = {pipes_json};
        var riskData = {risk_json};
        var roadsData = {roads_json};
        
        var selectedPipes = [];
        var currentMode = 'view';
        var pipeLayers = {{}};
        
        function setStatus(msg) {{ document.getElementById('status').textContent = msg; }}
        function updateMode(mode) {{ 
            currentMode = mode; 
            document.getElementById('currentMode').textContent = mode; 
        }}
        
        // 加载道路
        if (roadsData && roadsData.features) {{
            L.geoJSON(roadsData, {{ style: {{ color: '#888', weight: 1, opacity: 0.4 }} }}).addTo(map);
        }}
        
        // 加载风险单元
        if (riskData && riskData.features) {{
            L.geoJSON(riskData, {{
                style: function(f) {{
                    return {{ color: f.properties.confidence_level === '高' ? '#9b59b6' : '#c0392b', weight: 3, opacity: 0.6 }};
                }}
            }}).addTo(map);
        }}
        
        // 加载管线（可点击）
        if (pipesData && pipesData.features) {{
            pipesData.features.forEach(function(feature, idx) {{
                var pipeId = feature.properties.pipe_id || 'pipe_' + idx;
                var layer = L.geoJSON(feature, {{
                    style: {{ color: feature.properties.confidence_level === '高' ? '#27ae60' : '#f39c12', weight: 3, opacity: 0.8 }},
                    onEachFeature: function(f, l) {{ l.on('click', function(e) {{ onPipeClick(pipeId, f, l, e); }}); }}
                }}).addTo(map);
                pipeLayers[pipeId] = {{ feature: feature, layer: layer, selected: false }};
            }});
        }}
        
        function onPipeClick(pipeId, feature, layer, e) {{
            if (currentMode === 'split') {{
                if (confirm('确定在此位置拆分管线？')) {{
                    alert('拆分点: ' + e.latlng.lat.toFixed(6) + ', ' + e.latlng.lng.toFixed(6));
                    setStatus('拆分功能需要后端支持');
                    updateMode('查看');
                }}
            }} else {{
                togglePipeSelection(pipeId, layer);
            }}
        }}
        
        function togglePipeSelection(pipeId, layer) {{
            var pipe = pipeLayers[pipeId];
            if (pipe.selected) {{
                pipe.selected = false;
                layer.setStyle({{ color: pipe.feature.properties.confidence_level === '高' ? '#27ae60' : '#f39c12', weight: 3 }});
                selectedPipes = selectedPipes.filter(function(p) {{ return p !== pipeId; }});
            }} else {{
                pipe.selected = true;
                layer.setStyle({{ color: '#ffff00', weight: 5 }});
                selectedPipes.push(pipeId);
            }}
            document.getElementById('selectedCount').textContent = selectedPipes.length;
        }}
        
        function enableSplitMode() {{
            if (selectedPipes.length !== 1) {{ alert('请先选择一条管线！'); return; }}
            updateMode('拆分');
            setStatus('请在管线上点击位置进行拆分');
        }}
        
        function mergeSelected() {{
            if (selectedPipes.length < 2) {{ alert('请至少选择2条管线！'); return; }}
            var name = prompt('请输入新风险单元名称:', '新风险单元');
            if (name) {{
                alert('已合并 ' + selectedPipes.length + ' 条管线为: ' + name);
                clearSelection();
            }}
        }}
        
        function clearSelection() {{
            selectedPipes.forEach(function(pipeId) {{
                var pipe = pipeLayers[pipeId];
                pipe.selected = false;
                pipe.layer.setStyle({{ color: pipe.feature.properties.confidence_level === '高' ? '#27ae60' : '#f39c12', weight: 3 }});
            }});
            selectedPipes = [];
            document.getElementById('selectedCount').textContent = '0';
            updateMode('查看');
        }}
        
        function saveEdit() {{ alert('编辑功能需要后端支持'); }}
        function closeEditPanel() {{ document.getElementById('editPanel').style.display = 'none'; }}
        function exportData() {{
            var data = {{ pipes: [], selected: selectedPipes }};
            Object.keys(pipeLayers).forEach(function(id) {{ data.pipes.push(pipeLayers[id].feature); }});
            var blob = new Blob([JSON.stringify(data, null, 2)], {{type: 'application/json'}});
            var url = URL.createObjectURL(blob);
            var link = document.createElement('a');
            link.href = url;
            link.download = 'edited_data.json';
            link.click();
            setStatus('数据已导出');
        }}
    </script>
</body>
</html>'''

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)


# ============================================================================
# 页面配置
# ============================================================================
st.set_page_config(
    page_title="管线风险评估工具",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.title("🛠️ 管线风险评估单元划分工具")
st.markdown("---")

# ============================================================================
# 侧边栏 - 文件上传
# ============================================================================
st.sidebar.header("📁 数据上传")

road_file = st.sidebar.file_uploader(
    "上传道路数据 (必须是.zip)",
    type=['zip'],
    help="请将所有shapefile文件（.shp, .shx, .dbf, .prj等）打包成.zip后上传"
)

pipeline_file = st.sidebar.file_uploader(
    "上传管线数据 (.json/.geojson)",
    type=['json', 'geojson']
)

st.sidebar.markdown("---")

# ============================================================================
# 侧边栏 - 参数设置
# ============================================================================
st.sidebar.header("⚙️ 参数设置")

# 管线预处理参数
with st.sidebar.expander("管线预处理参数", expanded=True):
    gap_tolerance = st.slider(
        "T型连接容差(米)",
        min_value=10.0,
        max_value=100.0,
        value=35.0,
        step=5.0,
        help="管线端点到最近线的距离小于此值时进行T型连接"
    )

    snap_tolerance = st.slider(
        "端点捕捉容差(米)",
        min_value=5.0,
        max_value=50.0,
        value=25.0,
        step=5.0,
        help="距离小于此值的端点会被合并"
    )

    dangle_length = st.slider(
        "悬挂端长度(米)",
        min_value=20.0,
        max_value=200.0,
        value=80.0,
        step=10.0,
        help="短于此长度的悬挂端会被删除"
    )

    collinear_dist = st.slider(
        "共线连接距离(米)",
        min_value=5.0,
        max_value=50.0,
        value=10.0,
        step=5.0,
        help="方向一致且距离小于此值的线段会被连接"
    )

# 采样参数
with st.sidebar.expander("采样参数", expanded=True):
    pipeline_sample_interval = st.slider(
        "管线采样间隔(米)",
        min_value=10.0,
        max_value=100.0,
        value=50.0,
        step=10.0,
        help="管线采样点之间的距离"
    )

    pipeline_buffer_dist = st.slider(
        "管线缓冲距离(米)",
        min_value=50.0,
        max_value=500.0,
        value=200.0,
        step=50.0,
        help="只处理此距离内的道路"
    )

    road_sample_interval = st.slider(
        "道路采样间隔(米)",
        min_value=10.0,
        max_value=100.0,
        value=30.0,
        step=10.0,
        help="道路采样点之间的距离"
    )

    min_road_sample_interval = st.slider(
        "最小道路采样间隔(米)",
        min_value=5.0,
        max_value=30.0,
        value=10.0,
        step=5.0,
        help="短道路的最小采样间隔"
    )

# 道路节点参数
with st.sidebar.expander("道路节点参数", expanded=True):
    node_merge_tolerance = st.slider(
        "节点合并容差(米)",
        min_value=0.5,
        max_value=10.0,
        value=2.0,
        step=0.5,
        help="距离小于此值的节点会被合并"
    )

    angle_threshold = st.slider(
        "弯折点角度阈值(度)",
        min_value=10,
        max_value=60,
        value=30,
        step=5,
        help="角度变化小于此值的不算拐点"
    )

# 匹配参数
with st.sidebar.expander("匹配参数", expanded=True):
    parallel_threshold = st.slider(
        "平行角度阈值(度)",
        min_value=10,
        max_value=60,
        value=30,
        step=5,
        help="管线与道路夹角小于此值认为平行"
    )

    max_match_distance = st.slider(
        "最大匹配距离(米)",
        min_value=20,
        max_value=100,
        value=50,
        step=5,
        help="管线到道路距离超过此值不匹配"
    )

# POI增强（可选）
with st.sidebar.expander("POI增强（可选）", expanded=False):
    use_poi = st.checkbox("启用POI命名", value=False)

    if use_poi:
        amap_key = st.text_input(
            "高德API Key",
            type="password",
            help="需要高德开放平台的API Key"
        )

        max_poi_calls = st.number_input(
            "最大POI调用次数",
            min_value=0,
            max_value=1000,
            value=300,
            help="控制API调用次数，避免超额"
        )

st.sidebar.markdown("---")

# ============================================================================
# 运行按钮
# ============================================================================
# 初始化session_state
if 'results' not in st.session_state:
    st.session_state.results = None
if 'processing' not in st.session_state:
    st.session_state.processing = False

run_button = st.sidebar.button("🚀 开始运行", type="primary", width="stretch")
st.sidebar.info("💡 提示：修改参数后点击运行按钮查看新结果")

# 如果点击了按钮，设置processing状态
if run_button:
    st.session_state.processing = True
    st.session_state.results = None  # 清除旧结果

# ============================================================================
# 主界面 - 文件状态
# ============================================================================
col1, col2 = st.columns(2)

with col1:
    if road_file:
        st.success("✅ 道路数据已上传")
    else:
        st.warning("⚠️ 请上传道路数据")

with col2:
    if pipeline_file:
        st.success("✅ 管线数据已上传")
    else:
        st.warning("⚠️ 请上传管线数据")

st.markdown("---")

# ============================================================================
# 主处理流程
# ============================================================================
if st.session_state.processing:
    if not road_file or not pipeline_file:
        st.error("❌ 请先上传道路和管线数据")
        st.session_state.processing = False
        st.stop()

    # 创建进度条
    progress_bar = st.progress(0)
    status_text = st.empty()

    try:
        # 创建临时目录
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # ========================================
            # 步骤0：读取数据
            # ========================================
            status_text.text("📂 正在读取数据...")
            progress_bar.progress(5)

            # 读取道路数据（zip格式）
            road_zip_path = temp_path / "roads.zip"
            with open(road_zip_path, 'wb') as f:
                f.write(road_file.read())
            with zipfile.ZipFile(road_zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_path / "roads")

            # 递归查找.shp文件（支持在子文件夹里）
            shp_files = list((temp_path / "roads").rglob("*.shp"))
            if not shp_files:
                st.error("❌ ZIP文件中没有找到.shp文件")
                st.info("💡 提示：请确保ZIP文件里包含 .shp 文件")
                st.stop()

            # 如果找到多个.shp，显示给用户选择
            if len(shp_files) > 1:
                st.warning(f"⚠️ 找到 {len(shp_files)} 个.shp文件，使用第一个：{shp_files[0].name}")

            roads_gdf = gpd.read_file(shp_files[0])

            # 读取管线数据
            pipelines_gdf = gpd.read_file(pipeline_file)

            st.success(f"✅ 读取完成：道路 {len(roads_gdf)} 条，管线 {len(pipelines_gdf)} 条")

            # ========================================
            # 坐标系转换（确保使用米制投影）
            # ========================================
            target_crs = "EPSG:32648"  # WGS84 / UTM Zone 48N（适合曲靖市）

            # 处理道路数据
            if roads_gdf.crs is None:
                st.warning("⚠️ 道路数据没有坐标系，假定为WGS84经纬度")
                roads_gdf = roads_gdf.set_crs("EPSG:4326")

            # 检查是否需要转换（经纬度系统需要转换）
            if roads_gdf.crs.is_geographic:
                st.info(f"📍 转换道路坐标系：{roads_gdf.crs} → UTM 48N (米制)")
                roads_gdf = roads_gdf.to_crs(target_crs)
            elif roads_gdf.crs.to_string() != target_crs:
                st.info(f"📍 转换道路坐标系到UTM 48N")
                roads_gdf = roads_gdf.to_crs(target_crs)

            # 处理管线数据
            if pipelines_gdf.crs is None:
                st.warning("⚠️ 管线数据没有坐标系，假定为WGS84经纬度")
                pipelines_gdf = pipelines_gdf.set_crs("EPSG:4326")

            if pipelines_gdf.crs.is_geographic:
                st.info(f"📍 转换管线坐标系：{pipelines_gdf.crs} → UTM 48N (米制)")
                pipelines_gdf = pipelines_gdf.to_crs(target_crs)
            elif pipelines_gdf.crs.to_string() != target_crs:
                st.info(f"📍 转换管线坐标系到UTM 48N")
                pipelines_gdf = pipelines_gdf.to_crs(target_crs)

            # ========================================
            # 步骤1：预处理管线
            # ========================================
            status_text.text("🔧 正在预处理管线...")
            progress_bar.progress(15)

            preprocessed_pipelines = preprocess_pipelines(
                pipelines_gdf,
                gap_tolerance=gap_tolerance,
                snap_tolerance=snap_tolerance,
                dangle_length=dangle_length,
                collinear_dist=collinear_dist
                # 传递其他参数...
            )

            # ========================================
            # 步骤2-4：采样、筛选、打断道路、提取节点
            # ========================================
            status_text.text("🛣️ 正在处理道路...")
            progress_bar.progress(30)

            # 管线采样
            pipeline_samples = sample_pipelines(
                preprocessed_pipelines,
                sample_interval=pipeline_sample_interval
            )

            # 筛选道路（只处理管线附近的道路）
            filtered_roads = filter_roads_near_pipelines(
                roads_gdf,
                pipeline_samples,
                buffer_dist=pipeline_buffer_dist
            )

            # 打断道路
            broken_roads = break_roads_at_intersections(filtered_roads)

            # 提取节点
            nodes_gdf = extract_road_nodes(
                broken_roads,
                node_merge_tolerance=node_merge_tolerance,
                angle_threshold=angle_threshold
            )

            # ========================================
            # 步骤5-7：道路采样、创建道路段、拆分管线
            # ========================================
            status_text.text("🔀 正在拆分管线和道路...")
            progress_bar.progress(50)

            road_samples = sample_roads(
                filtered_roads,
                road_sample_interval=road_sample_interval,
                min_road_sample_interval=min_road_sample_interval
            )

            road_segments = create_road_segments(
                broken_roads,
                nodes_gdf,
                node_merge_tolerance=node_merge_tolerance
            )

            split_pipes, pipe_nodes = split_pipelines(
                preprocessed_pipelines,
                angle_threshold=angle_threshold
            )

            # ========================================
            # 步骤8：匹配管线到道路
            # ========================================
            status_text.text("🔗 正在匹配管线到道路...")
            progress_bar.progress(70)

            matched_result = match_pipelines_to_road_segments(
                split_pipes,
                road_segments,
                parallel_threshold=parallel_threshold,
                max_match_distance=max_match_distance
            )

            # ========================================
            # 步骤8.5：POI增强（可选）
            # ========================================
            if use_poi and amap_key:
                status_text.text("📍 正在调用高德API增强命名...")
                progress_bar.progress(80)

                enhanced_nodes = enhance_nodes_with_poi(
                    nodes_gdf,
                    matched_result,
                    api_key=amap_key,
                    max_calls=max_poi_calls
                )
                nodes_gdf = enhanced_nodes

            # ========================================
            # 步骤9：生成风险单元
            # ========================================
            status_text.text("📊 正在生成风险单元...")
            progress_bar.progress(90)

            risk_units_gdf = generate_risk_units_by_pipe_road(
                matched_result,
                road_segments,
                nodes_gdf
            )

            # ========================================
            # 保存结果到session_state
            # ========================================
            st.session_state.results = {
                'risk_units_gdf': risk_units_gdf,
                'matched_result': matched_result,
                'road_segments': road_segments,
                'roads_gdf': roads_gdf,
                'nodes_gdf': nodes_gdf  # 添加节点数据
            }
            st.session_state.processing = False

            # ========================================
            # 完成
            # ========================================
            progress_bar.progress(100)
            status_text.text("✅ 处理完成！")

            # 清除进度条和状态文本
            import time
            time.sleep(0.5)  # 让用户看到完成提示
            progress_bar.empty()
            status_text.empty()

            st.rerun()  # 重新运行以显示结果

    except Exception as e:
        st.error(f"❌ 处理过程中出错：{str(e)}")
        st.exception(e)
        st.session_state.processing = False

# ============================================================================
# 显示保存的结果
# ============================================================================
if st.session_state.results is not None:
    results = st.session_state.results
    risk_units_gdf = results['risk_units_gdf']
    matched_result = results['matched_result']
    road_segments = results['road_segments']
    roads_gdf = results.get('roads_gdf')

    st.success(f"🎉 处理完成！生成了 {len(risk_units_gdf)} 个风险单元")

    # ========================================
    # 显示结果统计
    # ========================================
    st.markdown("---")
    st.subheader("📊 处理结果统计")

    try:
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("风险单元数量", f"{len(risk_units_gdf)} 个")

        with col2:
            total_length = risk_units_gdf['total_pipe_length_m'].sum()
            st.metric("管线总长度", f"{total_length:.0f} 米")

        with col3:
            high_conf = len(risk_units_gdf[risk_units_gdf['confidence_level'] == '高'])
            st.metric("高置信度单元", f"{high_conf} 个")

        with col4:
            need_check = len(risk_units_gdf[risk_units_gdf['need_manual_check'] == True])
            st.metric("需人工确认", f"{need_check} 个")
    except Exception as stats_error:
        st.warning(f"⚠️ 统计数据显示出错：{str(stats_error)}")
        st.info(f"风险单元总数：{len(risk_units_gdf)} 个")

    # ========================================
    # 显示地图
    # ========================================
    st.markdown("---")
    st.subheader("🗺️ 可视化结果")

    try:
        import tempfile
        import streamlit.components.v1 as components
        import os

        # 调用原始脚本的可视化函数生成HTML
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as tmp:
            tmp_path = tmp.name

        # 准备节点数据（从results中获取，如果有的话）
        nodes_data = results.get('nodes_gdf') if 'nodes_gdf' in results else None

        # 调用增强版可视化函数（集成编辑模式）
        generate_visualization_with_editing(
            output_path=tmp_path,
            roads_gdf=road_segments,  # 传入道路段
            pipes_gdf=matched_result,  # 显示匹配后的管线！
            matched_pipes_gdf=matched_result,  # 匹配后的管线
            risk_units_gdf=risk_units_gdf,  # 风险单元
            nodes_gdf=nodes_data  # 节点
        )

        # 读取生成的HTML
        with open(tmp_path, 'r', encoding='utf-8') as f:
            html_content = f.read()

        # 清理临时文件
        try:
            os.unlink(tmp_path)
        except:
            pass

        # 在Streamlit中显示HTML
        components.html(html_content, height=800, scrolling=True)

        st.success("✅ 地图已加载！可以勾选图层，点击风险单元查看详情")

        # 编辑模式说明
        with st.expander("✏️ 如何使用编辑模式？", expanded=False):
            st.markdown("""
            ### 🎯 编辑模式已集成到地图中
            
            在地图右上角找到 **"编辑模式"** 区域：
            
            #### 1️⃣ 开启编辑模式
            - 点击 **"开启编辑模式"** 按钮
            - 会弹出提示并显示编辑工具
            
            #### 2️⃣ 改名风险单元
            - 点击 **"改名风险单元"** 按钮
            - 点击任意风险单元
            - 在右下角弹出的面板中输入新名称
            - 点击 **"保存"**
            
            #### 3️⃣ 拆分风险单元
            - 先点击选择一个风险单元（变黄色）
            - 点击 **"拆分风险单元"** 按钮
            - 在同一个风险单元上点击要拆分的位置
            - 确认拆分
            
            #### 4️⃣ 合并风险单元
            - 点击选择多个风险单元（都会变黄色）
            - 点击 **"合并风险单元"** 按钮
            - 输入新的风险单元名称
            - 确认合并
            
            #### 5️⃣ 清除选择
            - 点击 **"清除选择"** 取消所有选中的风险单元
            
            ---
            
            **💡 提示：**
            - 编辑模式开启后，保留所有原始功能
            - 可以随时切换图层显示
            - 点击风险单元仍可查看详细信息
            - 编辑结果需要导出GeoJSON/Shapefile保存
            """)


    except Exception as map_error:
        st.error(f"❌ 地图显示出错：{str(map_error)}")
        st.exception(map_error)
        st.info("💡 提示：如果地图无法显示，请尝试减少数据量")

    # ========================================
    # 显示详细表格
    # ========================================
    st.markdown("---")
    st.subheader("📋 风险单元详细信息")

    # 转换为DataFrame显示
    display_df = risk_units_gdf.drop(columns=['geometry']).copy()
    st.dataframe(display_df)

    # ========================================
    # 应用编辑日志
    # ========================================
    st.markdown("---")
    st.subheader("🔧 应用编辑日志（高级功能）")

    with st.expander("📤 上传并应用编辑日志", expanded=False):
        st.markdown("""
        ### 📝 使用说明
        
        1. 在地图编辑模式中完成编辑
        2. 点击 **"💾 导出编辑日志"** 下载JSON文件
        3. 在此上传该JSON文件
        4. 系统将应用所有编辑操作
        5. 下载修改后的Shapefile
        """)

        uploaded_log = st.file_uploader(
            "上传编辑日志 (JSON)",
            type=['json'],
            key='edit_log_uploader'
        )

        if uploaded_log is not None:
            try:
                import json
                from shapely.geometry import Point, LineString
                from shapely.ops import split, linemerge

                # 读取编辑日志
                log_data = json.load(uploaded_log)
                st.success(f"✅ 编辑日志已加载：{log_data.get('total_edits', 0)} 项编辑")

                # 显示编辑统计
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("改名操作", len(log_data.get('renames', [])))
                with col2:
                    st.metric("拆分操作", len(log_data.get('splits', [])))
                with col3:
                    st.metric("合并操作", len(log_data.get('merges', [])))

                if st.button("🚀 应用所有编辑", key='apply_edits'):
                    with st.spinner("正在应用编辑..."):
                        # 复制原始数据
                        edited_gdf = risk_units_gdf.copy()

                        # 应用改名操作
                        for rename in log_data.get('renames', []):
                            mask = edited_gdf['risk_unit_id'] == rename['id']
                            if mask.any():
                                edited_gdf.loc[mask, 'risk_unit_name'] = rename['new_name']
                                edited_gdf.loc[mask, 'confidence_level'] = rename['new_confidence']
                                st.info(f"✏️ 已改名: {rename['id']} → {rename['new_name']}")

                        # 应用拆分操作
                        for split_op in log_data.get('splits', []):
                            risk_id = split_op['id']
                            # 注意：前端传来的是WGS84坐标，需要转换
                            split_point_wgs84 = Point(split_op['lng'], split_op['lat'])

                            mask = edited_gdf['risk_unit_id'] == risk_id
                            if mask.any():
                                original_row = edited_gdf[mask].iloc[0]
                                original_geom = original_row.geometry

                                try:
                                    # 将WGS84点转换到原始坐标系
                                    split_point_gdf = gpd.GeoDataFrame(
                                        [{'geometry': split_point_wgs84}],
                                        crs="EPSG:4326"
                                    )
                                    split_point_proj = split_point_gdf.to_crs(edited_gdf.crs).geometry.iloc[0]

                                    # 使用shapely split（如果几何是LineString）
                                    if original_geom.geom_type == 'LineString':
                                        # 将点投影到线上
                                        dist = original_geom.project(split_point_proj)
                                        total_length = original_geom.length

                                        # 只要不是正好在端点就可以拆分
                                        # 使用百分比判断，避免绝对距离限制
                                        dist_percent = (dist / total_length) * 100 if total_length > 0 else 0

                                        with st.expander(f"🔍 拆分调试: {risk_id}", expanded=False):
                                            st.write(f"- 拆分距离: {dist:.2f}m")
                                            st.write(f"- 总长度: {total_length:.2f}m")
                                            st.write(f"- 百分比: {dist_percent:.1f}%")

                                        if 0.5 < dist_percent < 99.5:  # 允许0.5%-99.5%之间拆分
                                            # 创建两个新行
                                            row1 = original_row.copy()
                                            row2 = original_row.copy()

                                            # 使用substring分割
                                            from shapely.ops import substring
                                            geom1 = substring(original_geom, 0, dist)
                                            geom2 = substring(original_geom, dist, total_length)

                                            # 第一段
                                            row1['geometry'] = geom1
                                            row1['risk_unit_id'] = risk_id + '_A'
                                            original_name = original_row['risk_unit_name'] or risk_id
                                            # 保持原始命名格式，只加后缀
                                            row1['risk_unit_name'] = original_name.replace('_风险单元', '') + '前段_风险单元'
                                            row1['total_pipe_length_m'] = geom1.length
                                            row1['segment_length_m'] = geom1.length

                                            # 第二段
                                            row2['geometry'] = geom2
                                            row2['risk_unit_id'] = risk_id + '_B'
                                            row2['risk_unit_name'] = original_name.replace('_风险单元', '') + '后段_风险单元'
                                            row2['total_pipe_length_m'] = geom2.length
                                            row2['segment_length_m'] = geom2.length

                                            # 删除原行，添加新行
                                            edited_gdf = edited_gdf[~mask]
                                            edited_gdf = pd.concat([
                                                edited_gdf,
                                                gpd.GeoDataFrame([row1], crs=edited_gdf.crs),
                                                gpd.GeoDataFrame([row2], crs=edited_gdf.crs)
                                            ], ignore_index=True)

                                            st.success(f"🔪 已拆分: {{risk_id}}\\n  → {{row1['risk_unit_id']}}: {{geom1.length:.1f}}m\\n  → {{row2['risk_unit_id']}}: {{geom2.length:.1f}}m")
                                        else:
                                            st.warning(f"⚠️ 拆分点位置: {{dist:.2f}}m / {{total_length:.2f}}m，太靠近端点（<1cm或>99%），跳过: {{risk_id}}")
                                    else:
                                        st.warning(f"⚠️ 不支持的几何类型 ({{original_geom.geom_type}})，跳过拆分: {{risk_id}}")
                                except Exception as e:
                                    st.error(f"❌ 拆分失败: {{risk_id}} - {{str(e)}}")
                                    import traceback
                                    st.text(traceback.format_exc())

                        # 应用合并操作
                        for merge_op in log_data.get('merges', []):
                            merge_ids = merge_op['ids']
                            new_name = merge_op['new_name']

                            mask = edited_gdf['risk_unit_id'].isin(merge_ids)
                            found_count = mask.sum()

                            if found_count > 0:
                                st.info(f"🔍 找到 {found_count}/{len(merge_ids)} 个待合并单元")

                                # 获取要合并的行
                                to_merge = edited_gdf[mask].copy()

                                # 显示合并前的信息
                                st.write(f"**合并前的单元ID:** {list(to_merge['risk_unit_id'])}")

                                # 合并几何
                                merged_geom = to_merge.geometry.unary_union

                                # 创建新行
                                merged_row = to_merge.iloc[0].copy()
                                merged_row['geometry'] = merged_geom
                                merged_row['risk_unit_id'] = 'MERGED_' + str(abs(hash(tuple(sorted(merge_ids)))))[:8]
                                merged_row['risk_unit_name'] = f"{new_name}_风险单元"
                                merged_row['total_pipe_count'] = int(to_merge['total_pipe_count'].sum())
                                merged_row['total_pipe_length_m'] = float(to_merge['total_pipe_length_m'].sum())

                                # 删除原行，添加合并后的行
                                edited_gdf = edited_gdf[~mask].copy()
                                new_gdf = gpd.GeoDataFrame([merged_row], crs=edited_gdf.crs)
                                edited_gdf = pd.concat([edited_gdf, new_gdf], ignore_index=True)

                                st.success(f"🔗 已合并: {found_count} 个单元 → {new_name} (ID: {merged_row['risk_unit_id']})")
                                st.write(f"**合并后几何类型:** {merged_geom.geom_type}")
                                st.write(f"**合并后总长度:** {merged_geom.length:.1f} 米")
                            else:
                                st.warning(f"⚠️ 未找到待合并的单元: {merge_ids}")

                        # 保存到session_state
                        st.session_state.edited_risk_units = edited_gdf

                        st.success("✅ 所有编辑已应用！请在下方下载结果。")

            except Exception as e:
                st.error(f"❌ 应用编辑失败：{str(e)}")
                st.exception(e)

    # 如果有编辑后的数据，使用编辑后的数据
    if 'edited_risk_units' in st.session_state and st.session_state.edited_risk_units is not None:
        risk_units_gdf = st.session_state.edited_risk_units
        st.success(f"✅ 当前使用**编辑后**的数据（共 {len(risk_units_gdf)} 个风险单元）")

        # 显示编辑统计
        col_a, col_b, col_c = st.columns(3)
        with col_a:
            st.metric("风险单元总数", len(risk_units_gdf))
        with col_b:
            merged_count = len([x for x in risk_units_gdf['risk_unit_id'] if str(x).startswith('MERGED_')])
            st.metric("合并后的单元", merged_count)
        with col_c:
            split_count = len([x for x in risk_units_gdf['risk_unit_id'] if '_A' in str(x) or '_B' in str(x)])
            st.metric("拆分后的单元", split_count)
    else:
        st.info("📊 当前使用**原始**数据（未应用编辑）")

    # ========================================
    # 下载结果
    # ========================================
    st.markdown("---")
    # 【关键】确保使用编辑后的数据
    if 'edited_risk_units' in st.session_state and st.session_state.edited_risk_units is not None:
        risk_units_gdf = st.session_state.edited_risk_units.copy()
        st.success("✅ 正在下载**编辑后**的数据")
    else:
        st.info("📊 正在下载**原始**数据")

    st.subheader("💾 下载结果")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        # 保存为GeoJSON供下载
        risk_units_json = risk_units_gdf.to_json()
        st.download_button(
            label="📥 下载 GeoJSON",
            data=risk_units_json,
            file_name="risk_units.geojson",
            mime="application/json"
        )

    with col2:
        # 保存为Shapefile (ZIP格式)
        import tempfile
        import zipfile
        from pathlib import Path

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                # 保存为shapefile
                shp_path = Path(tmpdir) / "risk_units.shp"
                risk_units_gdf.to_file(shp_path, driver='ESRI Shapefile', encoding='utf-8')

                # 压缩所有相关文件
                zip_path = Path(tmpdir) / "risk_units_shp.zip"
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for file in Path(tmpdir).glob("risk_units.*"):
                        zipf.write(file, file.name)

                # 读取zip文件
                with open(zip_path, 'rb') as f:
                    zip_data = f.read()

                st.download_button(
                    label="📥 下载 Shapefile",
                    data=zip_data,
                    file_name="risk_units_shp.zip",
                    mime="application/zip"
                )
        except Exception as e:
            st.error(f"生成Shapefile失败: {str(e)}")

    with col3:
        # 保存为CSV
        csv_data = display_df.to_csv(index=False).encode('utf-8-sig')
        st.download_button(
            label="📥 下载 CSV表格",
            data=csv_data,
            file_name="risk_units_detail.csv",
            mime="text/csv"
        )

    with col4:
        # 需人工确认的列表
        if need_check > 0:
            check_df = display_df[display_df['need_manual_check'] == True]
            check_csv = check_df.to_csv(index=False).encode('utf-8-sig')
            st.download_button(
                label="📥 下载 需确认列表",
                data=check_csv,
                file_name="need_manual_check.csv",
                mime="text/csv"
            )
        else:
            st.info("✅ 无需人工确认")


# ============================================================================
# 底部说明
# ============================================================================
st.markdown("---")
st.markdown("""
### 📖 使用说明

1. **上传数据**：在左侧上传道路和管线数据
2. **调整参数**：根据实际情况调整各项参数
3. **运行处理**：点击"开始运行"按钮
4. **查看结果**：在地图上查看风险单元，点击查看详情
5. **下载结果**：下载GeoJSON和CSV格式的结果文件

### 💡 参数说明

- **T型连接容差**：管线端点延伸到最近线的最大距离
- **平行角度阈值**：判断管线是否沿道路敷设的角度标准
- **最大匹配距离**：管线超过此距离不匹配道路

### ⚠️ 注意事项

- 数据量较大时处理可能需要几分钟
- 建议先用小范围数据测试参数
- POI功能需要高德API Key且有调用次数限制
""")