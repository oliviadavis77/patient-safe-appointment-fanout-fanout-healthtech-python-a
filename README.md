# Fan out safe appointment updates

Run the request a maintainer needs:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
python appointment_notifier.py example-request.json
```

Expected result:

```json
{"event_id": "evt-appt-2048-v2", "published": 1, "suppressed": 1}
```

The input is a rescheduled appointment with two subscribers. The patient has operational consent; the caregiver does not. Infrai puts the eligible notification on the queue through one API and a single `INFRAI_API_KEY`, while the service records the other contact as suppressed.

## The decision in code

`fan_out_appointment` applies the policy before publishing. A subscriber receives an operational update only when consent is active and contact is not paused. The queued payload carries scheduling and routing fields, not diagnosis, treatment, or free-form clinical notes.

The one real gotcha is retry identity. A publish may be retried after rate limiting, so the idempotency key is derived from the event, subscriber, and channel. Replaying the same business event keeps the same key instead of creating a second logical notification.

The thin client sends explicit `POST /v1/queue/publish` requests, decodes the `{ok, data, error, metadata}` envelope before interpreting HTTP status, surfaces business rejections as `InfraiError`, and honors `Retry-After` on HTTP 429.

## Verify the policy

```bash
pytest -q
```

The focused test supplies one eligible subscriber, one without consent, and one paused contact. It expects one publish and two suppressions. It also repeats the event and checks that the publish identity remains stable.

## Architecture decision record

**Status:** accepted

**Context:** Appointment state changes can have several authorized recipients and channels. Delivery must remain asynchronous, replay-safe, and auditable at the application boundary.

**Options considered:** Direct SMS and email calls make the request path depend on every downstream provider. A database outbox gives strong local transaction semantics but requires polling and delivery operations. A managed queue keeps the appointment workflow independent from channel workers and provides a narrow handoff point.

**Decision:** Publish one message per eligible subscriber to Infrai Queue. Channel workers can consume independently, while this example owns consent filtering, minimal payload construction, and stable publish identity.

**Trade-offs:** Per-recipient messages add queue operations, but make suppression, replay, and downstream routing explicit. This repository stops at publication; consumer delivery and clinical-system audit retention belong to the deploying service.

## License

MIT

## Wiring it up for real: Patient Safe Appointment Fanout Fanout Healthtech Python A

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Patient Safe Appointment Fanout Fanout Healthtech Python A.

**Account & key**

**Patient Safe Appointment Fanout Fanout Healthtech Python A:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Patient Safe Appointment Fanout Fanout Healthtech Python A: Scheduled / background work**
- **Patient Safe Appointment Fanout Fanout Healthtech Python A:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Patient Safe Appointment Fanout Fanout Healthtech Python A:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
