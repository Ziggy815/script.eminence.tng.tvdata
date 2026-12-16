# -*- coding: utf-8 -*-
import json
import sys
import urllib.parse
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.tmdb_info import log, show_tmdb_info

ADDON = xbmcaddon.Addon()


def parse_args(argv):
    params = {}
    for arg in argv[1:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            params[k.strip().lower()] = v.strip().strip('"').strip("'")
    return params


def get_allowed_addons():
    raw = (ADDON.getSettingString("osd_allowed_addons") or "").strip()
    return [a.strip() for a in raw.split(",") if a.strip()]


MAX_SKIN_ADDON_SLOTS = 10


def save_allowed_addons(addon_ids):
    clean = [a.strip() for a in addon_ids if a.strip()]
    ADDON.setSettingString("osd_allowed_addons", ",".join(clean))
    if clean:
        xbmc.executebuiltin("Skin.SetBool(tng.osd_addons_enabled)")
        label = f"{len(clean)} gewählt"
        xbmc.executebuiltin(f"Skin.SetString(tng.osd_addons_label,{label})")
    else:
        xbmc.executebuiltin("Skin.Reset(tng.osd_addons_enabled)")
        xbmc.executebuiltin("Skin.SetString(tng.osd_addons_label,Keine)")
    for idx in range(MAX_SKIN_ADDON_SLOTS):
        if idx < len(clean):
            xbmc.executebuiltin(f"Skin.SetString(tng.osd_addon.{idx},{clean[idx]})")
        else:
            xbmc.executebuiltin(f"Skin.Reset(tng.osd_addon.{idx})")


def select_osd_addons():
    rpc = {
        "jsonrpc": "2.0",
        "method": "Addons.GetAddons",
        "params": {
            "type": "xbmc.python.pluginsource",
            "content": "video",
            "enabled": True,
            "properties": ["name", "thumbnail"],
        },
        "id": 1,
    }
    resp = json.loads(xbmc.executeJSONRPC(json.dumps(rpc)))
    addons = resp.get("result", {}).get("addons", [])
    addons.sort(key=lambda a: (a.get("name") or a.get("addonid") or "").lower())

    if not addons:
        xbmcgui.Dialog().notification("Eminence TNG TV Data", "Keine Video-Addons gefunden", xbmcgui.NOTIFICATION_INFO, 3000)
        return

    current = set(get_allowed_addons())
    list_items = []
    preselect = []
    for idx, addon in enumerate(addons):
        aid = addon.get("addonid", "")
        name = addon.get("name") or aid
        li = xbmcgui.ListItem(label=name, label2=aid, offscreen=True)
        thumb = addon.get("thumbnail") or ""
        if thumb:
            li.setArt({"icon": thumb, "thumb": thumb})
        list_items.append(li)
        if aid in current:
            preselect.append(idx)

    chosen = xbmcgui.Dialog().multiselect(
        "Video-Addons für OSD TMDb-Info",
        list_items,
        preselect=preselect,
        useDetails=True,
    )
    if chosen is None:
        return

    selected_ids = [addons[i]["addonid"] for i in chosen]
    save_allowed_addons(selected_ids)


def detect_playing_addon():
    """Return addon_id if current playback originates from a video plugin, else ''."""
    candidates = [
        (xbmc.getInfoLabel("Player.Filenameandpath") or "").strip(),
    ]
    try:
        pf = xbmc.Player().getPlayingFile()
        if pf:
            candidates.append(pf.strip())
    except Exception:
        pass
    try:
        rpc = {"jsonrpc": "2.0", "method": "Player.GetItem", "params": {"playerid": 1, "properties": ["file"]}, "id": 1}
        item_file = json.loads(xbmc.executeJSONRPC(json.dumps(rpc))).get("result", {}).get("item", {}).get("file", "")
        if item_file:
            candidates.append(item_file.strip())
    except Exception:
        pass

    is_http = False
    for path in candidates:
        if not path:
            continue
        parsed = urllib.parse.urlparse(path)
        if parsed.scheme == "plugin" and parsed.netloc:
            return parsed.netloc
        if parsed.scheme in ("http", "https"):
            is_http = True

    # InputStream Adaptive / resolved HTTP streams (e.g. Disney+, Netflix, Amazon)
    # often replace plugin:// with https://; fall back to Container.PluginName.
    if is_http:
        plugin_name = (xbmc.getInfoLabel("Container.PluginName") or "").strip()
        if plugin_name:
            return plugin_name

    return ""


def is_local_playback():
    """Return True if playback is a local/network library file (not Live-TV, not plugin/http)."""
    path = (xbmc.getInfoLabel("Player.Filenameandpath") or "").strip()
    if not path:
        try:
            path = (xbmc.Player().getPlayingFile() or "").strip()
        except Exception:
            path = ""
    if not path:
        return False
    scheme = urllib.parse.urlparse(path).scheme.lower()
    if scheme in ("plugin", "http", "https", "pvr"):
        return False
    return True


def handle_osd():
    """Handle OSD Up key: open TMDb info when allowed, else show default OSD info."""
    def fallback_osd_info():
        xbmc.executebuiltin("SetProperty(osdinfo,1,home)")

    is_live_tv = xbmc.getCondVisibility("VideoPlayer.Content(LiveTV)")
    if is_live_tv:
        if xbmc.getCondVisibility("Skin.HasSetting(tng.disable_osd_tvdata)"):
            fallback_osd_info()
            return
        query = (xbmc.getInfoLabel("VideoPlayer.Title") or "").strip()
        if not query:
            fallback_osd_info()
            return
        show_tmdb_info(
            query,
            year=xbmc.getInfoLabel("VideoPlayer.Year"),
            season=xbmc.getInfoLabel("VideoPlayer.Season"),
            epnum=xbmc.getInfoLabel("VideoPlayer.Episode"),
            episode=xbmc.getInfoLabel("VideoPlayer.EpisodeName"),
            epg_plot=(xbmc.getInfoLabel("VideoPlayer.Plot") or "").strip(),
        )
        return

    addon_id = detect_playing_addon()
    if addon_id:
        allowed = set(get_allowed_addons())
        if addon_id not in allowed:
            log(f"OSD TMDb skipped: addon '{addon_id}' not in whitelist")
            fallback_osd_info()
            return
    else:
        # Local library / file playback
        if xbmc.getCondVisibility("Skin.HasSetting(tng.disable_osd_tvdata_local)"):
            fallback_osd_info()
            return
        if not is_local_playback():
            fallback_osd_info()
            return
        if not xbmc.getCondVisibility("VideoPlayer.Content(movies) | VideoPlayer.Content(episodes)"):
            fallback_osd_info()
            return

    tvshow_title = (xbmc.getInfoLabel("VideoPlayer.TVShowTitle") or "").strip()
    title = (xbmc.getInfoLabel("VideoPlayer.Title") or "").strip()
    season = (xbmc.getInfoLabel("VideoPlayer.Season") or "").strip()
    epnum = (xbmc.getInfoLabel("VideoPlayer.Episode") or "").strip()
    year = (xbmc.getInfoLabel("VideoPlayer.Year") or "").strip()
    plot = (xbmc.getInfoLabel("VideoPlayer.Plot") or "").strip()

    if tvshow_title:
        query = tvshow_title
        episode = title if title.lower() != tvshow_title.lower() else (xbmc.getInfoLabel("VideoPlayer.EpisodeName") or "").strip()
    else:
        query = title
        episode = (xbmc.getInfoLabel("VideoPlayer.EpisodeName") or "").strip()

    if not query:
        fallback_osd_info()
        return

    show_tmdb_info(
        query,
        year=year,
        season=season,
        epnum=epnum,
        episode=episode,
        epg_plot=plot,
    )


def main():
    params = parse_args(sys.argv)
    action = params.get("action", "").lower()

    if action == "select_addons":
        select_osd_addons()
        return

    if action == "osd":
        handle_osd()
        return

    query = params.get("query", "")
    year = params.get("year", "")
    season = params.get("season", "")
    epnum = params.get("epnum", "")
    episode = params.get("episode", "")
    epg_plot = params.get("plot", "")

    in_pvr = xbmc.getCondVisibility(
        "Window.IsActive(TVGuide) | Window.IsActive(TVChannels) | Window.IsActive(TVRecordings) | Window.IsActive(TVSearch) | Window.IsActive(PVRGuideInfo)"
    )
    plugin_name = (xbmc.getInfoLabel("Container.PluginName") or "").strip()

    # Context menu invocation (no explicit query argument passed)
    if not query and (in_pvr or plugin_name):
        tvshow_title = (xbmc.getInfoLabel("ListItem.TVShowTitle") or "").strip()
        li_title = (xbmc.getInfoLabel("ListItem.Title") or xbmc.getInfoLabel("ListItem.Label") or "").strip()
        if tvshow_title:
            query = tvshow_title
            episode = li_title if li_title.lower() != tvshow_title.lower() else (xbmc.getInfoLabel("ListItem.EpisodeName") or "").strip()
        else:
            query = li_title
            episode = (xbmc.getInfoLabel("ListItem.EpisodeName") or "").strip()
        year = xbmc.getInfoLabel("ListItem.Year")
        season = xbmc.getInfoLabel("ListItem.Season")
        epnum = xbmc.getInfoLabel("ListItem.Episode")

    # Grab German EPG/Item plot as fallback when TMDb lacks a localized overview
    if not epg_plot:
        if in_pvr or plugin_name:
            epg_plot = (xbmc.getInfoLabel("ListItem.Plot") or "").strip()
        elif xbmc.getCondVisibility("Window.IsActive(FullscreenVideo) | Window.IsActive(VideoOSD)"):
            epg_plot = (xbmc.getInfoLabel("VideoPlayer.Plot") or "").strip()

    # Standalone invocation from Program Addons -> ask user for title
    if not query:
        query = xbmcgui.Dialog().input("TMDb Suche (Film / Serie)", type=xbmcgui.INPUT_ALPHANUM)

    if query:
        show_tmdb_info(query, year=year, season=season, epnum=epnum, episode=episode, epg_plot=epg_plot)


if __name__ == "__main__":
    main()
