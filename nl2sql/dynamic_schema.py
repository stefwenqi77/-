from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    data_type: str


@dataclass(frozen=True)
class TableSchema:
    name: str
    columns: tuple[ColumnSchema, ...]

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)


@dataclass(frozen=True)
class EntityLocation:
    table: str
    column: str
    value: str


OFFICIAL_TABLE_ALIASES: dict[str, tuple[str, ...]] = {
    "air_conditioner": ("空调", "柜机", "壁挂", "制冷", "制热", "能效", "冷媒"),
    "desktop_computer": ("台式机", "台式电脑", "主机", "显卡", "处理器", "内存"),
    "digital_camera": (
        "相机", "数码相机", "镜头", "像素", "传感器", "摄影", "微单", "卡片机",
        "中画幅", "富士", "快门", "光圈",
    ),
    "electric_vehicle": (
        "电动车", "电动自行车", "电摩", "整车", "续航里程", "车架", "时速",
        "天鹰", "零跑", "雷诺", "储物箱", "仪表盘",
    ),
    "headphones": (
        "耳机", "蓝牙耳机", "头戴", "真无线", "降噪", "音质", "编解码",
        "JBL", "Tour", "Sony H5", "麦克风",
    ),
    "computer_join_main": ("笔记本", "笔电", "轻薄本", "游戏本", "官方指导价"),
    "computer_join_config": ("笔记本", "电脑配置", "CPU", "内存", "硬盘", "屏幕亮度"),
    "computer_join_price": ("笔记本", "电脑价格", "销量", "库存", "促销", "成交价"),
}

OFFICIAL_DOMAIN_MARKERS: dict[str, tuple[str, ...]] = {
    "air_conditioner": ("空调", "柜机", "壁挂式", "制冷", "制热", "冷媒"),
    "desktop_computer": ("台式机", "台式电脑", "台式主机"),
    "digital_camera": ("相机", "微单", "卡片机", "摄影"),
    "electric_vehicle": ("电动车", "电动自行车", "电摩", "整车"),
    "headphones": ("耳机", "头戴式", "入耳式", "真无线"),
}

OFFICIAL_ATTRIBUTE_MARKERS: dict[str, tuple[str, ...]] = {
    "air_conditioner": (
        "制冷功率", "制热功率", "年耗电量", "能效比", "制冷量", "制热量",
        "室外机", "冷媒", "压缩机", "管道长度",
    ),
    "desktop_computer": (
        "整机重量", "机箱类型", "机箱材质", "散热方式", "散热器类型",
        "电源认证", "电源功率", "操作系统版本", "最大支持内存",
        "最大内存", "处理器最大睿频",
    ),
    "digital_camera": (
        "有效像素", "传感器尺寸", "取景器", "快门速度", "连拍速度",
        "机身五轴防抖",
    ),
    "electric_vehicle": (
        "续航里程", "最高时速", "车架材质", "充电时间", "储物箱容积",
        "整车质保",
    ),
    "headphones": (
        "耳机续航", "降噪深度", "佩戴方式", "耳机类型", "快充时间",
        "防水防尘等级",
    ),
}

LAPTOP_MARKERS = ("笔记本", "笔电", "轻薄本", "游戏本")
LAPTOP_CONFIG_MARKERS = (
    "配置", "cpu", "npu", "独显", "内存总容量", "内存频率", "硬盘位",
    "wifi", "wi-fi", "屏幕亮度", "屏幕响应", "屏幕色域", "配置名称",
    "cpu核心数", "电池容量", "屏幕刷新率", "热管", "散热风扇",
)
LAPTOP_PRICE_MARKERS = (
    "成交", "渠道", "平台", "门店", "仓库", "业务日期", "券后价",
    "销售价", "销量", "销售额", "库存", "现货", "预售", "促销",
    "退款", "订单", "毛利", "交易记录", "发货时效",
)


