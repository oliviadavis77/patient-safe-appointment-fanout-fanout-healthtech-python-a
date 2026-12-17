from datetime import datetime
from typing import Any, Mapping

from appointment_notifier import AppointmentNotification, Subscriber, fan_out_appointment


class RecordingQueue:
    def __init__(self) -> None:
        self.calls: list[tuple[Mapping[str, Any], str]] = []

    def publish(self, payload: Mapping[str, Any], idempotency_key: str) -> Mapping[str, Any]:
        self.calls.append((payload, idempotency_key))
        return {"accepted": True}


def test_fanout_suppresses_unconsented_and_paused_contacts() -> None:
    request = AppointmentNotification(
        event_id="evt-44",
        appointment_id="appt-9",
        patient_id="patient-3",
        state="rescheduled",
        starts_at=datetime.fromisoformat("2026-09-18T09:30:00+08:00"),
        clinic_name="Harbor Cardiology",
        subscribers=(
            Subscriber("patient", "sms", "+15550102030", True),
            Subscriber("caregiver", "email", "caregiver@example.com", False),
            Subscriber("old-device", "push", "device-19", True, contact_paused=True),
        ),
    )
    queue = RecordingQueue()

    first = fan_out_appointment(request, queue)  # type: ignore[arg-type]
    second = fan_out_appointment(request, queue)  # type: ignore[arg-type]

    assert (first.published, first.suppressed) == (1, 2)
    assert (second.published, second.suppressed) == (1, 2)
    assert queue.calls[0][0]["recipient"]["subscriber_id"] == "patient"
    assert queue.calls[0][0]["state"] == "rescheduled"
    assert queue.calls[0][1] == queue.calls[1][1]
