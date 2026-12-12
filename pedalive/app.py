"""HTTP API for the control page, plus the live state."""

import asyncio
import datetime
import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from pedalive import store
from pedalive.live import Live


Positive = Field(default=None, gt=0)


class EventIn(BaseModel):
    name: str
    date: datetime.date
    duration_min: int = Field(default=300, gt=0)
    goal_km: float | None = Positive
    relay_duration_s: int = Field(default=300, gt=0)


class EventPatch(BaseModel):
    name: str | None = None
    date: datetime.date | None = None
    duration_min: int | None = Positive
    goal_km: float | None = Positive
    donations_eur: float | None = Field(default=None, ge=0)
    relay_duration_s: int | None = Positive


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
    rollout_m: float | None = Positive


class QueueIn(BaseModel):
    participant_id: int


class RelayIn(BaseModel):
    participant_id: int
    bike_number: int


class ExtendIn(BaseModel):
    seconds: int = Field(default=60, gt=0)


class RaceEntryIn(BaseModel):
    bike_number: int
    participant_id: int | None = None
    team_id: int | None = None


class RaceIn(BaseModel):
    kind: str  # checked by RaceManager, for a French error message
    target_m: float = Field(gt=0)
    entries: list[RaceEntryIn]


# Fields that may be set back to null (cleared). Any other null is refused.
NULLABLE = {"goal_km", "min_age", "max_age", "team_id", "participant_id"}


def _fields(model: BaseModel) -> dict:
    """Only the fields the client sent; dates as AAAA-MM-JJ text."""
    fields = model.model_dump(exclude_unset=True)
    for name, value in fields.items():
        if value is None and name not in NULLABLE:
            raise ValueError(f"Champ obligatoire : {name}")
    if isinstance(fields.get("date"), datetime.date):
        fields["date"] = fields["date"].isoformat()
    return fields


OK = {"ok": True}
STATIC_DIR = Path(__file__).parent / "static"


def create_app(live: Live, tick_s: float = 0.5) -> FastAPI:
    # Every route is async: it runs on the event loop thread, so SQLite is
    # never used from two threads at once. Routes that change relays or races
    # read the bikes, so they take live.lock like the sensor reader thread.
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def tick_loop():
            while True:
                try:
                    live.tick()
                except Exception:  # keep the event going whatever happens
                    logging.exception("tick failed")
                await asyncio.sleep(tick_s)

        task = asyncio.create_task(tick_loop())
        yield
        task.cancel()

    app = FastAPI(title="PédaLive", lifespan=lifespan)
    conn = live.conn
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def root():
        return RedirectResponse("/regie", status_code=307)

    @app.get("/regie", include_in_schema=False)
    async def regie():
        return FileResponse(STATIC_DIR / "regie.html")

    @app.get("/ecran", include_in_schema=False)
    async def ecran():
        return FileResponse(STATIC_DIR / "ecran.html")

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
            with live.lock:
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
        with live.lock:
            live.relays.enqueue(body.participant_id)
        return OK

    @app.delete("/api/queue/{pid}")
    async def dequeue(pid: int):
        with live.lock:
            live.relays.dequeue(pid)
        return OK

    @app.post("/api/relays")
    async def assign(body: RelayIn):
        with live.lock:
            return {"id": live.relays.assign(body.participant_id, body.bike_number)}

    @app.post("/api/relays/{rid}/extend")
    async def extend(rid: int, body: ExtendIn | None = None):
        with live.lock:
            live.relays.extend(rid, (body or ExtendIn()).seconds)
        return OK

    @app.post("/api/relays/{rid}/stop")
    async def stop(rid: int):
        with live.lock:
            live.relays.stop(rid)
        return OK

    # --- Races ------------------------------------------------------------

    @app.get("/api/races")
    async def list_races():
        return live.races.history()

    @app.post("/api/races")
    async def prepare_race(body: RaceIn):
        entries = [e.model_dump() for e in body.entries]
        with live.lock:
            return {"id": live.races.prepare(body.kind, body.target_m, entries)}

    @app.post("/api/races/start")
    async def start_race():
        with live.lock:
            live.races.start()
        return OK

    @app.post("/api/races/cancel")
    async def cancel_race():
        with live.lock:
            live.races.cancel()
        return OK

    # --- Live state -------------------------------------------------------

    @app.get("/api/state")
    async def state():
        return live.state()

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        await websocket.accept()
        try:
            while True:
                await websocket.send_json(live.state())
                await asyncio.sleep(tick_s)
        except WebSocketDisconnect:
            pass

    return app