class SchemaCatalog:
    def __init__(
        self,
        tables: Iterable[TableSchema],
        value_aliases: dict[str, tuple[str, ...]] | None = None,
        entity_locations: Iterable[EntityLocation] | None = None,
        column_value_hints: dict[tuple[str, str], tuple[str, ...]] | None = None,
    ):
        self.tables = tuple(tables)
        self._by_name = {table.name: table for table in self.tables}
        self.value_aliases = value_aliases or {}
        self.entity_locations = tuple(entity_locations or ())
        self.column_value_hints = column_value_hints or {}

    @classmethod
    def from_ddl(cls, path: str | Path) -> "SchemaCatalog":
        ddl = Path(path).read_text(encoding="utf-8")
        table_pattern = re.compile(
            r'CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+["`\[]?([^"`\]\s(]+)'
            r'["`\]]?\s*\((.*?)\)\s*;',
            re.IGNORECASE | re.DOTALL,
        )
        column_pattern = re.compile(
            r'^\s*["`\[]([^"`\]]+)["`\]]\s+([A-Z]+(?:\s*\([^)]*\))?)',
            re.IGNORECASE,
        )

        tables: list[TableSchema] = []
        for table_match in table_pattern.finditer(ddl):
            columns: list[ColumnSchema] = []
            for line in table_match.group(2).splitlines():
                match = column_pattern.match(line.rstrip().rstrip(","))
                if match:
                    columns.append(ColumnSchema(match.group(1), match.group(2).upper()))
            if columns:
                tables.append(TableSchema(table_match.group(1), tuple(columns)))
        if not tables:
            raise ValueError(f"DDL 中没有解析到数据表: {path}")
        return cls(tables)

    @classmethod
    def from_sqlite(cls, path: str | Path) -> "SchemaCatalog":
        connection = sqlite3.connect(path)
        try:
            names = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            tables = []
            for (name,) in names:
                escaped = name.replace('"', '""')
                rows = connection.execute(f'PRAGMA table_info("{escaped}")').fetchall()
                columns = tuple(ColumnSchema(row[1], (row[2] or "TEXT").upper()) for row in rows)
                tables.append(TableSchema(name, columns))
            return cls(tables)
        finally:
            connection.close()

    def with_xlsx_values(self, xlsx_dir: str | Path) -> "SchemaCatalog":
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise RuntimeError("构建官方商品实体索引需要安装 openpyxl>=3.1") from exc

        xlsx_dir = Path(xlsx_dir)
        identity_columns = {
            "品牌",
            "品牌名称",
            "系列",
            "系列名称",
            "型号",
            "型号名称",
            "产品型号",
            "产品标题",
            "配置名称",
            "SKU编码",
        }
        value_aliases: dict[str, tuple[str, ...]] = {}
        entity_locations: list[EntityLocation] = []
        column_value_sets: dict[tuple[str, str], set[str]] = {}
        for table in self.tables:
            workbook_path = xlsx_dir / f"{table.name}.xlsx"
            if not workbook_path.exists():
                continue
            workbook = load_workbook(workbook_path, read_only=True, data_only=True)
            try:
                rows = workbook.active.iter_rows(values_only=True)
                headers = tuple(str(value).strip() if value is not None else "" for value in next(rows))
                selected_indexes = {
                    index
                    for index, header in enumerate(headers)
                    if header in identity_columns
                }
                values = set()
                for row in rows:
                    for index, header in enumerate(headers):
                        if not header:
                            continue
                        value = row[index] if index < len(row) else None
                        if isinstance(value, str):
                            normalized = value.strip()
                            if normalized and len(normalized) <= 48:
                                column_value_sets.setdefault(
                                    (table.name, header), set()
                                ).add(normalized)
                            if index in selected_indexes and len(normalized) >= 2:
                                values.add(normalized)
                                entity_locations.append(
                                    EntityLocation(table.name, headers[index], normalized)
                                )
                value_aliases[table.name] = tuple(sorted(values, key=lambda item: (-len(item), item)))
            finally:
                workbook.close()
        return SchemaCatalog(
            self.tables,
            value_aliases=value_aliases,
            entity_locations=entity_locations,
            column_value_hints={
                key: tuple(sorted(values, key=lambda item: (len(item), item)))
                for key, values in column_value_sets.items()
                if 1 <= len(values) <= 20
            },
        )

    @property
    def table_names(self) -> tuple[str, ...]:
        return tuple(table.name for table in self.tables)

    def get(self, table_name: str) -> TableSchema:
        return self._by_name[table_name]

    def find_entity_locations(self, question: str) -> tuple[EntityLocation, ...]:
        normalized = question.lower().replace(" ", "")
        matches = {
            location
            for location in self.entity_locations
            if location.value.lower().replace(" ", "") in normalized
        }
        return tuple(sorted(matches, key=lambda item: (-len(item.value), item.table, item.column)))

    def select_relevant_tables(self, question: str, limit: int = 4) -> tuple[TableSchema, ...]:
        normalized = question.lower().replace(" ", "")
        explicit_domains = [
            table_name
            for table_name, markers in OFFICIAL_DOMAIN_MARKERS.items()
            if any(marker.lower().replace(" ", "") in normalized for marker in markers)
        ]
        entity_tables = {
            location.table for location in self.find_entity_locations(question)
        }
        explicit_laptop = any(
            marker.lower().replace(" ", "") in normalized for marker in LAPTOP_MARKERS
        )

        if len(explicit_domains) == 1:
            return (self._by_name[explicit_domains[0]],)
        if explicit_laptop:
            return self._select_laptop_tables(normalized)
        if explicit_domains:
            return tuple(self._by_name[name] for name in explicit_domains[:limit])

        attribute_domains = [
            table_name
            for table_name, markers in OFFICIAL_ATTRIBUTE_MARKERS.items()
            if any(marker.lower().replace(" ", "") in normalized for marker in markers)
        ]
        if len(attribute_domains) == 1:
            return (self._by_name[attribute_domains[0]],)

        specific_entity_tables = {
            location.table
            for location in self.find_entity_locations(question)
            if location.column not in {"品牌", "品牌名称"}
        }
        if len(specific_entity_tables) == 1:
            specific_table = next(iter(specific_entity_tables))
            if specific_table.startswith("computer_join_"):
                return self._select_laptop_tables(normalized)
            return (self._by_name[specific_table],)
        if not explicit_domains and len(entity_tables) == 1:
            entity_table = next(iter(entity_tables))
            if entity_table.startswith("computer_join_"):
                return self._select_laptop_tables(normalized)
            if entity_table in self._by_name:
                return (self._by_name[entity_table],)
        if entity_tables:
            ordered_entities = sorted(
                entity_tables,
                key=lambda name: (name.startswith("computer_join_"), name),
            )
            return tuple(self._by_name[name] for name in ordered_entities[:2])

        scored: list[tuple[int, str, TableSchema]] = []
        for table in self.tables:
            score = 0
            for alias in OFFICIAL_TABLE_ALIASES.get(table.name, (table.name,)):
                if alias.lower().replace(" ", "") in normalized:
                    score += 8
            for column in table.columns:
                column_name = column.name.lower().replace("_", "").replace(" ", "")
                if len(column_name) >= 2 and column_name in normalized:
                    score += 3
            for value in self.value_aliases.get(table.name, ()):
                value_name = value.lower().replace(" ", "")
                if value_name and value_name in normalized:
                    score += 12
            scored.append((score, table.name, table))

        scored.sort(key=lambda item: (-item[0], item[1]))
        fallback_limit = max(1, min(limit, 2))
        selected = [item[2] for item in scored if item[0] > 0][:fallback_limit]
        if not selected:
            selected = [item[2] for item in scored[:fallback_limit]]
        return tuple(selected)

    def _select_laptop_tables(self, normalized_question: str) -> tuple[TableSchema, ...]:
        names = ["computer_join_main"]
        if any(marker.replace(" ", "") in normalized_question for marker in LAPTOP_CONFIG_MARKERS):
            names.append("computer_join_config")
        if any(marker.replace(" ", "") in normalized_question for marker in LAPTOP_PRICE_MARKERS):
            names.append("computer_join_price")
        return tuple(self._by_name[name] for name in names if name in self._by_name)

    def to_value_hints(
        self,
        tables: Iterable[TableSchema] | None = None,
        question: str = "",
        max_characters: int = 1200,
    ) -> str:
        selected = tuple(tables) if tables is not None else self.tables
        selected_names = {table.name for table in selected}
        lines: list[str] = []

        if question:
            matched_entities: dict[str, list[str]] = {}
            for location in self.find_entity_locations(question):
                if location.table in selected_names:
                    matched_entities.setdefault(location.table, []).append(location.value)
            for table_name, values in matched_entities.items():
                unique_values = tuple(dict.fromkeys(values))
                lines.append(
                    f"- {table_name} 问题中命中的实体值: {', '.join(unique_values[:8])}"
                )

            normalized_question = _normalize_hint_text(question)
            for table in selected:
                for column in table.columns:
                    values = self.column_value_hints.get((table.name, column.name), ())
                    if not values:
                        continue
                    relevant = _column_matches_question(
                        column.name, normalized_question
                    ) or any(
                        _value_matches_question(value, normalized_question)
                        for value in values
                    )
                    if not relevant:
                        continue
                    lines.append(
                        f"- {table.name}.{column.name} 可选完整值: "
                        f"{', '.join(values[:12])}"
                    )
        else:
            for table in selected:
                aliases = self.value_aliases.get(table.name, ())
                if aliases:
                    lines.append(
                        f"- {table.name} 实体值示例: {', '.join(aliases[:12])}"
                    )

        if not lines:
            return ""
        lines.append("- 布尔/开关类字段值: 统一用 '是' 或 '否'（不是 '支持'/'不支持'/'有'/'无'）")
        bounded: list[str] = []
        used = len("数据值参考：\n")
        for line in lines:
            if bounded and used + len(line) + 1 > max_characters:
                break
            bounded.append(line)
            used += len(line) + 1
        return "数据值参考：\n" + "\n".join(bounded)

    def to_prompt(self, tables: Iterable[TableSchema] | None = None) -> str:
        selected = tuple(tables) if tables is not None else self.tables
        lines = []
        for table in selected:
            columns = ", ".join(
                f"{column.name} {column.data_type}" for column in table.columns
            )
            lines.append(f"- {table.name}({columns})")
        selected_names = {table.name for table in selected}
        if selected_names.intersection(
            {"computer_join_main", "computer_join_config", "computer_join_price"}
        ):
            lines.append(
                "- JOIN_HINT: computer_join_main、computer_join_config、"
                "computer_join_price 使用 SKU_ID 关联；主表与配置表也包含笔记本ID、型号ID。"
            )
        return "\n".join(lines)


def _normalize_hint_text(value: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", value.lower())


def _column_matches_question(column_name: str, normalized_question: str) -> bool:
    normalized_column = _normalize_hint_text(column_name)
    if len(normalized_column) >= 2 and normalized_column in normalized_question:
        return True
    base = re.sub(
        r"(?:类型|标准|方式|标识|状态|名称|版本|等级)$", "", normalized_column
    )
    return len(base) >= 3 and base in normalized_question


def _value_matches_question(value: str, normalized_question: str) -> bool:
    normalized_value = _normalize_hint_text(value)
    if len(normalized_value) >= 2 and normalized_value in normalized_question:
        return True
    pieces = re.split(r"[（）()\[\]【】,，/、;；]+", value)
    return any(
        len(piece) >= 3 and piece in normalized_question
        for piece in (_normalize_hint_text(item) for item in pieces)
    )
