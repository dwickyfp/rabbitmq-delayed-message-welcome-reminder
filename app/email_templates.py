from app.config import API_BASE_URL

def confirmation_email(to_email: str, token: str):
    subject = "Confirm your email"
    confirm_link = f"{API_BASE_URL}/confirm?token={token}"
    html = f"""
    <h2>Confirm your email</h2>
    <p>Click the link below to confirm your email:</p>
    <p><a href="{confirm_link}">Confirm Email</a></p>
    <p>If you didn't sign up, please ignore this email.</p>
    """
    text = f"Confirm your email: {confirm_link}"
    return subject, html, text

def reminder_email(to_email: str, token: str):
    subject = "Reminder: Please confirm your email"
    link = f"{API_BASE_URL}/confirm?token={token}"
    html = f"""
    <h2>Reminder: confirm your email</h2>
    <p>You haven't confirmed your email yet. Please confirm:</p>
    <p><a href="{link}">Confirm Email</a></p>
    """
    text = f"Reminder to confirm your email: {link}"
    return subject, html, text

def welcome_email(to_email: str, name: str | None):
    subject = "Welcome!"
    html = f"""
    <h2>Welcome{f", {name}" if name else ""} 🎉</h2>
    <p>Your email has been confirmed. Enjoy!</p>
    """
    text = f"Welcome{f', {name}' if name else ''}! Your email has been confirmed."
    return subject, html, text