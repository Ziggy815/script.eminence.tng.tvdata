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

    # Context menu invocation (no explicit query argument passed)
    if not query:
        in_pvr = xbmc.getCondVisibility(
            "Window.IsActive(TVGuide) | Window.IsActive(TVChannels) | Window.IsActive(TVRecordings) | Window.IsActive(TVSearch) | Window.IsActive(PVRGuideInfo)"
        )
        if in_pvr:
            query = xbmc.getInfoLabel("ListItem.Title") or xbmc.getInfoLabel("ListItem.Label")
            year = xbmc.getInfoLabel("ListItem.Year")
            season = xbmc.getInfoLabel("ListItem.Season")
            epnum = xbmc.getInfoLabel("ListItem.Episode")
            episode = xbmc.getInfoLabel("ListItem.EpisodeName")

    # Standalone invocation from Program Addons -> ask user for title
    if not query:
        query = xbmcgui.Dialog().input("TMDb Suche (Film / Serie)", type=xbmcgui.INPUT_ALPHANUM)

    if query:
        show_tmdb_info(query, year=year, season=season, epnum=epnum, episode=episode)


if __name__ == "__main__":
    main()
