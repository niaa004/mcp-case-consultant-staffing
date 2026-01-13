from fastapi import FastAPI

app = FastAPI(title="konsulent-api")

KONSULENTER = [
    {"id": 1, "navn": "Anna K.", "ferdigheter": ["python", "sql", "azure"], "belastning_prosent": 40},
    {"id": 2, "navn": "Leo T.",  "ferdigheter": ["python", "fastapi"], "belastning_prosent": 20},
    {"id": 3, "navn": "Mina S.", "ferdigheter": ["react", "typescript"], "belastning_prosent": 70},
    {"id": 4, "navn": "Ola N.",  "ferdigheter": ["dotnet", "c#", "azure"], "belastning_prosent": 55},
]

@app.get("/konsulenter")
def get_konsulenter():
    return KONSULENTER

@app.get("/health")
def health():
    return {"status": "ok"}