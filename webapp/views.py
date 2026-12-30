import math
import re
from functools import wraps
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from gunsystem import Catalog, ReloadStyle, Target, Weapon, damage_at, hit_chance
from gunsystem.dummy import RANGES, Dummy
from gunsystem.simulation import combine, run_magazines
from gunsystem.target import SIZES
from webapp import progress
from webapp.balance import METRICS, BalanceReport, BalanceReports
from webapp.range_session import DUMMY_HEIGHTS, RangeSession

bp = Blueprint("main", __name__)

RESULTS_PER_PAGE = 50
MAX_BULK_SHOTS = 1000
MID_ACCURACY = 50
HIGH_ACCURACY = 80
THEMES = {"range": "Range", "cyberpunk": "Cyberpunk", "dark": "Dark", "light": "Light"}
COVERAGE_DIR = Path(__file__).resolve().parent.parent / "coverage"


def _stat_max() -> dict[str, int]:
    weapons = Catalog.all()
    return {
        "damage": max(w.damage for w in weapons),
        "base_accuracy": 100,
        "range": max(w.max_range for w in weapons),
        "max_ammo": max(w.max_ammo for w in weapons),
        "rpm": max(w.rpm for w in weapons),
    }


STAT_MAX = _stat_max()


@bp.app_context_processor
def inject_globals():
    return {"themes": THEMES, "stat_max": STAT_MAX}


@bp.app_template_filter("percent")
def percent(value: float, maximum: float = 100) -> int:
    """value as a whole percentage of maximum, kept between 0 and 100 for meter widths."""
    return round(max(0, min(value, maximum)) / maximum * 100) if maximum else 0


@bp.app_template_filter("slug")
def slug(name: str) -> str:
    """The name's letters and digits in lower case, anything else a single hyphen: "USP .45" is "usp-45"."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


@bp.app_template_filter("chance_class")
def chance_class(accuracy: float) -> str:
    if accuracy <= 0:
        return "acc-zero"
    if accuracy < MID_ACCURACY:
        return "acc-low"
    if accuracy < HIGH_ACCURACY:
        return "acc-mid"
    return "acc-high"


def _weapon_or_404(name: str) -> Weapon:
    try:
        return Catalog.get(name)
    except KeyError:
        abort(404)


def _balance_owner() -> str | None:
    """Whose balance results to use: the logged-in portfolio account, or one shared slot when portfolio login is
    off. None when portfolio login is on but nobody is logged in."""
    if not current_app.config["PORTFOLIO_LOGIN"]:
        return "local"
    return progress.current().account


def _balance_reports() -> BalanceReports:
    return current_app.extensions["balance_reports"]


def _balance_report() -> BalanceReport | None:
    return _balance_reports().latest(_balance_owner())


def _balance_args() -> dict:
    """The balance page's own query arguments, to carry over a redirect."""
    return {key: request.args[key] for key in ("size", "metric") if key in request.args}


def _size_code(value) -> str:
    return value if value in SIZES else "m"


def _distance(value) -> int:
    return value if value in RANGES else RANGES[0]


def _wants_json() -> bool:
    return request.accept_mimetypes.best == "application/json"


@bp.get("/")
def menu():
    return render_template(
        "menu.html",
        destroyed=progress.current().destroyed,
        gun_count=len(Catalog.names()),
        class_count=len(Catalog.by_class()),
    )


@bp.get("/armory")
def armory():
    categories = [
        (category, [(name, len(weapons)) for name, weapons in Catalog.by_class(category).items()])
        for category in Catalog.CATEGORIES
    ]
    return render_template("armory.html", categories=categories)


@bp.get("/armory/category/<category>")
def armory_category(category: str):
    if category not in Catalog.CATEGORIES:
        abort(404)
    return render_template("armory_category.html", category=category, groups=Catalog.by_class(category))


@bp.get("/armory/weapon/<name>")
def weapon_detail(name: str):
    weapon = _weapon_or_404(name)
    return render_template(
        "weapon.html",
        weapon=weapon,
        chances=[(distance, round(hit_chance(weapon, Target(distance)) * 100)) for distance in RANGES],
        damages=[(distance, damage_at(weapon, distance)) for distance in RANGES],
    )


def _load_range() -> RangeSession | None:
    """The browser's range session. A saved range that no longer loads is thrown away."""
    state = progress.current().range_state
    if not state:
        return None
    range_session = RangeSession.from_state(state)
    if range_session is None:
        progress.current().save_range(None)
    return range_session


def _save_range(range_session: RangeSession) -> None:
    progress.current().save_range(range_session.to_state(), range_session.dummies_destroyed)


def _range_context(range_session: RangeSession) -> dict:
    return {**range_session.view(), "destroyed": progress.current().destroyed, "sizes": SIZES, "ranges": RANGES}


def _to_setup():
    """Where to send a browser with no range: a redirect, or the address for the live range page to follow."""
    if _wants_json():
        return jsonify(redirect=url_for(".range_setup"))
    return redirect(url_for(".range_setup"))


def range_action(view):
    """Runs a range action, then answers with the page again, or with the new panels and state for the live
    range when the request asks for JSON."""

    @wraps(view)
    def wrapper():
        range_session = _load_range()
        if range_session is None:
            return _to_setup()
        message = view(range_session)
        _save_range(range_session)
        if _wants_json():
            html = render_template("_range_panels.html", **_range_context(range_session))
            return jsonify(html=html, state=range_session.live_state(), message=message)
        if message:
            flash(message)
        return redirect(url_for(".range_view"))

    return wrapper


@bp.get("/range")
def range_view():
    range_session = _load_range()
    if range_session is None:
        return _to_setup()
    return render_template("range.html", **_range_context(range_session), state=range_session.live_state())


