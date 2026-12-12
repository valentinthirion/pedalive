"""HTTP API for the control page, plus the live state."""

import datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from pedalive import store
from pedalive.live import Live


class EventIn(BaseModel):
    name: str
    date: datetime.date
    duration_min: int = 300
    goal_km: float | None = None
    relay_duration_s: int = 300


class EventPatch(BaseModel):
    name: str | None = None
    date: datetime.date | None = None
    duration_min: int | None = None
    goal_km: float | None = None
    donations_eur: float | None = None
    relay_duration_s: int | None = None


class CategoryIn(BaseModel):
    name: str
    min_age: int | None = None
    max_age: int | None = None


class CategoryPatch(BaseModel):
    name: str | None = None
    min_age: int | None = None
    max_age: int | None = None


class TeamIn(BaseModel):
    name: str


class ParticipantIn(BaseModel):
    name: str
    category_id: int
    team_id: int | None = None
    enqueue: bool = True


class BikePatch(BaseModel):
    color: str | None = None
    rollout_m: float | None = None


class QueueIn(BaseModel):
    participant_id: int


class RelayIn(BaseModel):
    participant_id: int
    bike_number: int


class ExtendIn(BaseModel):
    seconds: int = 60


def _fields(model: BaseModel) -> dict:
    """Only the fields the client sent; dates as AAAA-MM-JJ text."""
    fields = model.model_dump(exclude_unset=True)
    if isinstance(fields.get("date"), datetime.date):
        fields["date"] = fields["date"].isoformat()
    return fields


OK = {"ok": True}


def create_app(live: Live, tick_s: float = 0.5) -> FastAPI:
    # Every route is async: it runs on the event loop thread, so SQLite is
    # never used from two threads at once.
    app = FastAPI(title="PédaLive")
    conn = live.conn

    @app.exception_handler(ValueError)
    async def value_error(request: Request, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    def event_id() -> int:
        return store.active_event(conn)["id"]

    # --- Events -----------------------------------------------------------

    @app.get("/api/events")
    async def list_events():
        return store.list_events(conn)

    @app.post("/api/events")
    async def create_event(body: EventIn):
        return {"id": store.create_event(conn, **_fields(body))}

    @app.patch("/api/events/{eid}")
    async def update_event(eid: int, body: EventPatch):
        store.update_event(conn, eid, **_fields(body))
        return OK

    @app.post("/api/events/{eid}/activate")
    async def activate_event(eid: int):
        store.set_active_event(conn, eid)
        return OK

    @app.post("/api/events/{eid}/start")
    async def start_event(eid: int):
        store.start_event(conn, eid, live.clock())
        return OK

    # --- Categories, teams, participants ----------------------------------

    @app.get("/api/categories")
    async def list_categories():
        return store.list_categories(conn, event_id())

    @app.post("/api/categories")
    async def create_category(body: CategoryIn):
        return {"id": store.create_category(conn, event_id(), **_fields(body))}

    @app.patch("/api/categories/{cid}")
    async def update_category(cid: int, body: CategoryPatch):
        store.update_category(conn, cid, **_fields(body))
        return OK

    @app.get("/api/teams")
    async def list_teams():
        return store.list_teams(conn, event_id())

    @app.post("/api/teams")
    async def create_team(body: TeamIn):
        return {"id": store.create_team(conn, event_id(), body.name)}

    @app.get("/api/participants")
    async def list_participants():
        return store.list_participants(conn, event_id())

    @app.post("/api/participants")
    async def create_participant(body: ParticipantIn):
        pid = store.create_participant(conn, event_id(), body.name, body.category_id, body.team_id)
        if body.enqueue:
            live.relays.enqueue(pid)
        return {"id": pid}

    # --- Bikes ------------------------------------------------------------

    @app.get("/api/bikes")
    async def list_bikes():
        return store.list_bikes(conn)

    @app.patch("/api/bikes/{number}")
    async def update_bike(number: int, body: BikePatch):
        if body.rollout_m is not None:
            live.set_rollout(number, body.rollout_m)
        if body.color is not None:
            store.update_bike(conn, number, color=body.color)
        return OK

    # --- Queue and relays -------------------------------------------------

    @app.get("/api/queue")
    async def get_queue():
        return live.relays.queue()

    @app.post("/api/queue")
    async def enqueue(body: QueueIn):
        live.relays.enqueue(body.participant_id)
        return OK

    @app.delete("/api/queue/{pid}")
    async def dequeue(pid: int):
        live.relays.dequeue(pid)
        return OK

    @app.post("/api/relays")
    async def assign(body: RelayIn):
        return {"id": live.relays.assign(body.participant_id, body.bike_number)}

    @app.post("/api/relays/{rid}/extend")
    async def extend(rid: int, body: ExtendIn | None = None):
        live.relays.extend(rid, (body or ExtendIn()).seconds)
        return OK

    @app.post("/api/relays/{rid}/stop")
    async def stop(rid: int):
        live.relays.stop(rid)
        return OK

    # --- Live state -------------------------------------------------------

    @app.get("/api/state")
    async def state():
        return live.state()

    return app
