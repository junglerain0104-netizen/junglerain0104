#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
读取 GeoJSON，补齐雪花 ID，并导出名称-ID 对照表（Excel/CSV）。
默认名称字段为 O_Name（可通过 --name-field 覆盖），保持与现有生成 ID 脚本一致。
"""

import csv
import json
import sys
from pathlib import Path

try:
    import pandas as pd  # type: ignore
except ImportError:
    pd = None

from add_snowflake_id import SnowflakeIDGenerator

# === 用户可配置区域（修改这里即可） ===
# 输入 GeoJSON 路径
INPUT_GEOJSON = "马龙区污水_处理后-with_id.json"
# 输出 GeoJSON 路径；为 None 时自动在原名后加 -with-id
OUTPUT_GEOJSON = None
# 名称-ID 对照表输出路径；为 None 时自动用“{输入文件名}-名称匹配id结果.xlsx”
MAPPING_PATH = None
# properties 中的名称字段
NAME_FIELD = "O_Name"
# === 配置结束 ===


def ensure_ids_and_collect_mapping(data, name_field: str) -> tuple[list[dict], int, int]:
    """
    补齐 GeoJSON 的 ID，并收集名称-ID 对照。

    Returns:
        mapping_rows: [{'id': str, 'name': str}]
        feature_count: 新增 feature ID 数
        coordinate_count: 新增 geometry coordinate_ids 数（若生成）
    """
    id_generator = SnowflakeIDGenerator(datacenter_id=1, worker_id=1)
    mapping_rows: list[dict] = []
    feature_count = 0
    coordinate_count = 0

    # 顶层 ID
    if "id" not in data:
        data["id"] = str(id_generator.generate_id())

    features = data.get("features", [])
    if not isinstance(features, list):
        return mapping_rows, feature_count, coordinate_count

    for feature in features:
        # feature ID
        if "id" not in feature:
            feature["id"] = str(id_generator.generate_id())
            feature_count += 1

        props = feature.get("properties", {})
        if isinstance(props, dict):
            if "id" not in props:
                props["id"] = str(id_generator.generate_id())
            # 收集名称
            if name_field in props:
                mapping_rows.append(
                    {"id": str(feature["id"]), "name": str(props[name_field])}
                )
            else:
                # 缺少名称时用占位符
                mapping_rows.append({"id": str(feature["id"]), "name": ""})

        geom = feature.get("geometry", {})
        if isinstance(geom, dict):
            if "id" not in geom:
                geom["id"] = str(id_generator.generate_id())
            coords = geom.get("coordinates")
            if isinstance(coords, list):
                coord_ids = []
                for _ in range(len(coords)):
                    coord_id = str(id_generator.generate_id())
                    coord_ids.append(coord_id)
                    coordinate_count += 1
                if coord_ids:
                    geom["coordinate_ids"] = coord_ids

    return mapping_rows, feature_count, coordinate_count


def write_mapping(mapping_rows: list[dict], output_path: Path):
    """
    将映射写入 Excel（若可用）或 CSV。ID 以文本写入，避免科学计数法。
    """
    output_path = output_path.with_suffix(output_path.suffix or ".xlsx")

    if pd:
        df = pd.DataFrame(mapping_rows)
        # 强制字符串防止科学计数法
        for col in df.columns:
            df[col] = df[col].astype(str)
        try:
            df.to_excel(output_path, index=False)
            print(f"已写出 Excel: {output_path}")
            return
        except Exception as exc:  # pragma: no cover - 仅兜底
            print(f"写出 Excel 失败，改用 CSV。原因: {exc}")

    # 无 pandas 时退化为 CSV
    csv_path = output_path.with_suffix(".csv")
    with csv_path.open("w", encoding="utf-8") as f:  # type: ignore
        f.write("id,name\n")
        for row in mapping_rows:
            # 简单转义逗号和引号
            name = str(row["name"]).replace('"', '""')
            f.write(f'"{row["id"]}","{name}"\n')
    print(f"已写出 CSV: {csv_path}（可用 Excel 打开，ID 以文本方式保存）")


def main():
    """
    直接在下面配置文件路径和名称字段即可执行，无需命令行参数。
    """
    input_path = Path(INPUT_GEOJSON)
    if not input_path.exists():
        print(f"找不到文件: {input_path}")
        sys.exit(1)

    output_geojson = (
        Path(OUTPUT_GEOJSON)
        if OUTPUT_GEOJSON
        else input_path.with_stem(input_path.stem + "-with-id")
    )

    mapping_output = (
        Path(MAPPING_PATH)
        if MAPPING_PATH
        else input_path.with_stem(input_path.stem + "-名称匹配id结果").with_suffix(".xlsx")
    )

    with input_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    mapping_rows, feature_count, coordinate_count = ensure_ids_and_collect_mapping(
        data, NAME_FIELD
    )

    with output_geojson.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已保存带 ID 的 GeoJSON: {output_geojson}")
    print(f"- 新增 feature ID 数量: {feature_count}")
    print(f"- 新增 coordinate_ids 数量: {coordinate_count}")

    write_mapping(mapping_rows, mapping_output)


if __name__ == "__main__":
    main()

