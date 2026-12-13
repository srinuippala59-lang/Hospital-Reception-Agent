import json
from typing import TypedDict, Optional, List, Dict, Any

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.graph import StateGraph, END
from dotenv import load_dotenv

from database import find_available_slots, create_appointment, list_doctors, get_doctor
from email_service import send_booking_email

load_dotenv()

class ReceptionState(TypedDict, total=False):
    user_text: str
    history: List[Dict[str, str]]
    intent: str
    specialty: str
    doctor_name: str
    appointment_date: str
    appointment_time: str
    patient_name: str
    patient_email: str
    confirmed: bool
    doctor_id: int
    available_slots: List[Dict[str, Any]]
    booking_id: int
    response: str
    email_status: str
    email_sent: bool
    # Resolved slot fields (set by check_availability)
    selected_doctor: str
    selected_specialty: str
    # Error/info fields
    availability_error: Optional[str]
    booking_error: Optional[str]
    inquiry: Optional[str]

llm = ChatGroq(
    model="openai/gpt-oss-20b",
    temperature=0,
)

def understand_request(state: ReceptionState):
    previous = {
        key: state.get(key)
        for key in [
            "intent", "specialty", "doctor_name", "appointment_date",
            "appointment_time", "patient_name", "patient_email", "confirmed"
        ]
        if state.get(key) is not None
    }

    system_prompt = """
You are the information extraction component for a hospital receptionist.
Read the latest patient message and the existing conversation data.
Return ONLY valid JSON with these keys:
intent, specialty, doctor_name, appointment_date, appointment_time,
patient_name, patient_email, confirmed, inquiry.
Rules:
- intent must be "booking", "inquiry", or "other".
- Keep existing values unless the patient corrects them.
- Convert clear dates to YYYY-MM-DD. If the year is not stated, use the current year.
- Convert times to 24-hour HH:MM when clear.
- confirmed is true only when the patient clearly agrees to book after seeing the booking details.
- Never assume a missing name, email, date, or time.
- inquiry should be a short answer topic such as doctor list, specialties, or hospital information.
- Return null for unknown values.
"""
    prompt = f"""Existing data: {json.dumps(previous)}
Latest patient message: {state.get('user_text', '')}
Today's date: {__import__('datetime').date.today().isoformat()}
Return JSON only."""
    try:
        result = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=prompt)])
        raw = result.content
        if isinstance(raw, list):
            raw = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in raw)
        raw = str(raw).strip().replace("```json", "").replace("```", "")
        extracted = json.loads(raw)
    except Exception:
        extracted = {}

    updated = dict(state)
    for key in [
        "intent", "specialty", "doctor_name", "appointment_date",
        "appointment_time", "patient_name", "patient_email", "confirmed"
    ]:
        value = extracted.get(key)
        if value is not None:
            updated[key] = value

    if updated.get("confirmed") is not True and extracted.get("confirmed") is False:
        updated["confirmed"] = False

    updated["inquiry"] = extracted.get("inquiry")
    return updated

def route_after_understanding(state: ReceptionState):
    if state.get("intent") == "inquiry":
        return "respond"
    if state.get("intent") != "booking":
        return "respond"
    if not state.get("specialty") or not state.get("appointment_date"):
        return "respond"
    return "availability"

def check_availability(state: ReceptionState):
    slots, error = find_available_slots(state["specialty"], state["appointment_date"])
    updated = dict(state)
    updated["available_slots"] = slots
    updated["availability_error"] = error

    # Resolve the chosen slot here so the state update is persisted.
    # (Conditional edge routers cannot mutate state, only return route names.)
    chosen = None
    if state.get("doctor_name") and state.get("appointment_time"):
        for slot in slots:
            if (state["doctor_name"].lower() in slot["doctor_name"].lower()
                    and state["appointment_time"] == slot["time"]):
                chosen = slot
                break
    elif state.get("appointment_time"):
        for slot in slots:
            if state["appointment_time"] == slot["time"]:
                chosen = slot
                break

    if chosen:
        updated["doctor_id"] = chosen["doctor_id"]
        updated["selected_doctor"] = chosen["doctor_name"]
        updated["selected_specialty"] = chosen["specialty"]

    return updated

def route_after_availability(state: ReceptionState):
    """Pure router — reads already-resolved state, never mutates it."""
    slots = state.get("available_slots", [])
    if not slots:
        return "respond"
    # If a slot was already resolved in check_availability, check booking readiness.
    if state.get("selected_doctor"):
        return "book" if (
            state.get("confirmed") is True
            and state.get("patient_name")
            and state.get("patient_email")
        ) else "respond"
    return "respond"

