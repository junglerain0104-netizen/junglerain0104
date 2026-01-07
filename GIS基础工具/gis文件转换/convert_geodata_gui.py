#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
通用地理空间数据格式转换工具 - GUI版本
支持格式：CSV, Excel, GeoJSON, JSON, Shapefile, GeoPackage, KML, Parquet 等
带有天地图预览功能
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import webbrowser
import tempfile
from pathlib import Path
import json
import pandas as pd
import geopandas as gpd
from shapely import wkt
from shapely.geometry import shape, mapping
import folium
from folium import plugins
import warnings
warnings.filterwarnings('ignore')


# 支持的格式定义
SUPPORTED_FORMATS = {
    'CSV文件 (*.csv)': {'ext': '.csv', 'type': 'table'},
    'Excel文件 (*.xlsx)': {'ext': '.xlsx', 'type': 'table'},
    'Excel文件 (*.xls)': {'ext': '.xls', 'type': 'table'},
    'GeoJSON文件 (*.geojson)': {'ext': '.geojson', 'type': 'geo'},
    'JSON文件 (*.json)': {'ext': '.json', 'type': 'geo'},
    'Shapefile (*.shp)': {'ext': '.shp', 'type': 'geo'},
    'GeoPackage (*.gpkg)': {'ext': '.gpkg', 'type': 'geo'},
    'KML文件 (*.kml)': {'ext': '.kml', 'type': 'geo'},
    'Parquet文件 (*.parquet)': {'ext': '.parquet', 'type': 'geo'},
    'GML文件 (*.gml)': {'ext': '.gml', 'type': 'geo'},
}


class GeoDataConverterGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("地理空间数据格式转换工具")
        self.root.geometry("900x700")
        
        # 数据存储
        self.input_file = None
        self.output_file = None
        self.input_gdf = None
        self.output_gdf = None
        
        # 创建界面
        self.create_widgets()
        
    def create_widgets(self):
        """创建所有界面组件"""
        # 标题
        title_frame = tk.Frame(self.root, bg='#2c3e50', height=60)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)
        
        title_label = tk.Label(
            title_frame, 
            text="🗺️ 地理空间数据格式转换工具",
            font=('微软雅黑', 18, 'bold'),
            fg='white',
            bg='#2c3e50'
        )
        title_label.pack(expand=True)
        
        # 主容器
        main_frame = tk.Frame(self.root, padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # ===== 输入文件选择 =====
        input_frame = tk.LabelFrame(main_frame, text="📁 输入文件", font=('微软雅黑', 10, 'bold'), padx=10, pady=10)
        input_frame.pack(fill=tk.X, pady=(0, 10))
        
        # 输入文件路径
        input_path_frame = tk.Frame(input_frame)
        input_path_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(input_path_frame, text="文件路径:", width=10, anchor='w').pack(side=tk.LEFT)
        self.input_path_var = tk.StringVar()
        input_entry = tk.Entry(input_path_frame, textvariable=self.input_path_var, state='readonly')
        input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        tk.Button(input_path_frame, text="浏览...", command=self.select_input_file, width=10).pack(side=tk.LEFT)
        
        # 输入格式
        input_format_frame = tk.Frame(input_frame)
        input_format_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(input_format_frame, text="文件格式:", width=10, anchor='w').pack(side=tk.LEFT)
        self.input_format_var = tk.StringVar()
        self.input_format_label = tk.Label(input_format_frame, textvariable=self.input_format_var, fg='blue', anchor='w')
        self.input_format_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # WKT列名（仅CSV/Excel需要）
        wkt_frame = tk.Frame(input_frame)
        wkt_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(wkt_frame, text="几何列名:", width=10, anchor='w').pack(side=tk.LEFT)
        self.wkt_column_var = tk.StringVar(value="wkt_geom")
        tk.Entry(wkt_frame, textvariable=self.wkt_column_var, width=30).pack(side=tk.LEFT, padx=5)
        tk.Label(wkt_frame, text="(仅CSV/Excel需要)", fg='gray').pack(side=tk.LEFT)
        
        # ===== 输出文件设置 =====
        output_frame = tk.LabelFrame(main_frame, text="💾 输出文件", font=('微软雅黑', 10, 'bold'), padx=10, pady=10)
        output_frame.pack(fill=tk.X, pady=(0, 10))
        
        # 输出文件路径
        output_path_frame = tk.Frame(output_frame)
        output_path_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(output_path_frame, text="文件路径:", width=10, anchor='w').pack(side=tk.LEFT)
        self.output_path_var = tk.StringVar()
        output_entry = tk.Entry(output_path_frame, textvariable=self.output_path_var, state='readonly')
        output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        tk.Button(output_path_frame, text="另存为...", command=self.select_output_file, width=10).pack(side=tk.LEFT)
        
        # 输出格式
        output_format_frame = tk.Frame(output_frame)
        output_format_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(output_format_frame, text="目标格式:", width=10, anchor='w').pack(side=tk.LEFT)
        self.output_format_var = tk.StringVar()
        output_format_combo = ttk.Combobox(
            output_format_frame, 
            textvariable=self.output_format_var,
            values=list(SUPPORTED_FORMATS.keys()),
            state='readonly',
            width=30
        )
        output_format_combo.pack(side=tk.LEFT, padx=5)
        output_format_combo.bind('<<ComboboxSelected>>', self.on_format_selected)
        
        # 坐标系设置
        crs_frame = tk.Frame(output_frame)
        crs_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(crs_frame, text="坐标系:", width=10, anchor='w').pack(side=tk.LEFT)
        self.crs_var = tk.StringVar(value="EPSG:4490")
        crs_combo = ttk.Combobox(
            crs_frame,
            textvariable=self.crs_var,
            values=["EPSG:4490 (CGCS2000)", "EPSG:4326 (WGS84)", "EPSG:3857 (Web Mercator)", "保持原坐标系"],
            width=30
        )
        crs_combo.pack(side=tk.LEFT, padx=5)
        
        # ===== 操作按钮 =====
        button_frame = tk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=10)
        
        self.convert_btn = tk.Button(
            button_frame,
            text="🔄 开始转换",
            command=self.start_conversion,
            font=('微软雅黑', 11, 'bold'),
            bg='#27ae60',
            fg='white',
            height=2,
            cursor='hand2'
        )
        self.convert_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        self.preview_btn = tk.Button(
            button_frame,
            text="🗺️ 地图预览",
            command=self.preview_map,
            font=('微软雅黑', 11, 'bold'),
            bg='#3498db',
            fg='white',
            height=2,
            cursor='hand2'
        )
        self.preview_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # ===== 进度和日志 =====
        log_frame = tk.LabelFrame(main_frame, text="📋 转换日志", font=('微软雅黑', 10, 'bold'), padx=10, pady=10)
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        # 进度条
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(
            log_frame,
            variable=self.progress_var,
            maximum=100,
            mode='determinate'
        )
        self.progress_bar.pack(fill=tk.X, pady=(0, 10))
        
        # 日志文本框
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=12,
            font=('Consolas', 9),
            bg='#f8f9fa'
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # 状态栏
        status_frame = tk.Frame(self.root, bg='#ecf0f1', height=30)
        status_frame.pack(side=tk.BOTTOM, fill=tk.X)
        status_frame.pack_propagate(False)
        
        self.status_var = tk.StringVar(value="就绪")
        status_label = tk.Label(
            status_frame,
            textvariable=self.status_var,
            bg='#ecf0f1',
            anchor='w',
            padx=10
        )
        status_label.pack(fill=tk.BOTH, expand=True)
        
    def log(self, message, level='INFO'):
        """添加日志"""
        timestamp = pd.Timestamp.now().strftime('%H:%M:%S')
        
        # 颜色标记
        if level == 'ERROR':
            prefix = '❌'
            color = 'red'
        elif level == 'WARNING':
            prefix = '⚠️'
            color = 'orange'
        elif level == 'SUCCESS':
            prefix = '✓'
            color = 'green'
        else:
            prefix = 'ℹ️'
            color = 'black'
        
        log_message = f"[{timestamp}] {prefix} {message}\n"
        
        self.log_text.insert(tk.END, log_message)
        self.log_text.see(tk.END)
        self.root.update()
        
    def select_input_file(self):
        """选择输入文件"""
        filetypes = [(desc, f"*{info['ext']}") for desc, info in SUPPORTED_FORMATS.items()]
        filetypes.append(("所有文件", "*.*"))
        
        filename = filedialog.askopenfilename(
            title="选择输入文件",
            filetypes=filetypes
        )
        
        if filename:
            self.input_file = Path(filename)
            self.input_path_var.set(str(self.input_file))
            
            # 检测格式
            ext = self.input_file.suffix.lower()
            format_name = self.detect_format_name(ext)
            
            if format_name:
                self.input_format_var.set(f"✓ {format_name}")
                self.log(f"已选择输入文件: {self.input_file.name}", 'SUCCESS')
                self.status_var.set(f"输入文件: {self.input_file.name}")
            else:
                self.input_format_var.set(f"✗ 不支持的格式 ({ext})")
                self.log(f"不支持的文件格式: {ext}", 'ERROR')
                messagebox.showerror("格式错误", f"不支持的文件格式: {ext}\n\n请选择以下格式之一:\n" + 
                                   "\n".join([f"• {desc}" for desc in SUPPORTED_FORMATS.keys()]))
    
    def select_output_file(self):
        """选择输出文件"""
        filetypes = [(desc, f"*{info['ext']}") for desc, info in SUPPORTED_FORMATS.items()]
        
        filename = filedialog.asksaveasfilename(
            title="保存输出文件",
            filetypes=filetypes,
            defaultextension=".geojson"
        )
        
        if filename:
            self.output_file = Path(filename)
            self.output_path_var.set(str(self.output_file))
            
            # 检测格式
            ext = self.output_file.suffix.lower()
            format_name = self.detect_format_name(ext)
            
            if format_name:
                self.log(f"已设置输出文件: {self.output_file.name}", 'SUCCESS')
                self.status_var.set(f"输出文件: {self.output_file.name}")
            else:
                self.log(f"不支持的输出格式: {ext}", 'ERROR')
                messagebox.showerror("格式错误", f"不支持的文件格式: {ext}\n\n请选择以下格式之一:\n" + 
                                   "\n".join([f"• {desc}" for desc in SUPPORTED_FORMATS.keys()]))
    
    def on_format_selected(self, event):
        """格式选择回调"""
        if self.output_path_var.get():
            format_desc = self.output_format_var.get()
            ext = SUPPORTED_FORMATS[format_desc]['ext']
            
            # 更新输出文件扩展名
            current_path = Path(self.output_path_var.get())
            new_path = current_path.with_suffix(ext)
            self.output_path_var.set(str(new_path))
            self.output_file = new_path
    
    def detect_format_name(self, ext):
        """根据扩展名检测格式名称"""
        for desc, info in SUPPORTED_FORMATS.items():
            if info['ext'] == ext:
                return desc
        return None
    
    def start_conversion(self):
        """开始转换"""
        # 验证输入
        if not self.input_file or not self.input_file.exists():
            messagebox.showerror("错误", "请先选择输入文件！")
            return
        
        if not self.output_file:
            messagebox.showerror("错误", "请先设置输出文件！")
            return
        
        # 禁用按钮
        self.convert_btn.config(state='disabled')
        self.preview_btn.config(state='disabled')
        
        # 在新线程中执行转换
        thread = threading.Thread(target=self.do_conversion)
        thread.daemon = True
        thread.start()
    
    def do_conversion(self):
        """执行转换（在后台线程）"""
        try:
            self.progress_var.set(0)
            self.log("="*60)
            self.log("开始转换...")
            
            # 读取输入文件
            self.progress_var.set(20)
            self.log(f"正在读取: {self.input_file.name}")
            self.input_gdf = self.read_file(self.input_file)
            
            if self.input_gdf is None:
                self.log("读取文件失败", 'ERROR')
                return
            
            self.log(f"成功读取 {len(self.input_gdf)} 个要素", 'SUCCESS')
            
            # 显示统计信息
            self.progress_var.set(40)
            self.show_statistics(self.input_gdf, "输入数据")
            
            # 坐标转换
            self.progress_var.set(60)
            output_gdf = self.input_gdf.copy()
            
            crs_option = self.crs_var.get()
            if crs_option and not crs_option.startswith("保持"):
                target_crs = crs_option.split()[0]  # 提取EPSG代码
                if output_gdf.crs and str(output_gdf.crs) != target_crs:
                    self.log(f"坐标转换: {output_gdf.crs} → {target_crs}")
                    output_gdf = output_gdf.to_crs(target_crs)
                elif not output_gdf.crs:
                    output_gdf.crs = target_crs
                    self.log(f"设置坐标系: {target_crs}")
            
            # 写入输出文件
            self.progress_var.set(80)
            self.log(f"正在写入: {self.output_file.name}")
            self.write_file(output_gdf, self.output_file)
            
            self.output_gdf = output_gdf
            
            # 完成
            self.progress_var.set(100)
            self.log("="*60)
            self.log("转换完成！", 'SUCCESS')
            
            # 显示文件大小
            file_size = self.output_file.stat().st_size
            if file_size > 1024 * 1024:
                size_str = f"{file_size / (1024 * 1024):.2f} MB"
            else:
                size_str = f"{file_size / 1024:.2f} KB"
            self.log(f"输出文件大小: {size_str}", 'SUCCESS')
            
            self.status_var.set("转换完成！")
            
            # 弹窗提示
            self.root.after(0, lambda: messagebox.showinfo(
                "转换完成",
                f"文件转换成功！\n\n输出文件: {self.output_file.name}\n文件大小: {size_str}\n\n是否要在地图上预览？",
            ))
            
        except Exception as e:
            self.log(f"转换失败: {str(e)}", 'ERROR')
            self.root.after(0, lambda: messagebox.showerror("转换失败", f"转换过程中出错:\n{str(e)}"))
            import traceback
            self.log(traceback.format_exc(), 'ERROR')
        
        finally:
            # 重新启用按钮
            self.convert_btn.config(state='normal')
            self.preview_btn.config(state='normal')
    
    def read_file(self, filepath):
        """读取文件"""
        ext = filepath.suffix.lower()
        
        try:
            # 表格格式
            if ext == '.csv':
                return self.read_csv(filepath)
            elif ext in ['.xlsx', '.xls']:
                return self.read_excel(filepath)
            # 地理空间格式
            elif ext in ['.geojson', '.json']:
                return self.read_geojson(filepath)
            elif ext == '.shp':
                return gpd.read_file(filepath, encoding='utf-8')
            elif ext == '.kml':
                try:
                    import fiona
                    fiona.drvsupport.supported_drivers['KML'] = 'rw'
                except:
                    pass
                return gpd.read_file(filepath, driver='KML')
            else:
                return gpd.read_file(filepath)
        except Exception as e:
            self.log(f"读取失败: {e}", 'ERROR')
            raise
    
    def read_csv(self, filepath):
        """读取CSV"""
        # 尝试多种编码
        for enc in ['utf-8', 'utf-8-sig', 'gbk', 'gb18030']:
            try:
                df = pd.read_csv(filepath, dtype=str, keep_default_na=False, encoding=enc)
                self.log(f"使用编码: {enc}")
                break
            except:
                continue
        else:
            raise RuntimeError("无法读取CSV文件")
        
        # 检查WKT列
        wkt_column = self.wkt_column_var.get()
        if wkt_column not in df.columns:
            self.log(f"找不到几何列 '{wkt_column}'，作为纯表格处理", 'WARNING')
            return gpd.GeoDataFrame(df)
        
        # 解析WKT
        self.log(f"正在解析几何列 '{wkt_column}'...")
        geometries = []
        for idx, wkt_str in enumerate(df[wkt_column]):
            try:
                if wkt_str and str(wkt_str).strip():
                    geom = wkt.loads(str(wkt_str))
                else:
                    geom = None
            except:
                geom = None
            geometries.append(geom)
        
        df_clean = df.drop(columns=[wkt_column])
        return gpd.GeoDataFrame(df_clean, geometry=geometries)
    
    def read_excel(self, filepath):
        """读取Excel"""
        try:
            df = pd.read_excel(filepath, sheet_name=0, dtype=str, keep_default_na=False)
        except Exception as e:
            raise RuntimeError(f"读取Excel失败: {e}")
        
        # 检查WKT列
        wkt_column = self.wkt_column_var.get()
        if wkt_column not in df.columns:
            self.log(f"找不到几何列 '{wkt_column}'，作为纯表格处理", 'WARNING')
            return gpd.GeoDataFrame(df)
        
        # 解析WKT
        self.log(f"正在解析几何列 '{wkt_column}'...")
        geometries = []
        for wkt_str in df[wkt_column]:
            try:
                if wkt_str and str(wkt_str).strip():
                    geom = wkt.loads(str(wkt_str))
                else:
                    geom = None
            except:
                geom = None
            geometries.append(geom)
        
        df_clean = df.drop(columns=[wkt_column])
        return gpd.GeoDataFrame(df_clean, geometry=geometries)
    
    def read_geojson(self, filepath):
        """读取GeoJSON/JSON"""
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if isinstance(data, dict) and 'features' in data:
            return gpd.read_file(filepath)
        elif isinstance(data, list):
            # features数组
            geojson = {"type": "FeatureCollection", "features": data}
            temp_file = Path(tempfile.gettempdir()) / "temp.geojson"
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(geojson, f)
            gdf = gpd.read_file(temp_file)
            temp_file.unlink()
            return gdf
        else:
            raise ValueError("不支持的JSON格式")
    
    def write_file(self, gdf, filepath):
        """写入文件"""
        ext = filepath.suffix.lower()
        
        try:
            if ext == '.csv':
                self.write_csv(gdf, filepath)
            elif ext in ['.xlsx', '.xls']:
                self.write_excel(gdf, filepath)
            elif ext in ['.geojson', '.json']:
                gdf.to_file(filepath, driver='GeoJSON', encoding='utf-8')
            elif ext == '.shp':
                gdf.to_file(filepath, encoding='utf-8')
            elif ext == '.kml':
                try:
                    import fiona
                    fiona.drvsupport.supported_drivers['KML'] = 'rw'
                except:
                    pass
                gdf.to_file(filepath, driver='KML')
            elif ext == '.gpkg':
                gdf.to_file(filepath, driver='GPKG')
            elif ext == '.parquet':
                gdf.to_parquet(filepath)
            elif ext == '.gml':
                gdf.to_file(filepath, driver='GML')
            else:
                gdf.to_file(filepath)
        except Exception as e:
            self.log(f"写入失败: {e}", 'ERROR')
            raise
    
    def write_csv(self, gdf, filepath):
        """写入CSV"""
        df = pd.DataFrame(gdf.drop(columns='geometry'))
        
        if 'geometry' in gdf.columns and gdf.geometry is not None:
            wkt_column = self.wkt_column_var.get()
            wkt_values = [geom.wkt if geom is not None else "" for geom in gdf.geometry]
            df.insert(0, wkt_column, wkt_values)
        
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
    
    def write_excel(self, gdf, filepath):
        """写入Excel"""
        df = pd.DataFrame(gdf.drop(columns='geometry'))
        
        if 'geometry' in gdf.columns and gdf.geometry is not None:
            wkt_column = self.wkt_column_var.get()
            wkt_values = [geom.wkt if geom is not None else "" for geom in gdf.geometry]
            df.insert(0, wkt_column, wkt_values)
        
        df.to_excel(filepath, sheet_name='Sheet1', index=False, engine='openpyxl')
    
    def show_statistics(self, gdf, title):
        """显示统计信息"""
        self.log(f"\n{title}统计:")
        self.log(f"  要素数: {len(gdf)}")
        
        if 'geometry' in gdf.columns and gdf.geometry is not None:
            valid_geom = gdf.geometry.notna().sum()
            self.log(f"  有效几何: {valid_geom}")
            
            if valid_geom > 0:
                geom_types = gdf[gdf.geometry.notna()].geometry.geom_type.value_counts()
                self.log(f"  几何类型: {dict(geom_types)}")
        
        if gdf.crs:
            self.log(f"  坐标系: {gdf.crs}")
    
    def preview_map(self):
        """在天地图上预览数据"""
        if self.input_gdf is None and self.output_gdf is None:
            messagebox.showwarning("提示", "请先进行数据转换！")
            return
        
        self.log("正在生成地图预览...")
        self.status_var.set("正在生成地图...")
        
        # 在新线程中生成地图
        thread = threading.Thread(target=self.generate_map)
        thread.daemon = True
        thread.start()
    
    def generate_map(self):
        """生成预览地图"""
        try:
            # 选择要显示的数据
            gdf_input = self.input_gdf.copy() if self.input_gdf is not None else None
            gdf_output = self.output_gdf.copy() if self.output_gdf is not None else None
            
            # 确保有数据
            if gdf_input is None and gdf_output is None:
                self.log("没有可预览的数据", 'WARNING')
                return
            
            # 使用输入或输出数据计算中心点
            gdf_for_center = gdf_output if gdf_output is not None else gdf_input
            
            # 转换到WGS84（天地图使用）
            if gdf_for_center.crs and str(gdf_for_center.crs) != 'EPSG:4326':
                self.log("转换坐标系到 WGS84...")
                gdf_for_center = gdf_for_center.to_crs('EPSG:4326')
                if gdf_input is not None and gdf_input.crs != 'EPSG:4326':
                    gdf_input = gdf_input.to_crs('EPSG:4326')
                if gdf_output is not None and gdf_output.crs != 'EPSG:4326':
                    gdf_output = gdf_output.to_crs('EPSG:4326')
            
            # 计算中心点和缩放级别
            bounds = gdf_for_center.total_bounds
            center_lat = (bounds[1] + bounds[3]) / 2
            center_lon = (bounds[0] + bounds[2]) / 2
            
            # 根据范围估算缩放级别
            lat_diff = bounds[3] - bounds[1]
            lon_diff = bounds[2] - bounds[0]
            max_diff = max(lat_diff, lon_diff)
            
            if max_diff > 10:
                zoom_start = 6
            elif max_diff > 1:
                zoom_start = 10
            elif max_diff > 0.1:
                zoom_start = 12
            else:
                zoom_start = 14
            
            self.log(f"地图中心: ({center_lat:.4f}, {center_lon:.4f}), 缩放级别: {zoom_start}")
            
            # 创建地图
            m = folium.Map(
                location=[center_lat, center_lon],
                zoom_start=zoom_start,
                tiles=None  # 不使用默认底图
            )
            
            # 添加天地图底图
            # 天地图影像底图
            folium.TileLayer(
                tiles='http://t{s}.tianditu.gov.cn/DataServer?T=img_w&x={x}&y={y}&l={z}&tk=你的天地图密钥',
                attr='天地图影像',
                name='天地图影像',
                subdomains=['0', '1', '2', '3', '4', '5', '6', '7'],
                overlay=False,
                control=True
            ).add_to(m)
            
            # 天地图影像标注
            folium.TileLayer(
                tiles='http://t{s}.tianditu.gov.cn/DataServer?T=cia_w&x={x}&y={y}&l={z}&tk=你的天地图密钥',
                attr='天地图标注',
                name='影像标注',
                subdomains=['0', '1', '2', '3', '4', '5', '6', '7'],
                overlay=True,
                control=True
            ).add_to(m)
            
            # 天地图矢量底图
            folium.TileLayer(
                tiles='http://t{s}.tianditu.gov.cn/DataServer?T=vec_w&x={x}&y={y}&l={z}&tk=你的天地图密钥',
                attr='天地图矢量',
                name='天地图矢量',
                subdomains=['0', '1', '2', '3', '4', '5', '6', '7'],
                overlay=False,
                control=True
            ).add_to(m)
            
            # 天地图矢量标注
            folium.TileLayer(
                tiles='http://t{s}.tianditu.gov.cn/DataServer?T=cva_w&x={x}&y={y}&l={z}&tk=你的天地图密钥',
                attr='天地图标注',
                name='矢量标注',
                subdomains=['0', '1', '2', '3', '4', '5', '6', '7'],
                overlay=True,
                control=True
            ).add_to(m)
            
            # 添加输入数据（蓝色）
            if gdf_input is not None:
                self.log("添加输入数据图层（蓝色）...")
                # 限制显示数量
                display_limit = 1000
                if len(gdf_input) > display_limit:
                    self.log(f"数据量较大，仅显示前 {display_limit} 个要素", 'WARNING')
                    gdf_input_display = gdf_input.head(display_limit)
                else:
                    gdf_input_display = gdf_input
                
                folium.GeoJson(
                    gdf_input_display.__geo_interface__,
                    name='输入数据',
                    style_function=lambda x: {
                        'color': 'blue',
                        'weight': 2,
                        'fillColor': 'blue',
                        'fillOpacity': 0.3
                    },
                    tooltip=folium.GeoJsonTooltip(fields=list(gdf_input_display.columns)[:5])
                ).add_to(m)
            
            # 添加输出数据（红色）
            if gdf_output is not None and gdf_output is not gdf_input:
                self.log("添加输出数据图层（红色）...")
                display_limit = 1000
                if len(gdf_output) > display_limit:
                    self.log(f"数据量较大，仅显示前 {display_limit} 个要素", 'WARNING')
                    gdf_output_display = gdf_output.head(display_limit)
                else:
                    gdf_output_display = gdf_output
                
                folium.GeoJson(
                    gdf_output_display.__geo_interface__,
                    name='输出数据',
                    style_function=lambda x: {
                        'color': 'red',
                        'weight': 2,
                        'fillColor': 'red',
                        'fillOpacity': 0.3
                    },
                    tooltip=folium.GeoJsonTooltip(fields=list(gdf_output_display.columns)[:5])
                ).add_to(m)
            
            # 添加图层控制
            folium.LayerControl().add_to(m)
            
            # 添加全屏按钮
            plugins.Fullscreen().add_to(m)
            
            # 添加鼠标坐标显示
            plugins.MousePosition().add_to(m)
            
            # 保存地图
            map_file = Path(tempfile.gettempdir()) / "preview_map.html"
            m.save(str(map_file))
            
            self.log(f"地图已生成: {map_file}", 'SUCCESS')
            self.status_var.set("地图预览已打开")
            
            # 在浏览器中打开
            webbrowser.open(f'file://{map_file}')
            
        except Exception as e:
            self.log(f"生成地图失败: {str(e)}", 'ERROR')
            self.root.after(0, lambda: messagebox.showerror("预览失败", f"生成地图预览时出错:\n{str(e)}"))
            import traceback
            self.log(traceback.format_exc(), 'ERROR')


def main():
    """主函数"""
    root = tk.Tk()
    app = GeoDataConverterGUI(root)
    
    # 设置窗口图标（如果有）
    try:
        # root.iconbitmap('icon.ico')
        pass
    except:
        pass
    
    root.mainloop()


if __name__ == "__main__":
    main()

