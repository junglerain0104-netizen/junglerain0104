import os
from typing import Dict, List, Tuple

import math
import pandas as pd

try:
    import shapefile  # pyshp
except ImportError as e:
    raise SystemExit("需要安装 pyshp 库: pip install pyshp") from e


# ================= 配置（请按需修改） =================
# 输入/输出CSV路径（输入需包含列: longitude, latidute）
INPUT_CSV = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\交叉路口.csv"
# OUTPUT_CSV 将根据 INPUT_CSV 自动生成，格式为 {输入文件名}_output.csv

# 输出SHP目录（生成两个SHP）：
#   {csv文件名}+转换前GCJ-02.shp
#   {csv文件名}+转换后4490.shp
OUTPUT_SHP_DIR = r"E:\微信文件\WeChat Files\wxid_2wzfir9ge5x122\FileStorage\File\2025-11\qujing_pipeline_info_202511251724\交叉路口"

# CSV列名
LON_FIELD = "longitude"
LAT_FIELD = "latitude"  # 注意：按你的输入表头（存在拼写 latidute）


# ================= GCJ-02 <-> WGS84 近似转换（4490≈WGS84） =================
# 说明：CGCS2000(EPSG:4490)与WGS84数值非常接近（厘米级差异），常以同样坐标值使用。
# 此处采用常用GCJ-02→WGS84算法，结果直接视作4490坐标输出。

PI = math.pi
A = 6378245.0
EE = 0.00669342162296594323


