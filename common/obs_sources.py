"""Building OBS sources for the setup guides: pick a device/window from a dropdown,
Multicram creates (or updates) a clearly named source inside its own scene."""
from common.obsws import OBSError

# role mode -> (OBS input kind, property holding the dropdown choices, base settings)
MODES = {
    "game":    ("game_capture", None, {"capture_mode": "any_fullscreen"}),
    "game_window": ("game_capture", "window", {"capture_mode": "window"}),
    "window":  ("window_capture", "window", {}),
    "display": ("monitor_capture", "monitor_id", {}),
    "cam":     ("dshow_input", "video_device_id", {"deactivate_when_not_showing": False}),
    "mic":     ("wasapi_input_capture", "device_id", {"device_id": "default"}),
    "app_audio": ("wasapi_process_output_capture", "window", {}),
    "desktop_audio": ("wasapi_output_capture", "device_id", {}),
}


async def ensure_input(obs, scene, name, kind, settings=None):
    """Create `name` of `kind` in `scene` (re-creating it if it exists as another kind)."""
    inputs = {i["inputName"]: (i.get("unversionedInputKind") or i.get("inputKind")) for i in await obs.input_list()}
    if name in inputs and inputs[name] != kind:
        await obs.call("RemoveInput", {"inputName": name})
        inputs.pop(name)
    if name not in inputs:
        await obs.ensure_scene(scene)
        await obs.call("CreateInput", {"sceneName": scene, "inputName": name, "inputKind": kind,
                                       "inputSettings": settings or {}, "sceneItemEnabled": True})
        return True
    if settings:
        await obs.call("SetInputSettings", {"inputName": name, "inputSettings": settings, "overlay": True})
    await obs.ensure_scene_item(scene, name)
    return False


async def remove_input(obs, name):
    if name in [i["inputName"] for i in await obs.input_list()]:
        await obs.call("RemoveInput", {"inputName": name})


async def list_items(obs, name, prop):
    """Dropdown choices OBS itself offers for that source (devices, windows, screens, apps)."""
    if not prop:
        return []
    for p in (prop, "monitor") if prop == "monitor_id" else (prop,):
        try:
            r = await obs.call("GetInputPropertiesListPropertyItems", {"inputName": name, "propertyName": p})
        except OBSError:
            continue
        return [{"name": it.get("itemName", ""), "value": it.get("itemValue"), "enabled": it.get("itemEnabled", True)}
                for it in r.get("propertyItems", []) if it.get("itemName")]
    return []


async def current_value(obs, name, prop):
    if not prop:
        return None
    try:
        s = (await obs.call("GetInputSettings", {"inputName": name})).get("inputSettings", {})
    except OBSError:
        return None
    return s.get(prop, s.get("monitor") if prop == "monitor_id" else None)


async def fit(obs, scene, name, x, y, w, h):
    sid = await obs.ensure_scene_item(scene, name)
    await obs.set_transform(scene, sid, positionX=x, positionY=y, alignment=5, boundsType="OBS_BOUNDS_SCALE_INNER",
                            boundsWidth=w, boundsHeight=h, boundsAlignment=0, cropLeft=0, cropRight=0,
                            cropTop=0, cropBottom=0)
    return sid


async def setup_role(obs, scene, name, mode, value=None, canvas=(1920, 1080), place=None):
    """One guide step: make sure the source exists with the chosen mode/value, return dropdown items.
    place: None = fill the canvas, or (x, y, w, h)."""
    kind, prop, base = MODES[mode]
    existing = {i["inputName"]: (i.get("unversionedInputKind") or i.get("inputKind")) for i in await obs.input_list()}
    settings = dict(base)
    if existing.get(name) == kind and value is None:
        # just refreshing the list: keep his current pick, only fix mode keys (e.g. any game vs one game)
        cur = (await obs.call("GetInputSettings", {"inputName": name})).get("inputSettings", {})
        settings = {k: v for k, v in base.items() if k != prop and cur.get(k) != v}
    if value is not None and prop:
        settings[prop] = value
        if prop == "monitor_id":
            settings["monitor"] = value
    await ensure_input(obs, scene, name, kind, settings)
    if kind not in ("wasapi_input_capture", "wasapi_process_output_capture", "wasapi_output_capture"):
        x, y, w, h = place or (0, 0, canvas[0], canvas[1])
        await fit(obs, scene, name, x, y, w, h)
    items = await list_items(obs, name, prop)
    cur = await current_value(obs, name, prop)
    return {"items": items, "value": cur, "kind": kind, "mode": mode}
