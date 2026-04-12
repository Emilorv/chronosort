from chronosort.events import Event, EventBus, Events


def test_subscribe_and_publish():
    bus = EventBus()
    received = []
    bus.subscribe("foo", lambda e: received.append(e.payload))
    bus.publish("foo", x=1, y=2)
    assert received == [{"x": 1, "y": 2}]


def test_publish_with_no_subscribers_is_silent():
    bus = EventBus()
    bus.publish("nothing_listens", a=1)  # should not raise


def test_multiple_subscribers_receive_event():
    bus = EventBus()
    counts = []
    bus.subscribe("tick", lambda e: counts.append("a"))
    bus.subscribe("tick", lambda e: counts.append("b"))
    bus.publish("tick")
    assert counts == ["a", "b"]


def test_subscribe_all_wildcard():
    bus = EventBus()
    seen = []
    bus.subscribe_all(lambda e: seen.append(e.name))
    bus.publish("one")
    bus.publish("two")
    assert seen == ["one", "two"]


def test_event_name_filter():
    bus = EventBus()
    hits_foo = []
    hits_bar = []
    bus.subscribe("foo", lambda e: hits_foo.append(e))
    bus.subscribe("bar", lambda e: hits_bar.append(e))
    bus.publish("foo")
    assert len(hits_foo) == 1 and len(hits_bar) == 0


def test_events_canonical_names():
    # Smoke test: names exist and are strings
    for name in (Events.SCAN_START, Events.SCAN_DONE, Events.FILE_EXAMINED,
                 Events.DATE_EXTRACTED, Events.OPERATION_PLANNED,
                 Events.OPERATION_DONE, Events.OPERATION_FAILED, Events.RUN_DONE):
        assert isinstance(name, str)


def test_event_dataclass():
    e = Event(name="x", payload={"key": "value"})
    assert e.name == "x"
    assert e.payload["key"] == "value"
