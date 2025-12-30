#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将 CSV 管线数据补充雪花 ID 并追加到已有 GeoJSON 中。
要求：
1) CSV 中包含几何列（the_geom 或 the_geom_str，WKT）
2) 为每条 CSV 记录生成雪花 ID，写入 feature.id / properties.id / geometry.id
3) 追加到已有 GeoJSON（保持 FeatureCollection 结构），输出新文件
"""

import json
import sys
from pathlib import Path

try:
    import pandas as pd  # type: ignore
except ImportError:
    pd = None

try:
    from shapely import wkt
    from shapely.geometry import mapping
except ImportError:
    wkt = None
    mapping = None

from add_snowflake_id import SnowflakeIDGenerator


# === 用户可配置区域（修改这里即可） ===
INPUT_CSV = "沾益区补充数据1.csv"              # 待补充的 CSV 文件
INPUT_JSON = "沾益区燃气with_id.json"  # 原始 GeoJSON（FeatureCollection）
OUTPUT_JSON = "沾益区燃气with_id_merged.json"
# 补充ID后的CSV输出路径（便于后续使用/核对）
OUTPUT_CSV = "沾益区补充数据1_with_id.csv"
# CSV 中几何列候选，按顺序优先
GEOM_COLUMNS = ["the_geom", "the_geom_str"]
# === 配置结束 ===


def load_csv(csv_path: Path) -> pd.DataFrame:
    """读取 CSV，自动尝试常见编码，保持字符串类型。"""
    if pd is None:
        raise ImportError("需要 pandas，请先安装：pip install pandas")
    encodings = ["utf-8", "utf-8-sig", "gbk", "ansi"]
    last_err = None
    for enc in encodings:
        try:
            return pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding=enc)
        except Exception as exc:  # pragma: no cover - 仅兜底
            last_err = exc
    raise last_err


def pick_geom_wkt(row) -> str | None:
    for col in GEOM_COLUMNS:
        if col in row and row[col]:
            return row[col]
    return None


def row_to_feature(row: dict, id_gen: SnowflakeIDGenerator):
    geom_wkt = pick_geom_wkt(row)
    if geom_wkt is None:
        return None, "缺少几何列(the_geom/the_geom_str)"
    if wkt is None or mapping is None:
        return None, "需要 shapely 解析 WKT，请先安装：pip install shapely"
    try:
        geom = wkt.loads(geom_wkt)
        geom_geojson = mapping(geom)
    except Exception as exc:
        return None, f"WKT 解析失败: {exc}"

    # 生成雪花ID
    feature_id = str(id_gen.generate_id())
    geom_id = str(id_gen.generate_id())
    props_id = str(id_gen.generate_id())

    # properties：除几何列外全部保留
    props = {k: ("" if v is None else str(v)) for k, v in row.items() if k not in GEOM_COLUMNS}
    props.setdefault("id", props_id)

    feature = {
        "type": "Feature",
        "id": feature_id,
        "geometry": {
            **geom_geojson,
            "id": geom_id,
        },
        "properties": props,
    }
    return feature, None


def main():
    root = Path(".")
    csv_path = root / INPUT_CSV
    json_path = root / INPUT_JSON
    out_path = root / OUTPUT_JSON

    if not csv_path.exists():
        print(f"错误：找不到 CSV 文件 {csv_path}")
        sys.exit(1)
    if not json_path.exists():
        print(f"错误：找不到 JSON 文件 {json_path}")
        sys.exit(1)

    df = load_csv(csv_path)
    print(f"CSV 记录数: {len(df)}")

    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        print("错误：输入 JSON 不是 FeatureCollection 结构")
        sys.exit(1)

    features = data.get("features", [])
    if not isinstance(features, list):
        print("错误：JSON 中 features 不是列表")
        sys.exit(1)

    # 顶层补 ID（如果没有）
    id_gen = SnowflakeIDGenerator(datacenter_id=1, worker_id=1)
    if "id" not in data:
        data["id"] = str(id_gen.generate_id())

    added = 0
    failed = 0
    enriched_rows = []
    for _, row in df.iterrows():
        feat, err = row_to_feature(row, id_gen)
        if err:
            failed += 1
            print(f"[跳过] {err}")
            continue
        features.append(feat)
        added += 1
        # 生成补充ID后的行，保留原列并追加新列
        new_row = row.to_dict()
        new_row["id"] = feat["properties"].get("id", "")
        new_row["feature_id"] = feat.get("id", "")
        new_row["geometry_id"] = feat.get("geometry", {}).get("id", "")
        enriched_rows.append(new_row)

    data["features"] = features

    with out_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # 写出补充ID后的CSV
    if enriched_rows:
        try:
            pd.DataFrame(enriched_rows).to_csv(
                root / OUTPUT_CSV, index=False, encoding="utf-8-sig"
            )
            print(f"已输出补充ID的CSV: {root / OUTPUT_CSV}")
        except Exception as exc:  # pragma: no cover - 兜底
            print(f"[警告] 写补充ID CSV失败: {exc}")

    print(f"已输出: {out_path}")
    print(f"- 新增要素: {added}")
    print(f"- 跳过/失败: {failed}")


if __name__ == "__main__":
    main()