def _out_of_china(lon: float, lat: float) -> bool:
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(lon: float, lat: float) -> float:
    ret = -100.0 + 2.0 * lon + 3.0 * lat + 0.2 * lat * lat + 0.1 * lon * lat + 0.2 * math.sqrt(abs(lon))
    ret += (20.0 * math.sin(6.0 * lon * PI) + 20.0 * math.sin(2.0 * lon * PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lat * PI) + 40.0 * math.sin(lat / 3.0 * PI)) * 2.0 / 3.0
    ret += (160.0 * math.sin(lat / 12.0 * PI) + 320.0 * math.sin(lat * PI / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(lon: float, lat: float) -> float:
    ret = 300.0 + lon + 2.0 * lat + 0.1 * lon * lon + 0.1 * lon * lat + 0.1 * math.sqrt(abs(lon))
    ret += (20.0 * math.sin(6.0 * lon * PI) + 20.0 * math.sin(2.0 * lon * PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lon * PI) + 40.0 * math.sin(lon / 3.0 * PI)) * 2.0 / 3.0
    ret += (150.0 * math.sin(lon / 12.0 * PI) + 300.0 * math.sin(lon / 30.0 * PI)) * 2.0 / 3.0
    return ret


def gcj02_to_wgs84(lon: float, lat: float) -> Tuple[float, float]:
    if _out_of_china(lon, lat):
        return lon, lat
    d_lat = _transform_lat(lon - 105.0, lat - 35.0)
    d_lon = _transform_lon(lon - 105.0, lat - 35.0)
    rad_lat = lat / 180.0 * PI
    magic = math.sin(rad_lat)
    magic = 1 - EE * magic * magic
    sqrt_magic = math.sqrt(magic)
    d_lat = (d_lat * 180.0) / ((A * (1 - EE)) / (magic * sqrt_magic) * PI)
    d_lon = (d_lon * 180.0) / (A / sqrt_magic * math.cos(rad_lat) * PI)
    wgs_lat = lat - d_lat
    wgs_lon = lon - d_lon
    return wgs_lon, wgs_lat


# ================= Shapefile 写入工具（pyshp） =================

EPSG4490_WKT = (
    'GEOGCS["China Geodetic Coordinate System 2000",'
    'DATUM["China_2000",SPHEROID["CGCS2000",6378137,298.257222101]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],'
    'AXIS["Longitude",EAST],AXIS["Latitude",NORTH]]'
)

EPSG4326_WKT = (
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]'
)


def _sanitize_field_name(name: str, used: Dict[str, int]) -> str:
    # DBF 字段名最多10字符，使用大写与下划线，避免重复
    import re
    base = re.sub(r"[^0-9A-Za-z_]", "_", name).upper()
    if len(base) > 10:
        base = base[:10]
    cand = base or "F"
    while cand in used:
        idx = used[cand] + 1
        used[cand] = idx
        suff = str(idx)
        cand = (base[: (10 - len(suff))] + suff)
    used[cand] = 0
    return cand


def _add_fields_from_df(w, df: pd.DataFrame, exclude: List[str]) -> Tuple[List[str], Dict[str, str]]:
    # 返回 (字段顺序列表, 原名->DBF名 映射)
    used: Dict[str, int] = {}
    order: List[str] = []
    mapping: Dict[str, str] = {}
    for col in df.columns:
        if col in exclude:
            continue
        dbf_name = _sanitize_field_name(col, used)
        order.append(col)
        mapping[col] = dbf_name
        dtype = str(df[col].dtype)
        if dtype.startswith("int"):
            w.field(dbf_name, "N", size=18, decimal=0)
        elif dtype.startswith("float"):
            w.field(dbf_name, "F", size=18, decimal=8)
        elif dtype == "bool":
            w.field(dbf_name, "L")
        else:
            # 其他（含datetime/object）统一存为字符串
            w.field(dbf_name, "C", size=254)
    return order, mapping


def _write_prj(shp_path: str, wkt: str) -> None:
    prj_path = os.path.splitext(shp_path)[0] + ".prj"
    with open(prj_path, "w", encoding="utf-8") as f:
        f.write(wkt)
    # 编码文件（UTF-8）
    cpg_path = os.path.splitext(shp_path)[0] + ".cpg"
    with open(cpg_path, "w", encoding="utf-8") as f:
        f.write("UTF-8")


def write_points_shp(df: pd.DataFrame, lon_col: str, lat_col: str, shp_path: str, prj_wkt: str) -> None:
    df_valid = df[[lon_col, lat_col] + [c for c in df.columns if c not in [lon_col, lat_col]]].copy()
    # 过滤无效坐标
    def _to_float(x):
        try:
            return float(x)
        except Exception:
            return None

    df_valid["_lon"] = df_valid[lon_col].apply(_to_float)
    df_valid["_lat"] = df_valid[lat_col].apply(_to_float)
    df_valid = df_valid.dropna(subset=["_lon", "_lat"])  # 仅保留坐标有效的行

    w = shapefile.Writer(shp_path, shapeType=shapefile.POINT, encoding="utf-8")
    # 添加属性字段
    exclude = ["_lon", "_lat"]
    order, mapping = _add_fields_from_df(w, df_valid.drop(columns=["_lon", "_lat"]) , exclude=[])

    for _, row in df_valid.iterrows():
        w.point(float(row["_lon"]), float(row["_lat"]))
        rec = []
        for col in order:
            val = row[col]
            if pd.isna(val):
                rec.append(None)
            else:
                rec.append(val if not isinstance(val, pd.Timestamp) else val.isoformat())
        w.record(*rec)
    w.close()
    _write_prj(shp_path, prj_wkt)


def main() -> None:
    if not os.path.exists(INPUT_CSV):
        raise SystemExit(f"找不到输入CSV: {INPUT_CSV}")

    # 根据输入文件名自动生成输出文件名
    input_dir = os.path.dirname(INPUT_CSV)
    base_name = os.path.splitext(os.path.basename(INPUT_CSV))[0]
    OUTPUT_CSV = os.path.join(input_dir, f"{base_name}_output.csv")
    
    shp_gcj_path = os.path.join(OUTPUT_SHP_DIR, f"{base_name}+转换前GCJ-02.shp")
    shp_4490_path = os.path.join(OUTPUT_SHP_DIR, f"{base_name}+转换后4490.shp")

    df = pd.read_csv(INPUT_CSV, encoding="utf-8-sig")
    if LON_FIELD not in df.columns or LAT_FIELD not in df.columns:
        raise ValueError(f"CSV缺少必要列: {LON_FIELD},{LAT_FIELD}")

    # 计算转换后坐标（4490）
    lon_4490: List[float] = []
    lat_4490: List[float] = []
    for _, row in df.iterrows():
        try:
            lon = float(row[LON_FIELD])
            lat = float(row[LAT_FIELD])
            x, y = gcj02_to_wgs84(lon, lat)
        except Exception:
            x, y = (None, None)
        lon_4490.append(x)
        lat_4490.append(y)

    df["longitude_4490"] = lon_4490
    df["latitude_4490"] = lat_4490

    # 输出CSV（保留所有字段 + 新列）
    df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")

    # 生成转换前（GCJ-02）点SHP
    write_points_shp(df, LON_FIELD, LAT_FIELD, shp_gcj_path, EPSG4326_WKT)
    # 生成转换后（4490）点SHP
    write_points_shp(df, "longitude_4490", "latitude_4490", shp_4490_path, EPSG4490_WKT)

    print(f"已输出CSV: {OUTPUT_CSV}")
    print(f"已输出SHP: {shp_gcj_path}")
    print(f"已输出SHP: {shp_4490_path}")


if __name__ == "__main__":
    main()


