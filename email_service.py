import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()

def send_booking_email(patient_email, patient_name, doctor_name, specialty, appointment_date, appointment_time, booking_id):
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM") or username

    if not all([host, username, password, sender]):
        return False, "Email settings are missing. Configure SMTP values in .env."

    message = EmailMessage()
    message["Subject"] = f"Hospital appointment confirmation #{booking_id}"
    message["From"] = sender
    message["To"] = patient_email
    message.set_content(
        f"""Hello {patient_name},

Your appointment has been booked successfully.

Booking ID: {booking_id}
Doctor: {doctor_name}
Specialty: {specialty}
Date: {appointment_date}
Time: {appointment_time}

Please arrive a little early and bring any relevant medical records.

Regards,
ABC Hospital Reception
"""
    )

    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls()
            server.login(username, password)
            server.send_message(message)
        return True, "Confirmation email sent."
    except Exception as exc:
        return False, f"Appointment is booked, but email could not be sent: {exc}"
