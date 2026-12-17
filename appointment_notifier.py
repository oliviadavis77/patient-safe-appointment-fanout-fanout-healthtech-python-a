"""Fan out patient-safe appointment notifications to an Infrai queue."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

from infrai import QueueClient


AppointmentState = Literal["scheduled", "rescheduled", "cancelled"]


@dataclass(frozen=True)
class Subscriber:
    subscriber_id: str
    channel: Literal["sms", "email", "push"]
    destination: str
    operational_consent: bool
    contact_paused: bool = False


@dataclass(frozen=True)
class AppointmentNotification:
    event_id: str
    appointment_id: str
    patient_id: str
    state: AppointmentState
    starts_at: datetime
    clinic_name: str
    subscribers: tuple[Subscriber, ...]

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "AppointmentNotification":
        starts_at = datetime.fromisoformat(str(raw["starts_at"]).replace("Z", "+00:00"))
        if starts_at.tzinfo is None:
            raise ValueError("starts_at must include a timezone")
        state = str(raw["state"])
        if state not in {"scheduled", "rescheduled", "cancelled"}:
            raise ValueError("state must be scheduled, rescheduled, or cancelled")
        subscribers = tuple(Subscriber(**item) for item in raw["subscribers"])
        return cls(
            event_id=str(raw["event_id"]),
            appointment_id=str(raw["appointment_id"]),
            patient_id=str(raw["patient_id"]),
            state=state,  # type: ignore[arg-type]
            starts_at=starts_at,
            clinic_name=str(raw["clinic_name"]),
            subscribers=subscribers,
        )


@dataclass(frozen=True)
class FanoutResult:
    event_id: str
    published: int
    suppressed: int


def fan_out_appointment(
    request: AppointmentNotification,
    queue: QueueClient,
) -> FanoutResult:
    """Publish only consented, active contacts; exclude clinical detail."""
    published = 0
    suppressed = 0
    occurred_at = datetime.now(timezone.utc).isoformat()

    for subscriber in request.subscribers:
        if not subscriber.operational_consent or subscriber.contact_paused:
            suppressed += 1
            continue

        payload = {
            "event_id": request.event_id,
            "event_type": "appointment.status_changed",
            "appointment_id": request.appointment_id,
            "patient_id": request.patient_id,
            "state": request.state,
            "starts_at": request.starts_at.isoformat(),
            "clinic_name": request.clinic_name,
            "recipient": {
                "subscriber_id": subscriber.subscriber_id,
                "channel": subscriber.channel,
                "destination": subscriber.destination,
            },
            "occurred_at": occurred_at,
        }
        stable_key = hashlib.sha256(
            f"{request.event_id}:{subscriber.subscriber_id}:{subscriber.channel}".encode()
        ).hexdigest()
        queue.publish(payload=payload, idempotency_key=stable_key)
        published += 1

    return FanoutResult(request.event_id, published, suppressed)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish an appointment notification fanout")
    parser.add_argument("request", type=Path, help="path to the notification JSON request")
    args = parser.parse_args(argv)
    request = AppointmentNotification.from_dict(json.loads(args.request.read_text()))
    result = fan_out_appointment(request, QueueClient())
    print(json.dumps(result.__dict__, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
