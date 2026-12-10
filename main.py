"""Company global helpdesk: manager + five department agents."""

import asyncio
import os
import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.teams import Swarm
from autogen_ext.models.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv


DEPARTMENTS = {
    "it_agent": "IT Helpdesk",
    "hr_agent": "HR",
    "admin_agent": "Admin",
    "finance_agent": "Finance",
    "sales_agent": "Sales",
}
DATABASE_PATH = Path(__file__).with_name("tickets.db")
HR_GUIDE_PATH = Path(__file__).with_name("hr_guide.md")


def initialize_ticket_store() -> None:
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS tickets (
                ticket_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                request TEXT NOT NULL,
                department TEXT,
                status TEXT NOT NULL,
                response TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS transport_tickets (
                ticket_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                employee TEXT NOT NULL, issue TEXT NOT NULL, status TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY, employee TEXT NOT NULL,
                submitted_on TEXT NOT NULL, amount REAL NOT NULL, status TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS sales (
                sale_date TEXT NOT NULL, region TEXT NOT NULL, amount REAL NOT NULL
            )"""
        )
        if connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 0:
            connection.executemany(
                "INSERT INTO claims VALUES (?, ?, ?, ?, ?)",
                [
                    ("CLM-1001", "Asha", "2026-11-18", 4200, "Under review"),
                    ("CLM-1002", "Ravi", "2026-12-02", 1850, "Approved"),
                ],
            )
        if connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0:
            today = date.today()
            rows = []
            for months_ago in range(12):
                month = today.month - months_ago
                year = today.year
                while month <= 0:
                    month += 12
                    year -= 1
                rows.extend([
                    (date(year, month, 5).isoformat(), "North", 12000 + months_ago * 350),
                    (date(year, month, 18).isoformat(), "South", 9000 + months_ago * 250),
                ])
            connection.executemany("INSERT INTO sales VALUES (?, ?, ?)", rows)


def search_hr_guide(question: str) -> str:
    """Search the sample HR guide and return matching policy lines."""
    terms = {word.lower().strip(".,?!") for word in question.split() if len(word) > 3}
    lines = HR_GUIDE_PATH.read_text(encoding="utf-8").splitlines()
    matches = [line for line in lines if line.strip() and any(term in line.lower() for term in terms)]
    return "\n".join(matches[:5]) if matches else "No matching topic in the sample HR guide. Please contact HR."


def log_transport_issue(employee: str, issue: str) -> str:
    """Create an Admin ticket for a company transport issue."""
    ticket_id = f"TR-{uuid.uuid4().hex[:6].upper()}"
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            "INSERT INTO transport_tickets VALUES (?, ?, ?, ?, ?)",
            (ticket_id, datetime.now(timezone.utc).isoformat(timespec="seconds"), employee, issue, "Open"),
        )
    return f"Transport issue logged. Ticket {ticket_id}, status Open."


def get_claim_status(claim_id: str) -> str:
    """Look up a submitted expense claim by its claim ID."""
    with sqlite3.connect(DATABASE_PATH) as connection:
        row = connection.execute(
            "SELECT employee, submitted_on, amount, status FROM claims WHERE claim_id = ?",
            (claim_id.upper(),),
        ).fetchone()
    if not row:
        return f"Claim {claim_id} was not found. Ask the employee for the claim ID."
    return f"{claim_id.upper()}: {row[3]}; submitted {row[1]}; amount {row[2]:.2f}."


def sales_report() -> str:
    """Summarize sample sales for the last 12 months by region."""
    start = (date.today() - timedelta(days=365)).isoformat()
    with sqlite3.connect(DATABASE_PATH) as connection:
        rows = connection.execute(
            "SELECT region, COUNT(*), SUM(amount) FROM sales WHERE sale_date >= ? GROUP BY region ORDER BY region",
            (start,),
        ).fetchall()
    return "Last 12 months (sample data): " + "; ".join(
        f"{region}: {count} sales, total {total:,.0f}" for region, count, total in rows
    )


def save_ticket(request: str, department: str | None, response: str) -> str:
    ticket_id = f"HD-{uuid.uuid4().hex[:8].upper()}"
    status = "Open" if department else "Needs clarification"
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """INSERT INTO tickets
               (ticket_id, created_at, request, department, status, response)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                ticket_id,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                request,
                department,
                status,
                response,
            ),
        )
    return ticket_id


