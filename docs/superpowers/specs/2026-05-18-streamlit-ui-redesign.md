# Streamlit UI Redesign Design

## Goal

Make the Streamlit version the primary presentation interface for the NL2SQL course project. The interface must look polished enough for screenshots, keep all Chinese text readable, and clearly demonstrate the assignment-required algorithm pipeline.

## Scope

This redesign changes only the presentation layer and related documentation. The stable `nl2sql/` engine, database schema, and tests remain intact unless a UI integration bug exposes a real issue.

## Layout

The app uses a professional light dashboard layout:

- A compact hero section explains the project in one sentence.
- A sidebar contains sample questions, database status, and run tips.
- The main query panel contains the question input and query button.
- A pipeline section shows question classification, table matching, field matching, SQL safety validation, and execution state.
- SQL, result table, and natural-language answer appear as separate cards.
- An algorithm section explains data structures, complexity, and error handling for course reporting.

## Visual Direction

Use a quiet data-console style: white surfaces, light borders, subtle shadows, blue-green accent colors, and restrained typography. Avoid a dark heavy sidebar as the dominant visual. Keep cards compact and readable for screenshots.

## Testing

Add a UI content test that imports `app.py` and verifies key Chinese sample questions and section labels are intact. This catches the current mojibake problem and prevents future encoding regressions.
