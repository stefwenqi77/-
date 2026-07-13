# NL2SQL Product QA Design

## Goal

Build a course-project friendly product question answering system. The user enters a Chinese product question, the system classifies the question, matches a product table and fields, generates safe SQL, queries SQLite, and returns a natural-language answer.

## Scope

The system supports phones, laptops, and earphones. It focuses on query, filter, count, ranking, maximum, minimum, stock, and noise-cancelling questions. It does not depend on a large model API, so the demo remains stable in class.

## Architecture

The project is split into four algorithm modules required by the assignment:

1. Question classification: detect query type such as price, stock, filter, count, max, min, and ranking.
2. Table-structure matching: map product words such as 手机, 笔记本, 耳机 to SQLite tables.
3. SQL generation: build a SELECT statement from a small set of templates.
4. Result validation: reject unsafe SQL, handle empty results, and produce clear fallback messages.

The Streamlit interface displays the user question, generated SQL, raw query result, and final reply.

## Core Data Structures

- `schema_map`: table names, display names, and field metadata.
- `table_keywords`: product type aliases mapped to table names.
- `field_aliases`: Chinese phrases mapped to database fields.
- `attribute_index`: searchable product attributes used by matcher logic.
- `query_templates`: query type to SQL construction pattern.
- `query_cache`: in-memory cache keyed by normalized user question.

## Data

The demo database uses SQLite. Seed data is realistic but curated for stable testing and demonstration. It includes model name, brand, category-specific attributes, price, stock, and sales.

## Error Handling

Only SELECT statements are allowed. SQL containing write or DDL keywords is rejected. Unsupported questions return a friendly explanation and suggested examples. Empty results return a valid answer instead of an exception.

## Testing

Unit tests cover question classification, table matching, SQL generation, SQL safety validation, database execution, and answer generation.

## Deliverables

- Runnable Streamlit app.
- SQLite initialization script and seed data.
- Algorithm explanation report.
- Test cases and run instructions.
