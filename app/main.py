from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.database import engine, SessionLocal
from app.models import Event
from app.services import generate_embedding, simple_risk_analysis


# ------------------------------------------------
# FastAPI App
# ------------------------------------------------
app = FastAPI(title="AI Event Intelligence Engine")


# ------------------------------------------------
# DB Dependency
# ------------------------------------------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ------------------------------------------------
# Root Endpoint
# ------------------------------------------------
@app.get("/")
def root():
    return {"status": "AI Event Intelligence Engine Running"}


# ------------------------------------------------
# Database Connection Test
# ------------------------------------------------
@app.get("/db-test")
def db_test():
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1"))
            return {
                "status": "Connected to Supabase",
                "result": [row[0] for row in result]
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ------------------------------------------------
# Create Event
# ------------------------------------------------
@app.post("/events")
def create_event(description: str, db: Session = Depends(get_db)):
    try:
        embedding = generate_embedding(description)
        risk = simple_risk_analysis(description)

        new_event = Event(
            description=description,
            risk_level=risk,
            embedding=embedding
        )

        db.add(new_event)
        db.commit()
        db.refresh(new_event)

        return {
            "id": new_event.id,
            "description": new_event.description,
            "risk_level": new_event.risk_level
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# ------------------------------------------------
# Vector Similarity Search
# ------------------------------------------------
@app.post("/search")
def search_similar(description: str, db: Session = Depends(get_db)):
    try:
        query_embedding = generate_embedding(description)

        sql = text("""
            SELECT id, description, risk_level,
                   embedding <-> (:embedding)::vector AS distance
            FROM events
            ORDER BY embedding <-> (:embedding)::vector
            LIMIT 5
        """)

        results = db.execute(
            sql,
            {"embedding": query_embedding}
        ).fetchall()

        return [
            {
                "id": row.id,
                "description": row.description,
                "risk_level": row.risk_level,
                "distance": float(row.distance)
            }
            for row in results
        ]

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ------------------------------------------------
# RAG-Style Analyze Endpoint
# ------------------------------------------------
@app.post("/analyze")
def analyze_event(description: str, db: Session = Depends(get_db)):
    try:
        # Step 1: Generate embedding
        query_embedding = generate_embedding(description)

        # Step 2: Retrieve similar events
        sql = text("""
            SELECT id, description, risk_level,
                   embedding <-> (:embedding)::vector AS distance
            FROM events
            ORDER BY embedding <-> (:embedding)::vector
            LIMIT 3
        """)

        results = db.execute(
            sql,
            {"embedding": query_embedding}
        ).fetchall()

        similar_events = [
            {
                "id": row.id,
                "description": row.description,
                "risk_level": row.risk_level,
                "distance": float(row.distance)
            }
            for row in results
        ]

        if not similar_events:
            return {
                "input_event": description,
                "risk_assessment": {
                    "risk_level": "LOW",
                    "confidence_score": 0.0,
                    "explanation": "No historical events available for comparison.",
                    "similar_events_considered": 0,
                    "average_distance": None
                }
            }

        # ------------------------------
        # Context Metrics
        # ------------------------------
        high_risk_count = sum(
            1 for e in similar_events if e["risk_level"] == "high"
        )

        medium_risk_count = sum(
            1 for e in similar_events if e["risk_level"] == "medium"
        )

        avg_distance = sum(
            e["distance"] for e in similar_events
        ) / len(similar_events)

        # ------------------------------
        # Risk Decision Logic
        # ------------------------------
        if high_risk_count >= 2:
            risk_level = "HIGH"
        elif high_risk_count == 1 and avg_distance < 16:
            risk_level = "MEDIUM-HIGH"
        elif medium_risk_count >= 2:
            risk_level = "MEDIUM"
        elif avg_distance < 15:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        # ------------------------------
        # Confidence Scoring (0 - 1)
        # ------------------------------
        # Lower distance = stronger similarity
        # More high-risk matches = stronger confidence

        similarity_factor = max(0, min(1, 20 - avg_distance) / 20)
        risk_factor = min(1, high_risk_count / 3 + medium_risk_count / 6)

        confidence_score = round((similarity_factor + risk_factor) / 2, 2)

        # ------------------------------
        # Explanation
        # ------------------------------
        explanation = (
            f"Based on {len(similar_events)} similar historical events, "
            f"with {high_risk_count} high-risk and {medium_risk_count} medium-risk matches. "
            f"Average similarity distance: {round(avg_distance, 2)}."
        )

        return {
            "input_event": description,
            "risk_assessment": {
                "risk_level": risk_level,
                "confidence_score": confidence_score,
                "explanation": explanation,
                "similar_events_considered": len(similar_events),
                "average_distance": round(avg_distance, 2)
            },
            "retrieved_context": similar_events
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
