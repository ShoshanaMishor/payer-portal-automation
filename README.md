# 🤖 Payer Portal Automation Framework

An advanced end-to-end automation system designed to handle workflows across medical Payer Portals. Built with a focus on **Scalability**, **Resilience**, and **Self-Healing** capabilities.



## 🌟 Key Features

* **Multi-Layout Support (Factory Pattern):** The system automatically detects whether a portal uses Layout A or Layout B and instantiates the appropriate Page Objects at runtime.
* **Autonomous Selector Discovery (Self-Healing):** A smart AI-driven mechanism that discovers broken or changed selectors in the DOM to prevent process crashes.
* **Metadata-Driven Execution:** All credentials, URLs, and rate-limiting delays are dynamically loaded from `payer_targets.csv`.
* **API-First Approach:** Features are exposed via FastAPI, enabling remote execution of EOB retrieval and Appeal submissions.
* **Artifact Management:** Automatic saving of downloaded PDFs, failure screenshots, and detailed execution logs.

## 🏗️ System Architecture

The system is built with a clean Separation of Concerns (SoC):

1.  **Agent Layer:** Core logic and operational instructions defined in Markdown files under `.github/agents/`.
2.  **Skill Layer (POM):** Implementation of portal pages as Page Objects under `.github/skills/pages/`.
3.  **API Layer:** FastAPI engine managing requests and business logic in `main.py`.



## 📁 Project Structure

```text
├── .github/
│   ├── agents/           # Agent definitions and core logic
│   ├── prompts/          # Prompts for Selector Discovery (Self-Healing)
│   └── skills/           # Browser skills and Page Objects (POM)
├── artifacts/            # Execution results (PDFs, Screenshots)
├── main.py               # API Endpoints (FastAPI)
├── payer_targets.csv     # Metadata/Portal Database
└── README.md             # Project documentation
```

## 🚀 Getting Started

### 1. Environment Setup
Ensure you have Python 3.10+ installed, then run:
```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Run the Server
```bash
uvicorn main:app --reload
```

### 3. Sample API Request (EOB Retrieval)
```bash
curl -X POST http://localhost:8000/api/payer/eobs \
-H "Content-Type: application/json" \
-d '{
  "payerId": "PAYER_001",
  "taxId": "12-3456789",
  "dateFrom": "2025-11-01",
  "dateTo": "2026-01-31",
  "download": true
}'
```

## 🛡️ Self-Healing Mechanism
The framework includes a "Discovery Protocol." If an element is not found (e.g., a search button ID changed), the agent triggers the `selector_discovery.md` prompt. It scans the DOM, identifies the element based on textual context or ARIA roles, and suggests a code update without interrupting the workflow.



---

### Candidate Notes
* **Asynchronous Playwright:** Used for optimal performance and non-blocking I/O.
* **Clean Code:** Adheres to Python PEP 8 style guidelines.
* **Scalability:** New portals can be added simply by adding a row to the CSV and creating a corresponding Page Object if a new layout is introduced.