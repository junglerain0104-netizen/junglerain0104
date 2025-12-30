import pandas as pd
from shapely import wkt
from shapely.geometry import LineString
import os
import math


def haversine_distance(lon1, lat1, lon2, lat2):
    """
    使用haversine公式计算地球表面两点间距离（单位：米）
    """
    # 将十进制度数转化为弧度
    lon1, lat1, lon2, lat2 = map(math.radians, [lon1, lat1, lon2, lat2])

    # haversine公式
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.asin(math.sqrt(a))
    r = 6371000  # 地球平均半径，单位米
    return c * r


def split_multi_line_z(input_file, output_file, output_detailed_file):
    # 读取Excel文件
    df = pd.read_excel(input_file)

    # 确保有wkt_geom列
    if 'wkt_geom' not in df.columns:
        raise ValueError("Excel文件中必须包含'wkt_geom'列")

    # ================= 新增替换逻辑 =================
    # 创建替换后的副本
    df_replaced = df.copy()

    # 替换MultiLineStringZ为MultiLineString
    df_replaced['wkt_geom'] = df_replaced['wkt_geom'].str.replace(
        'MultiLineStringZ',
        'MultiLineString',
        regex=False
    )

    # 生成替换后的文件名
    base, ext = os.path.splitext(input_file)
    output_replaced_file = f"{base}_替换后{ext}"

    # 保存替换后的数据
    df_replaced.to_excel(output_replaced_file, index=False)
    print(f"替换后的数据已保存到 {output_replaced_file}")
    # =============================================

    # 准备结果DataFrame
    result_rows = []
    detailed_rows = []

    # 使用替换后的数据进行后续处理
    for idx, row in df_replaced.iterrows():
        try:
            # 解析WKT几何对象（使用替换后的数据）
            geom = wkt.loads(row['wkt_geom'])

            # 用于存储所有线段
            all_segments = []

            # 处理MultiLineString
            if geom.geom_type == 'MultiLineString':
                for line_idx, line in enumerate(geom.geoms):
                    points = list(line.coords)
                    # 为每个线段生成两两相连的线段
                    for i in range(len(points) - 1):
                        segment = LineString([points[i], points[i + 1]])
                        all_segments.append({
                            'segment': segment,
                            'line_index': line_idx,
                            'segment_order': i,
                            'start_point': points[i],
                            'end_point': points[i + 1]
                        })

            # 处理单个LineString
            elif geom.geom_type == 'LineString':
                points = list(geom.coords)
                for i in range(len(points) - 1):
                    segment = LineString([points[i], points[i + 1]])
                    all_segments.append({
                        'segment': segment,
                        'line_index': 0,  # 单个LineString的索引为0
                        'segment_order': i,
                        'start_point': points[i],
                        'end_point': points[i + 1]
                    })

            else:
                raise ValueError(f"不支持的几何类型: {geom.geom_type}")

            if not all_segments:
                print(f"行 {idx} 没有生成任何线段，跳过")
                continue

            # 处理所有生成的线段
            for seg_info in all_segments:
                segment = seg_info['segment']
                line_idx = seg_info['line_index']
                seg_order = seg_info['segment_order']
                start_point = seg_info['start_point']
                end_point = seg_info['end_point']

                # 计算线段长度（使用haversine公式，单位：米）
                try:
                    # 提取起点和终点的经纬度
                    start_lon, start_lat = start_point[0], start_point[1]
                    end_lon, end_lat = end_point[0], end_point[1]

                    # 计算大圆距离（地球表面距离）
                    segment_length = haversine_distance(start_lon, start_lat, end_lon, end_lat)
                except Exception as e:
                    print(f"计算线段长度时出错: {e}")
                    segment_length = 0

                # 构造新行数据
                new_row = row.to_dict()
                new_row['wkt_geom'] = segment.wkt
                new_row['line_index'] = line_idx
                new_row['segment_order'] = seg_order
                new_row['segment_length_m'] = segment_length  # 添加线段长度
                result_rows.append(new_row)

                # 构造详细拆分数据
                detailed_row = row.to_dict()

                # 安全地获取坐标值（处理二维和三维坐标）
                detailed_row.update({
                    'longitude_start': start_point[0],
                    'latitude_start': start_point[1],
                    'longitude_end': end_point[0],
                    'latitude_end': end_point[1],
                    'line_index': line_idx,
                    'segment_order': seg_order,
                    'segment_length_m': segment_length  # 添加线段长度
                })

                # 只有三维坐标时才添加高程信息
                if len(start_point) > 2:
                    detailed_row['start_h_elevation'] = start_point[2]
                else:
                    detailed_row['start_h_elevation'] = None

                if len(end_point) > 2:
                    detailed_row['end_h_elevation'] = end_point[2]
                else:
                    detailed_row['end_h_elevation'] = None

                detailed_rows.append(detailed_row)

        except Exception as e:
            print(f"处理行 {idx} 时出错: {e}")
            import traceback
            print(traceback.format_exc())  # 打印详细错误信息
            continue

    # 创建结果DataFrame
    result_df = pd.DataFrame(result_rows)
    detailed_df = pd.DataFrame(detailed_rows)

    # 保存到新Excel文件
    result_df.to_excel(output_file, index=False)
    print(f"处理完成，结果已保存到 {output_file}")

    detailed_df.to_excel(output_detailed_file, index=False)
    print(f"详细拆分数据已保存到 {output_detailed_file}")

    # 生成起点终点分离的四列表格
    generate_separated_coordinates_table(detailed_df, input_file)


def generate_separated_coordinates_table(detailed_df, input_file):
    """
    生成起点终点分离的四列表格，并计算线段长度
    """
    # 提取起点和终点的经纬度
    separated_df = detailed_df[['longitude_start', 'latitude_start',
                                'longitude_end', 'latitude_end',
                                'segment_length_m']].copy()

    # 重命名列名，使其更易理解
    separated_df.columns = ['起点经度', '起点纬度', '终点经度', '终点纬度', '线段长度(米)']

    # 添加索引列作为线段ID
    separated_df.insert(0, '线段ID', range(1, len(separated_df) + 1))

    # 生成输出文件名
    base, ext = os.path.splitext(input_file)
    output_separated_file = f"{base}_起点终点坐标表.xlsx"

    # 保存到Excel文件
    separated_df.to_excel(output_separated_file, index=False)
    print(f"起点终点坐标表已保存到 {output_separated_file}")

    # 显示统计信息
    total_length = separated_df['线段长度(米)'].sum()
    avg_length = separated_df['线段长度(米)'].mean()
    max_length = separated_df['线段长度(米)'].max()
    min_length = separated_df['线段长度(米)'].min()

    print(f"\n线段长度统计:")
    print(f"总长度: {total_length:.2f} 米")
    print(f"平均长度: {avg_length:.2f} 米")
    print(f"最大长度: {max_length:.2f} 米")
    print(f"最小长度: {min_length:.2f} 米")
    print(f"线段总数: {len(separated_df)} 条")

    return separated_df


# 使用示例
if __name__ == "__main__":
    input_excel = r"E:\0_inspur\1008YunNan\251227燃气\qujing_pipeline_202512271506.xlsx"
    output_excel = r"E:\0_inspur\1008YunNan\251227燃气\qujing_pipeline_202512271506_单条.xlsx"
    output_detailed_excel = r"E:\0_inspur\1008YunNan\251227燃气\qujing_pipeline_202512271506_详细拆分.xlsx"

    split_multi_line_z(input_excel, output_excel, output_detailed_excel)