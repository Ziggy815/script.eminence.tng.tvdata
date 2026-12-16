# -*- coding: utf-8 -*-
import sys
import xbmc
import xbmcgui

from resources.lib.tmdb_info import show_tmdb_info


def parse_args(argv):
    params = {}
    for arg in argv[1:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            params[k.strip().lower()] = v.strip().strip('"').strip("'")
    return params


def main():
    params = parse_args(sys.argv)
    query = params.get("query", "")
    year = params.get("year", "")
    season = params.get("season", "")
    epnum = params.get("epnum", "")
    episode = params.get("episode", "")
    epg_plot = params.get("plot", "")

    in_pvr = xbmc.getCondVisibility(
        "Window.IsActive(TVGuide) | Window.IsActive(TVChannels) | Window.IsActive(TVRecordings) | Window.IsActive(TVSearch) | Window.IsActive(PVRGuideInfo)"
    )

    # Context menu invocation (no explicit query argument passed)
    if not query and in_pvr:
        query = xbmc.getInfoLabel("ListItem.Title") or xbmc.getInfoLabel("ListItem.Label")
        year = xbmc.getInfoLabel("ListItem.Year")
        season = xbmc.getInfoLabel("ListItem.Season")
        epnum = xbmc.getInfoLabel("ListItem.Episode")
        episode = xbmc.getInfoLabel("ListItem.EpisodeName")

    # Grab German EPG plot as fallback when TMDb lacks a localized overview
    if not epg_plot:
        if in_pvr:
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
