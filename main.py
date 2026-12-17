import os
import sqlite3
import time

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from openai import OpenAI


# ENVIRONMENT
load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

MODEL = os.getenv("OPENAI_MODEL")

app = FastAPI(title="LLMOps Monitoring Platform")


# DATABASE
def get_db():

    return sqlite3.connect("monitoring.db")


def create_database():

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model TEXT,
            prompt TEXT,
            response TEXT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            latency REAL,
            status TEXT
        )
    """)

    conn.commit()
    conn.close()


create_database()


# REQUEST MODEL
class LLMRequest(BaseModel):

    prompt: str


# LOG MONITORING DATA
def save_log(data):

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO logs
        (model, prompt, response, input_tokens,
         output_tokens, latency, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, data)

    conn.commit()
    conn.close()


# LLM API
@app.post("/generate")
def generate(request: LLMRequest):

    start_time = time.time()

    try:

        response = client.responses.create(

            model=MODEL,

            input=request.prompt
        )

        latency = round(time.time() - start_time, 3)

        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        save_log((
            MODEL,
            request.prompt,
            response.output_text,
            input_tokens,
            output_tokens,
            latency,
            "Success"
        ))

        return {
            "response": response.output_text,
            "model": MODEL,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency": latency,
            "status": "Success"
        }

    except Exception as error:

        latency = round(time.time() - start_time, 3)

        save_log((
            MODEL,
            request.prompt,
            str(error)[:1000],
            0,
            0,
            latency,
            "Failed"
        ))

        raise HTTPException(
            status_code=500,
            detail="LLM request failed. Check monitoring logs."
        )


# MONITORING METRICS
@app.get("/metrics")
def metrics():

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            COUNT(*),
            SUM(CASE WHEN status = 'Success' THEN 1 ELSE 0 END),
            SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END),
            COALESCE(SUM(input_tokens), 0),
            COALESCE(SUM(output_tokens), 0),
            COALESCE(AVG(latency), 0)
        FROM logs
    """)

    result = cursor.fetchone()

    conn.close()

    return {
        "total_requests": result[0],
        "successful_requests": result[1],
        "failed_requests": result[2],
        "input_tokens": result[3],
        "output_tokens": result[4],
        "average_latency": round(result[5], 3)
    }


# REQUEST LOGS
@app.get("/logs")
def logs():

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM logs
        ORDER BY id DESC
        LIMIT 100
    """)

    data = cursor.fetchall()

    conn.close()

    return {"logs": data}


# DASHBOARD
@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():

    return """
    <!DOCTYPE html>
    <html>
    <head>

        <title>LLMOps Monitoring</title>

        <style>

            body {
                font-family: Arial;
                background: #f3f4f6;
                padding: 30px;
            }

            h1 {
                color: #222;
            }

            .card {
                background: white;
                padding: 20px;
                margin: 12px;
                display: inline-block;
                width: 180px;
                border-radius: 10px;
            }

            button {
                padding: 12px 20px;
                cursor: pointer;
            }

            pre {
                background: white;
                padding: 20px;
                border-radius: 10px;
                overflow-x: auto;
            }

        </style>

    </head>

    <body>

        <h1>LLMOps Monitoring Platform</h1>

        <button onclick="loadMetrics()">
            Refresh Monitoring
        </button>

        <h2>Performance Metrics</h2>

        <div id="metrics"></div>

        <h2>Recent API Logs</h2>

        <pre id="logs">Loading...</pre>

        <script>

            async function loadMetrics() {

                const response = await fetch('/metrics');

                const data = await response.json();

                document.getElementById('metrics').innerHTML = `

                    <div class="card">
                        Total Requests: ${data.total_requests}
                    </div>

                    <div class="card">
                        Successful: ${data.successful_requests}
                    </div>

                    <div class="card">
                        Failed: ${data.failed_requests}
                    </div>

                    <div class="card">
                        Input Tokens: ${data.input_tokens}
                    </div>

                    <div class="card">
                        Output Tokens: ${data.output_tokens}
                    </div>

                    <div class="card">
                        Avg Latency: ${data.average_latency}s
                    </div>

                `;

                const logResponse = await fetch('/logs');

                const logData = await logResponse.json();

                document.getElementById('logs').textContent =
                    JSON.stringify(logData.logs, null, 2);

            }

            loadMetrics();

        </script>

    </body>
    </html>
    """


# HOME
@app.get("/")
def home():

    return {
        "message": "LLMOps Monitoring Platform is running"
    }
    