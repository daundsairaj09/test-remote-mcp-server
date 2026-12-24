
import os
import json
import sqlite3
import aiosqlite

from fastmcp import FastMCP



import os
import tempfile
import sqlite3
import aiosqlite
import json

from fastmcp import FastMCP

# Use a writable temporary directory
BASE_DIR = tempfile.gettempdir()

DB_PATH = os.path.join(BASE_DIR, "expenses.db")

# Categories file remains alongside main.py
CATEGORIES_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "categories.json"
)

print(f"Database path: {DB_PATH}")

mcp = FastMCP("ExpenseTracker")


# ============================================================
# 2. DATABASE INITIALIZATION
# ============================================================

def init_db():
    """Create the expenses table if it does not already exist."""

    try:
        with sqlite3.connect(DB_PATH) as db:
            db.execute("PRAGMA journal_mode=WAL")

            db.execute("""
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                )
            """)

            db.commit()

        print("Database initialized successfully.")

    except Exception as e:
        print(f"Database initialization error: {e}")
        raise


init_db()


# ============================================================
# 3. TOOL 1: ADD EXPENSE
# ============================================================

@mcp.tool()
async def add_expense(
    date: str,
    amount: float,
    category: str,
    subcategory: str = "",
    note: str = ""
):
    """Add a new expense entry to the database."""

    try:
        if amount <= 0:
            return {"status": "error", "message": "Amount must be greater than zero."}

        async with aiosqlite.connect(DB_PATH) as db:

            cursor = await db.execute(
                """
                INSERT INTO expenses
                (date, amount, category, subcategory, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                (date, amount, category, subcategory, note)
            )

            expense_id = cursor.lastrowid
            await db.commit()

            return {
                "status": "success",
                "id": expense_id,
                "message": "Expense added successfully."
            }

    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================
# 4. TOOL 2: LIST EXPENSES
# ============================================================

@mcp.tool()
async def list_expenses(start_date: str, end_date: str):
    """List all expenses within an inclusive date range."""

    try:
        async with aiosqlite.connect(DB_PATH) as db:

            cursor = await db.execute(
                """
                SELECT id, date, amount, category, subcategory, note
                FROM expenses
                WHERE date BETWEEN ? AND ?
                ORDER BY date DESC, id DESC
                """,
                (start_date, end_date)
            )

            columns = [column[0] for column in cursor.description]
            rows = await cursor.fetchall()

            return [dict(zip(columns, row)) for row in rows]

    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================
# 5. TOOL 3: SUMMARIZE EXPENSES
# ============================================================

@mcp.tool()
async def summarize(
    start_date: str,
    end_date: str,
    category: str | None = None
):
    """Summarize total spending and transaction count by category."""

    try:
        async with aiosqlite.connect(DB_PATH) as db:

            query = """
                SELECT
                    category,
                    SUM(amount) AS total_amount,
                    COUNT(*) AS count
                FROM expenses
                WHERE date BETWEEN ? AND ?
            """

            params = [start_date, end_date]

            if category:
                query += " AND category = ?"
                params.append(category)

            query += " GROUP BY category ORDER BY total_amount DESC"

            cursor = await db.execute(query, params)

            columns = [column[0] for column in cursor.description]
            rows = await cursor.fetchall()

            return [dict(zip(columns, row)) for row in rows]

    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================
# 6. NEW TOOL 4: COMPARE EXPENSES
# ============================================================

@mcp.tool()
async def compare_expenses(
    current_start: str,
    current_end: str,
    previous_start: str,
    previous_end: str
):
    """
    Compare total expenses across two date ranges.
    Returns totals, difference and percentage change.
    """

    try:
        async with aiosqlite.connect(DB_PATH) as db:

            query = """
                SELECT COALESCE(SUM(amount), 0)
                FROM expenses
                WHERE date BETWEEN ? AND ?
            """

            cursor = await db.execute(query, (current_start, current_end))
            current_total = (await cursor.fetchone())[0]

            cursor = await db.execute(query, (previous_start, previous_end))
            previous_total = (await cursor.fetchone())[0]

            difference = current_total - previous_total

            percentage_change = (
                (difference / previous_total) * 100
                if previous_total != 0
                else None
            )

            if difference > 0:
                status = "increased"
            elif difference < 0:
                status = "decreased"
            else:
                status = "unchanged"

            return {
                "status": "success",
                "current_period_total": round(current_total, 2),
                "previous_period_total": round(previous_total, 2),
                "difference": round(difference, 2),
                "percentage_change": (
                    round(percentage_change, 2)
                    if percentage_change is not None
                    else None
                ),
                "spending_trend": status
            }

    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================
# 7. NEW TOOL 5: SEARCH EXPENSES
# ============================================================

@mcp.tool()
async def search_expenses(
    keyword: str = "",
    category: str = "",
    min_amount: float = 0,
    max_amount: float = 100000000
):
    """
    Search expenses using a keyword, category and amount range.
    Keyword searches note, subcategory and category fields.
    """

    try:
        if min_amount < 0 or max_amount < 0:
            return {"status": "error", "message": "Amounts cannot be negative."}

        if min_amount > max_amount:
            return {"status": "error", "message": "Minimum amount cannot exceed maximum amount."}

        async with aiosqlite.connect(DB_PATH) as db:

            query = """
                SELECT id, date, amount, category, subcategory, note
                FROM expenses
                WHERE amount BETWEEN ? AND ?
            """

            params = [min_amount, max_amount]

            if keyword:
                query += """
                    AND (
                        note LIKE ?
                        OR subcategory LIKE ?
                        OR category LIKE ?
                    )
                """
                search_term = f"%{keyword}%"
                params.extend([search_term, search_term, search_term])

            if category:
                query += " AND category = ?"
                params.append(category)

            query += " ORDER BY date DESC, id DESC"

            cursor = await db.execute(query, params)

            columns = [column[0] for column in cursor.description]
            rows = await cursor.fetchall()

            return {
                "status": "success",
                "result_count": len(rows),
                "expenses": [
                    dict(zip(columns, row))
                    for row in rows
                ]
            }

    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================
# 8. NEW TOOL 6: GET SPENDING INSIGHTS
# ============================================================

@mcp.tool()
async def get_spending_insights(
    start_date: str,
    end_date: str
):
    """
    Generate descriptive spending insights for a date range.
    Includes category breakdown, average transaction and largest expenses.
    """

    try:
        async with aiosqlite.connect(DB_PATH) as db:

            # Spending grouped by category
            category_query = """
                SELECT
                    category,
                    SUM(amount) AS total,
                    COUNT(*) AS transactions
                FROM expenses
                WHERE date BETWEEN ? AND ?
                GROUP BY category
                ORDER BY total DESC
            """

            cursor = await db.execute(
                category_query,
                (start_date, end_date)
            )

            categories = await cursor.fetchall()

            total_spending = sum(row[1] for row in categories)
            total_transactions = sum(row[2] for row in categories)

            average_transaction = (
                total_spending / total_transactions
                if total_transactions > 0
                else 0
            )

            highest_category = (
                categories[0][0]
                if categories
                else None
            )

            # Find the five largest expenses
            largest_query = """
                SELECT date, amount, category, note
                FROM expenses
                WHERE date BETWEEN ? AND ?
                ORDER BY amount DESC
                LIMIT 5
            """

            cursor = await db.execute(
                largest_query,
                (start_date, end_date)
            )

            largest_transactions = await cursor.fetchall()

            return {
                "status": "success",
                "period": {
                    "start_date": start_date,
                    "end_date": end_date
                },
                "total_spending": round(total_spending, 2),
                "total_transactions": total_transactions,
                "average_transaction": round(average_transaction, 2),
                "highest_spending_category": highest_category,

                "category_breakdown": [
                    {
                        "category": row[0],
                        "total": round(row[1], 2),
                        "transactions": row[2]
                    }
                    for row in categories
                ],

                "largest_transactions": [
                    {
                        "date": row[0],
                        "amount": row[1],
                        "category": row[2],
                        "note": row[3]
                    }
                    for row in largest_transactions
                ]
            }

    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================
# 9. RESOURCE: EXPENSE CATEGORIES
# ============================================================

@mcp.resource(
    "expense:///categories",
    mime_type="application/json"
)
def categories():
    """Provide the list of available expense categories."""

    default_categories = {
        "categories": [
            "Food & Dining",
            "Transportation",
            "Shopping",
            "Entertainment",
            "Bills & Utilities",
            "Healthcare",
            "Travel",
            "Education",
            "Business",
            "Other"
        ]
    }

    try:
        with open(CATEGORIES_PATH, "r", encoding="utf-8") as file:
            return file.read()

    except FileNotFoundError:
        return json.dumps(default_categories, indent=2)

    except Exception as e:
        return json.dumps({"error": str(e)})


# ============================================================
# 10. PROMPT: FINANCIAL COACH
# ============================================================

@mcp.prompt()
def financial_coach(
    period: str,
    spending_data: str
) -> str:
    """
    Generate a structured financial analysis prompt using expense data.
    """

    return f"""
You are an expert personal finance analyst.

Analyse the user's actual expense data for this period:

PERIOD: {period}

EXPENSE DATA:
{spending_data}

YOUR TASK:

1. Spending Overview:
   Explain the total spending and overall pattern.

2. Category Analysis:
   Identify the highest and lowest spending categories.

3. Spending Behaviour:
   Identify any noticeable patterns or unusually large transactions.
   Only identify patterns supported by the supplied data.

4. Budget Recommendations:
   Suggest three practical ways to manage or reduce expenses.

5. Financial Assessment:
   Give a short, balanced assessment of the user's spending habits.

IMPORTANT RULES:
- Use Indian Rupees (INR).
- Do not invent numbers or transactions.
- Base every observation on the supplied data.
- If data is missing, clearly mention it.
- Distinguish facts from recommendations.
- Use simple language and a structured response.
"""


# ============================================================
# 11. START MCP SERVER
# ============================================================

if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=8000
    )
