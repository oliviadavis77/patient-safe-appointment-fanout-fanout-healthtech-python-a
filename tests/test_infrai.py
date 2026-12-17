from infrai import QueueClient


def test_publish_includes_required_queue_and_payload():
    class Response:
        status_code = 200

        def json(self):
            return {"ok": True, "data": {"accepted": True}}

    class Session:
        def request(self, **kwargs):
            self.request_args = kwargs
            return Response()

    session = Session()
    client = QueueClient(api_key="test-key", session=session, queue="appointments")
    assert client.publish({"event_id": "evt-1"}, "stable-key") == {"accepted": True}
    assert session.request_args["json"] == {
        "queue": "appointments",
        "payload": {"event_id": "evt-1"},
    }
    assert session.request_args["url"] == "https://api.infrai.cc/v1/queue/publish"