@bp.get("/range/setup")
def range_setup():
    current = _load_range()
    shown = current.view() if current else None
    return render_template(
        "range_setup.html",
        groups=Catalog.by_class(),
        selected=request.args.get("weapon") or (shown["weapon"].name if shown else None),
        size=shown["dummy"]["size"] if shown else "m",
        distance=shown["dummy"]["distance"] if shown else RANGES[0],
        sizes=SIZES,
        heights=DUMMY_HEIGHTS,
        ranges=RANGES,
        switching=False,
    )


@bp.post("/range/setup")
def range_enter():
    weapon = _weapon_or_404(request.form.get("weapon", ""))
    size = _size_code(request.form.get("size"))
    _save_range(RangeSession.enter(weapon, size, _distance(request.form.get("distance", type=int))))
    return redirect(url_for(".range_view"))


@bp.get("/range/weapon")
def range_weapon():
    range_session = _load_range()
    if range_session is None:
        return _to_setup()
    return render_template(
        "range_setup.html", groups=Catalog.by_class(), selected=range_session.view()["weapon"].name, switching=True
    )


@bp.post("/range/weapon")
@range_action
def range_equip(range_session: RangeSession):
    return range_session.equip(_weapon_or_404(request.form.get("weapon", "")))


@bp.post("/range/fire")
@range_action
def range_fire(range_session: RangeSession):
    return range_session.fire(request.form.get("rounds", 1, type=int), current_app.config["DICE"])


@bp.post("/range/mode")
@range_action
def range_mode(range_session: RangeSession):
    return range_session.set_fire_mode(request.form.get("mode", ""))


@bp.post("/range/distance")
@range_action
def range_distance(range_session: RangeSession):
    return range_session.move_dummy(_distance(request.form.get("distance", type=int)))


@bp.post("/range/reload")
@range_action
def range_reload(range_session: RangeSession):
    return range_session.reload()


@bp.post("/range/dummy")
@range_action
def range_new_dummy(range_session: RangeSession):
    return range_session.new_dummy(_size_code(request.form.get("size")))


@bp.post("/range/leave")
def range_leave():
    progress.current().save_range(None)
    return redirect(url_for(".menu"))


@bp.get("/bulk")
def bulk():
    return render_template("bulk.html", groups=Catalog.by_class())


@bp.get("/bulk/<name>")
def bulk_form(name: str):
    weapon = _weapon_or_404(name)
    args = request.args
    modes = {mode.value: mode for mode in weapon.fire_modes}
    max_magazines = max(1, MAX_BULK_SHOTS // weapon.max_ammo)
    values = {
        "magazines": min(max(args.get("magazines", 1, type=int), 1), max_magazines),
        "size": _size_code(args.get("size")),
        "distance": _distance(args.get("distance", type=int)),
        "mode": modes.get(args.get("mode"), weapon.fire_modes[0]),
    }
    report = None
    if "magazines" in args:
        dummy = Dummy(values["distance"], values["size"])
        magazines = run_magazines(weapon, values["magazines"], dummy, values["mode"], current_app.config["DICE"])
        report = {"magazines": magazines, "totals": combine(magazines)}
    return render_template(
        "bulk_form.html",
        weapon=weapon,
        values=values,
        report=report,
        max_magazines=max_magazines,
        load_label="Magazines" if weapon.reload_style is ReloadStyle.MAGAZINE else "Reloads",
        sizes=SIZES,
        ranges=RANGES,
    )


@bp.get("/balance")
def balance():
    report = _balance_report()
    size = _size_code(request.args.get("size"))
    metric = request.args.get("metric")
    return render_template(
        "balance.html",
        run=report,
        rows=report.table(size) if report else None,
        size=size,
        metric=metric if metric in METRICS else "accuracy",
        sizes=SIZES,
        metrics=METRICS,
        ranges=RANGES,
        mid_accuracy=MID_ACCURACY,
        high_accuracy=HIGH_ACCURACY,
        magazines=current_app.config["BALANCE_MAGAZINES"],
        can_run=_balance_owner() is not None,
    )


@bp.post("/balance")
def balance_run():
    owner = _balance_owner()
    if owner is None:
        flash("Log in with your portfolio account to run a balance report.")
    elif _balance_reports().run(owner, current_app.config["BALANCE_MAGAZINES"], current_app.config["DICE"]):
        flash("Report finished.")
    else:
        flash("Another balance report is running. Try again in a few seconds.")
    return redirect(url_for(".balance", **_balance_args()))


@bp.get("/balance/results")
def balance_results():
    report = _balance_report()
    if report is None:
        return render_template("balance_results.html", run=None)
    args = request.args
    distance = args.get("range", type=int)
    filters = {
        "weapon": args.get("weapon") if args.get("weapon") in Catalog.names() else None,
        "range": distance if distance in RANGES else None,
        "size": args.get("size") if args.get("size") in SIZES else None,
    }
    found = report.results(filters["weapon"], filters["range"], filters["size"])
    pages = max(1, math.ceil(len(found.cells) / RESULTS_PER_PAGE))
    page = min(max(args.get("page", 1, type=int), 1), pages)
    start = (page - 1) * RESULTS_PER_PAGE
    return render_template(
        "balance_results.html",
        run=report,
        filters=filters,
        found=found,
        page_cells=found.cells[start : start + RESULTS_PER_PAGE],
        start=start,
        page=page,
        pages=pages,
        groups=Catalog.by_class(),
        sizes=SIZES,
        ranges=RANGES,
    )


@bp.get("/coverage/", defaults={"path": ""})
@bp.get("/coverage/<path:path>")
def coverage(path: str):
    if not path or path.endswith("/"):
        path += "index.html"
    return send_from_directory(COVERAGE_DIR, path)
