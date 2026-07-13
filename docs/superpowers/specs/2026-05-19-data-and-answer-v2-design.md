# Data And Answer V2 Design

## Goal

Improve the project from a small demo into a fuller course-design prototype by expanding the seed dataset and making the natural-language answer area visually prominent.

## Scope

The V2 update keeps the rule-based NL2SQL engine stable. It expands `products.csv`, rebuilds SQLite from the larger dataset, adds a database overview to the UI, adds a more prominent answer card, and documents data sources.

## Data Design

The product dataset grows to 70 records:

- 30 phones
- 20 laptops
- 20 earphones

Product names and basic specs reference official or public product specifications where practical. Price, stock, and sales remain simulated course-demo fields.

## UI Design

The answer area becomes a featured card with:

- "智能客服回复" label
- larger answer text
- accent border and highlighted background
- metadata row showing SQL validation state, result count, and cache state

The page also shows total product counts and per-table counts near the top.

## Testing

Tests cover expanded table counts, readable Chinese UI text, answer card HTML, and core NL2SQL behavior.
