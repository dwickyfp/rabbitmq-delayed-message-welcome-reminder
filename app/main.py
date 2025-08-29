from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from app.db import SessionLocal, init_db, User
from app import mq, config
from app.email_templates import confirmation_email, welcome_email, reminder_email
import secrets

app = FastAPI(title="Signup + Email Confirm")

@app.on_event("startup")
def on_startup():
    init_db()

class SignupReq(BaseModel):
    email: EmailStr
    name: str | None = None

class SignupRes(BaseModel):
    id: int
    email: EmailStr
    confirmed: bool

@app.post("/signup", response_model=SignupRes)
def signup(payload: SignupReq):
    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.email == payload.email).first()
        if user:
            # kalau sudah ada & belum confirmed, kita regen token dan kirim ulang
            if not user.confirmed:
                user.token = secrets.token_urlsafe(32)
                db.commit()
            else:
                raise HTTPException(status_code=400, detail="Email already confirmed.")
        else:
            user = User(email=str(payload.email), name=payload.name, token=secrets.token_urlsafe(32), confirmed=False)
            db.add(user)
            db.commit()
            db.refresh(user)

        # publish confirmation email (x-delay=0)
        subj, html, text = confirmation_email(user.email, user.token)
        sent = mq.publish_json({
            "type": "confirmation",
            "to": user.email,
            "subject": subj,
            "html": html,
            "text": text,
        }, delay_ms=0)
        if not sent:
            raise HTTPException(status_code=500, detail="Failed to queue confirmation email.")

        # schedule reminder in 5 minutes
        r_subj, r_html, r_text = reminder_email(user.email, user.token)
        mq.publish_json({
            "type": "reminder",
            "to": user.email,
            "subject": r_subj,
            "html": r_html,
            "text": r_text,
            "user_id": user.id,         # untuk cek status di worker
        }, delay_ms=config.REMINDER_DELAY_MS)

        return SignupRes(id=user.id, email=user.email, confirmed=user.confirmed)
    finally:
        db.close()

@app.get("/confirm")
def confirm(token: str):
    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.token == token).first()
        if not user:
            raise HTTPException(status_code=404, detail="Invalid token")
        if user.confirmed:
            return {"message": "Already confirmed."}

        user.confirmed = True
        from sqlalchemy import func
        import datetime
        user.confirmed_at = datetime.datetime.now(datetime.timezone.utc)
        db.commit()

        # send welcome email (immediate)
        subj, html, text = welcome_email(user.email, user.name)
        mq.publish_json({
            "type": "welcome",
            "to": user.email,
            "subject": subj,
            "html": html,
            "text": text,
            "user_id": user.id,
        }, delay_ms=0)

        return {"message": "Email confirmed. Welcome email sent."}
    finally:
        db.close()