def book_appointment(state: ReceptionState):
    # Re-check availability immediately before insert; SQLite UNIQUE constraint
    # protects against two callers booking the same doctor/time concurrently.
    slots, error = find_available_slots(state["specialty"], state["appointment_date"])
    chosen = None
    for slot in slots:
        if slot["doctor_id"] == state.get("doctor_id") and slot["time"] == state.get("appointment_time"):
            chosen = slot
            break
    if not chosen:
        return {**state, "booking_error": "That slot is no longer available. Please choose another time."}

    booking_id, error = create_appointment(
        state["patient_name"], state["patient_email"], state["doctor_id"],
        state["appointment_date"], state["appointment_time"]
    )
    if error:
        return {**state, "booking_error": error}
    return {**state, "booking_id": booking_id, "selected_doctor": chosen["doctor_name"],
            "selected_specialty": chosen["specialty"]}

def send_email(state: ReceptionState):
    ok, message = send_booking_email(
        state["patient_email"], state["patient_name"], state["selected_doctor"],
        state["selected_specialty"], state["appointment_date"],
        state["appointment_time"], state["booking_id"]
    )
    return {**state, "email_sent": ok, "email_status": message}

def respond(state: ReceptionState):
    if state.get("booking_id"):
        email_line = state.get("email_status", "Email confirmation will be sent.")
        response = (
            f"Your appointment is booked successfully. Your booking ID is {state['booking_id']}. "
            f"You are booked with {state['selected_doctor']} in {state['selected_specialty']} "
            f"on {state['appointment_date']} at {state['appointment_time']}. {email_line}"
        )
    elif state.get("booking_error"):
        response = state["booking_error"]
    elif state.get("intent") == "inquiry":
        doctors = list_doctors()
        response = "Our available specialists are: " + "; ".join(
            f"{d['name']} – {d['specialty']}" for d in doctors
        ) + ". Which specialty would you like to consult?"
    elif state.get("intent") != "booking":
        response = "Hello! Welcome to ABC Hospital. I can help you find a doctor or book an appointment. How may I help you?"
    elif not state.get("specialty"):
        response = "Which specialty would you like to consult, such as Cardiology, General Medicine, or Pediatrics?"
    elif not state.get("appointment_date"):
        response = "What date would you prefer? Please say the date, for example, 2026-11-05."
    elif state.get("availability_error"):
        response = state["availability_error"]
    elif not state.get("available_slots"):
        response = f"I'm sorry, there are no available appointments for {state['specialty']} on {state['appointment_date']}. Would you like to try another date?"
    else:
        slots = state["available_slots"]
        matching = slots
        if state.get("doctor_name"):
            matching = [s for s in matching if state["doctor_name"].lower() in s["doctor_name"].lower()]
        if state.get("appointment_time"):
            matching = [s for s in matching if s["time"] == state["appointment_time"]]
        if not matching:
            options = ", ".join(f"{s['doctor_name']} at {s['time']}" for s in slots[:6])
            response = f"That exact choice is not available. Available options include: {options}. Which would you prefer?"
        elif not state.get("appointment_time") or not state.get("doctor_name"):
            options = ", ".join(f"{s['doctor_name']} at {s['time']}" for s in matching[:6])
            response = f"Here are available options for {state['appointment_date']}: {options}. Which doctor and time would you prefer?"
        elif not state.get("patient_name"):
            response = f"{state.get('selected_doctor', state.get('doctor_name'))} is available at {state['appointment_time']}. May I have your full name?"
        elif not state.get("patient_email"):
            response = "Thank you. What is your email address for the booking confirmation?"
        elif state.get("confirmed") is not True:
            response = (
                f"Please confirm: {state.get('selected_doctor', state.get('doctor_name'))}, "
                f"{state['specialty']}, {state['appointment_date']} at {state['appointment_time']}, "
                f"for {state['patient_name']}. Shall I book it?"
            )
        else:
            response = "I have the details. Please confirm the doctor and time once more."
    return {**state, "response": response}

def build_agent():
    graph = StateGraph(ReceptionState)
    graph.add_node("understand", understand_request)
    graph.add_node("availability", check_availability)
    graph.add_node("book", book_appointment)
    graph.add_node("email", send_email)
    graph.add_node("respond", respond)

    graph.set_entry_point("understand")
    graph.add_conditional_edges("understand", route_after_understanding,
                                {"availability": "availability", "respond": "respond"})
    graph.add_conditional_edges("availability", route_after_availability,
                                {"book": "book", "respond": "respond"})
    graph.add_edge("book", "email")
    graph.add_edge("email", "respond")
    graph.add_edge("respond", END)
    return graph.compile()

agent = build_agent()

def chat_turn(user_text, session_state):
    state = dict(session_state or {})
    state["user_text"] = user_text
    result = agent.invoke(state)
    result.pop("user_text", None)
    result.pop("inquiry", None)
    return result
