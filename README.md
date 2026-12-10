# Company Global Helpdesk

## Assignment overview

This project is a simple employee helpdesk built with Python and Microsoft AutoGen AgentChat. An employee enters a question in the command line. A manager agent routes it to the most relevant department specialist, and the specialist responds using its instructions and, where available, a small tool or sample data source.

The system contains six agents:

1. **Helpdesk Manager** — triages each request and hands it to one specialist.
2. **IT Helpdesk Agent** — handles common IT support questions.
3. **HR Agent** — searches a sample HR guide and answers from its contents.
4. **Admin Agent** — logs company transport and shuttle issues.
5. **Finance Agent** — looks up the status of a submitted claim.
6. **Sales Agent** — summarizes sample sales for the trailing 12 months.

## Architecture

```mermaid
flowchart TD
    E[Employee in command line] --> M[Helpdesk Manager]
    M --> IT[IT Helpdesk Agent]
    M --> HR[HR Agent]
    M --> AD[Admin Agent]
    M --> FI[Finance Agent]
    M --> SA[Sales Agent]
    HR -->|keyword search| DOC[hr_guide.md]
    AD -->|create transport ticket| DB[(SQLite tickets.db)]
    FI -->|claim lookup| DB
    SA -->|sales summary| DB
    IT --> R[Specialist response]
    HR --> R
    AD --> R
    FI --> R
    SA --> R
    R -->|save request, department, response| DB
    R --> E
```

AutoGen's `Swarm` team uses agent handoffs. The application resets the team after each request so the next ticket starts with a fresh conversation. SQLite stores general helpdesk tickets, transport issues, sample claims, and sample sales records.

## Department workflows

| Department | Example request | What happens |
|---|---|---|
| HR | `How do I request planned leave?` | Searches `hr_guide.md` and summarizes matching policy text. |
| Admin | `I'm Alex. The shuttle was late today. Please log a transport issue.` | Creates an open transport ticket and returns its ID. |
| Finance | `What is the status of claim CLM-1001?` | Looks up the sample claim and returns its status. |
| Sales | `Show me the sales report for the last year.` | Summarizes fictional sales totals by region for the trailing 12 months. |
| IT Helpdesk | `I cannot connect to the office Wi-Fi.` | Routes the issue to the IT specialist for troubleshooting. |

## Requirements

- Python 3.10 or newer
- An OpenAI API key
- Internet access for installing packages and calling the model API

## Setup in VS Code with Command Prompt

Open this folder in VS Code. Select **Terminal → New Terminal** and choose **Command Prompt** if needed. Then run:

```cmd
py -m venv .venv
.venv\Scripts\activate.bat
py -m pip install -r requirements.txt
copy .env.example .env
code .env
```

In `.env`, replace `replace-with-your-key` with your API key. Save the file, then run:

```cmd
py main.py
```

Type `quit` to end the session.

## Sample data and files

- `hr_guide.md` — fictional sample HR guidance for leave, onboarding, benefits, and payroll questions.
- `tickets.db` — created automatically when the app starts.
- Sample claims: `CLM-1001` (Under review) and `CLM-1002` (Approved).
- Sample sales records are generated for the current trailing year when the database is first created.

The HR guide, claims, and sales figures are demo data. They are not company policy or live business records. Replace them with approved and authorized sources before real use.

## Project files

- `main.py` — agents, routing, department tools, SQLite setup, and command-line loop.
- `requirements.txt` — Python dependencies.
- `.env.example` — configuration template. Keep your real `.env` and API key private.
- `.gitignore` — excludes `.env`, the virtual environment, caches, and local database from version control.
- `hr_guide.md` — sample HR knowledge document.

## Limitations

This is an assignment prototype. It does not connect to a company ticketing platform, authenticate employees, or use live HR, finance, or sales systems. HR search uses simple keyword matching. The department manager uses an AI model, so review routing and responses during the demo.
