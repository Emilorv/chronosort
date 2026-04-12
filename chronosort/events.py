from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class Event:
    name: str
    payload: dict[str, Any]


class EventBus:
    def __init__(self):
        self._subscribers: dict[str, list[Callable[[Event], None]]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Callable[[Event], None]) -> None:
        self._subscribers[event_name].append(handler)

    def subscribe_all(self, handler: Callable[[Event], None]) -> None:
        self._subscribers["*"].append(handler)

    def publish(self, name: str, **payload: Any) -> None:
        event = Event(name=name, payload=payload)
        for handler in self._subscribers.get(name, ()):
            handler(event)
        for handler in self._subscribers.get("*", ()):
            handler(event)


# Noms d'événements canoniques
class Events:
    SCAN_START = "scan.start"
    SCAN_DONE = "scan.done"
    FILE_EXAMINED = "file.examined"
    DATE_EXTRACTED = "date.extracted"
    OPERATION_PLANNED = "operation.planned"
    OPERATION_DONE = "operation.done"
    OPERATION_FAILED = "operation.failed"
    RUN_DONE = "run.done"

    # Événements de phase (pour ProgressReporter + PerformanceReporter)
    SCAN_PHASE_STARTED = "phase.scan.started"
    SCAN_PHASE_DONE = "phase.scan.done"
    SIDECAR_FILTER_STARTED = "phase.sidecar_filter.started"
    SIDECAR_FILTER_DONE = "phase.sidecar_filter.done"
    EXTRACTION_PHASE_STARTED = "phase.extraction.started"
    EXTRACTION_PHASE_DONE = "phase.extraction.done"
    PLANNING_PHASE_STARTED = "phase.planning.started"
    PLANNING_PHASE_DONE = "phase.planning.done"
    EXECUTION_PHASE_STARTED = "phase.execution.started"
    EXECUTION_PHASE_DONE = "phase.execution.done"

    # Granulaire: fichier extrait pendant extraction (avec index/total pour compteur live)
    FILE_EXTRACTED = "file.extracted"
    # Chrono par extracteur (payload: name, duration_ms)
    EXTRACTOR_TIMED = "extractor.timed"