def build_team(model_client: OpenAIChatCompletionClient) -> Swarm:
    specialists = [
        AssistantAgent(
            name="it_agent",
            model_client=model_client,
            system_message=(
                "You are the IT Helpdesk specialist. Handle devices, software, accounts, "
                "network, access, and technical troubleshooting. Ask for only the missing "
                "details needed to help. Never claim you changed a password, granted access, "
                "or fixed a system unless a real tool confirms it. End your response with "
                "TICKET_COMPLETE."
            ),
        ),
        AssistantAgent(
            name="hr_agent",
            model_client=model_client,
            tools=[search_hr_guide],
            system_message=(
                "You are the HR specialist. Search the search_hr_guide tool before answering. "
                "Use only the sample guide results; do not invent company policy. Be discreet. "
                "End your response with TICKET_COMPLETE."
            ),
        ),
        AssistantAgent(
            name="admin_agent",
            model_client=model_client,
            tools=[log_transport_issue],
            system_message=(
                "You are the Admin specialist for company transport problems. Ask for the "
                "employee name and a short description if missing. Then call "
                "log_transport_issue and share the ticket ID. End with TICKET_COMPLETE."
            ),
        ),
        AssistantAgent(
            name="finance_agent",
            model_client=model_client,
            tools=[get_claim_status],
            system_message=(
                "You are the Finance specialist. For claim status, use get_claim_status. "
                "If the claim ID is missing, ask for it. Only report tool results. "
                "End with TICKET_COMPLETE."
            ),
        ),
        AssistantAgent(
            name="sales_agent",
            model_client=model_client,
            tools=[sales_report],
            system_message=(
                "You are the Sales specialist. For a sales report covering the past year, call "
                "sales_report and present its figures as sample data. Do not invent results. "
                "End with TICKET_COMPLETE."
            ),
        ),
    ]

    manager = AssistantAgent(
        name="helpdesk_manager",
        model_client=model_client,
        handoffs=list(DEPARTMENTS.keys()),
        system_message=(
            "You are the company helpdesk manager and triage agent. Read the employee's "
            "request, choose exactly one department specialist, and hand the request to them. "
            "IT handles devices/software/access/network; HR handles people/leave/benefits; "
            "Admin handles facilities, office services, company transport, shuttle/bus/cab "
            "delays, and transport problems; Finance handles expenses/invoices/claim status; "
            "Sales handles CRM/sales operations. If the request is genuinely ambiguous, ask "
            "one concise clarifying question instead of guessing. Do not answer a department "
            "question yourself."
        ),
    )

    return Swarm(
        [manager, *specialists],
        termination_condition=TextMentionTermination("TICKET_COMPLETE"),
        max_turns=4,
    )


async def main() -> None:
    load_dotenv()
    initialize_ticket_store()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key == "replace-with-your-key":
        raise SystemExit("Add your model API key to .env before starting the helpdesk.")

    model_client = OpenAIChatCompletionClient(
        model=os.getenv("OPENAI_MODEL", "gpt-4o"),
        api_key=api_key,
        parallel_tool_calls=False,
    )
    team = build_team(model_client)

    print("Company Global Helpdesk — type 'quit' to exit.")
    try:
        while True:
            request = input("\nEmployee: ").strip()
            if request.lower() in {"quit", "exit"}:
                break
            if not request:
                continue

            result = await team.run(task=request)
            assigned_agent = next(
                (
                    message.source
                    for message in result.messages
                    if getattr(message, "source", "") in DEPARTMENTS
                ),
                None,
            )
            department = DEPARTMENTS.get(assigned_agent) if assigned_agent else None
            specialist_reply = ""
            for message in result.messages:
                if getattr(message, "source", "") == "user":
                    continue
                content = getattr(message, "content", "")
                if isinstance(content, str) and content.strip():
                    clean_content = content.replace("TICKET_COMPLETE", "").strip()
                    print(f"\n{message.source}: {clean_content}")
                    if message.source == assigned_agent:
                        specialist_reply = clean_content

            ticket_id = save_ticket(request, department, specialist_reply)
            if department:
                print(f"\nTicket {ticket_id} | Assigned to: {department} | Status: Open")
            else:
                print(f"\nTicket {ticket_id} | Status: Needs clarification")
            # Each employee request is a new ticket; do not carry prior chat context forward.
            await team.reset()
    finally:
        await model_client.close()


if __name__ == "__main__":
    asyncio.run(main())
