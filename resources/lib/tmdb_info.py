# -*- coding: utf-8 -*-
import re
import requests
import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo("id")
ADDON_NAME = ADDON.getAddonInfo("name")

TMDB_API = "https://api.themoviedb.org/3"
IMG_POSTER = "https://image.tmdb.org/t/p/w500"
IMG_FANART = "https://image.tmdb.org/t/p/w1280"
IMG_PROFILE = "https://image.tmdb.org/t/p/w185"


def log(msg, level=xbmc.LOGINFO):
    xbmc.log(f"[{ADDON_ID}] {msg}", level)


def notify(msg, icon=xbmcgui.NOTIFICATION_INFO, duration=3000):
    xbmcgui.Dialog().notification(ADDON_NAME, msg, icon, duration)


def get_settings():
    api_key = (ADDON.getSettingString("tmdb_api_key") or "").strip()
    language = (ADDON.getSettingString("language") or "de-DE").strip()
    country = (ADDON.getSettingString("country") or "DE").strip().upper()
    return api_key, language, country


def clean_epg_title(title):
    """Strip common German TV EPG suffixes like (HD), (Wdh.), (1/2), [OmU]."""
    cleaned = re.sub(r"\s*[\(\[](?:HD|SD|UHD|4K|Wdh\.?|WH|OmU|UT|AD|Neu|Live|Teil\s*\d+|\d+/\d+)[\)\]]", "", title, flags=re.I)
    cleaned = re.sub(r"\s*[-–:]\s*(?:Teil|Folge|Staffel)\s*\d+.*$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -–:|")
    return cleaned


def tmdb_get(path, params, api_key):
    q = dict(params or {})
    q["api_key"] = api_key
    url = f"{TMDB_API}{path}"
    try:
        resp = requests.get(url, params=q, timeout=8)
        if resp.status_code == 401:
            notify("Ungültiger TMDb API-Key", xbmcgui.NOTIFICATION_ERROR)
            log("TMDb returned 401 Unauthorized", xbmc.LOGERROR)
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        log(f"TMDb request failed ({path}): {exc}", xbmc.LOGERROR)
        notify("TMDb-Abfrage fehlgeschlagen", xbmcgui.NOTIFICATION_ERROR)
        return None


def search_multi(query, api_key, language):
    data = tmdb_get("/search/multi", {"query": query, "language": language, "include_adult": "false"}, api_key)
    if not data:
        return []
    return [item for item in data.get("results", []) if item.get("media_type") in ("movie", "tv")]


def extract_year(item):
    date_str = item.get("release_date") or item.get("first_air_date") or ""
    return date_str[:4] if len(date_str) >= 4 else ""


def choose_result(results, query, year="", episode=""):
    if not results:
        return None

    q_low = query.strip().lower()
    year_str = str(year).strip()[:4] if year else ""
    prefer_tv = bool(episode and episode.strip())

    def score(item):
        mtype = item.get("media_type", "")
        title = (item.get("title") or item.get("name") or "").strip().lower()
        orig = (item.get("original_title") or item.get("original_name") or "").strip().lower()
        iy = extract_year(item)
        s = 0
        if title == q_low or orig == q_low:
            s += 100
        if year_str and iy == year_str:
            s += 60
        if prefer_tv and mtype == "tv":
            s += 40
        elif not prefer_tv and mtype == "movie":
            s += 10
        s += min(float(item.get("popularity") or 0), 50.0) * 0.2
        return s

    ranked = sorted(results, key=score, reverse=True)

    # Auto-pick if only 1 result, or exact title+year match on top result
    if len(ranked) == 1:
        return ranked[0]

    top = ranked[0]
    top_title = (top.get("title") or top.get("name") or "").strip().lower()
    top_orig = (top.get("original_title") or top.get("original_name") or "").strip().lower()
    if year_str and extract_year(top) == year_str and (top_title == q_low or top_orig == q_low):
        # Ensure no second result has the exact same title+year
        second = ranked[1]
        sec_title = (second.get("title") or second.get("name") or "").strip().lower()
        if not (extract_year(second) == year_str and sec_title == q_low):
            return top

    # Show selection dialog with posters & type/year
    list_items = []
    for item in ranked[:15]:
        mtype = item.get("media_type")
        title = item.get("title") or item.get("name") or "?"
        iy = extract_year(item)
        type_label = "Film" if mtype == "movie" else "Serie"
        label2 = f"{type_label} • {iy}" if iy else type_label
        overview = (item.get("overview") or "").strip()
        if overview:
            label2 = f"{label2}  –  {overview[:90]}"

        li = xbmcgui.ListItem(label=title, label2=label2, offscreen=True)
        poster = item.get("poster_path")
        if poster:
            li.setArt({"thumb": IMG_POSTER + poster, "icon": IMG_POSTER + poster})
        else:
            li.setArt({"icon": "DefaultVideo.png"})
        list_items.append(li)

    idx = xbmcgui.Dialog().select(f"TMDb: {query}", list_items, useDetails=True)
    if idx < 0:
        return None
    return ranked[idx]


def extract_mpaa(details, media_type, country):
    if media_type == "movie":
        for entry in details.get("release_dates", {}).get("results", []):
            if entry.get("iso_3166_1") == country:
                for rd in entry.get("release_dates", []):
                    cert = (rd.get("certification") or "").strip()
                    if cert:
                        return f"FSK {cert}" if country == "DE" and cert.isdigit() else cert
    else:
        for entry in details.get("content_ratings", {}).get("results", []):
            if entry.get("iso_3166_1") == country:
                cert = (entry.get("rating") or "").strip()
                if cert:
                    return f"FSK {cert}" if country == "DE" and cert.isdigit() else cert
    return ""


def extract_trailer(details):
    videos = details.get("videos", {}).get("results", [])
    # Prefer official YouTube Trailer, then any YouTube Teaser/Video
    for vtype in ("Trailer", "Teaser", "Clip"):
        for v in videos:
            if v.get("site") == "YouTube" and v.get("type") == vtype and v.get("key"):
                return f"plugin://plugin.video.youtube/play/?video_id={v['key']}"
    return ""


STATUS_DE = {
    "Returning Series": "Läuft noch",
    "Ended": "Beendet",
    "Canceled": "Abgesetzt",
    "In Production": "In Produktion",
    "Planned": "Geplant",
}


def parse_pos_int(val):
    try:
        n = int(str(val).strip())
        return n if n > 0 else None
    except Exception:
        return None


def format_date(date_str, language="de-DE"):
    parts = (date_str or "").strip().split("-")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        if (language or "").lower().startswith("de"):
            return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return (date_str or "").strip()


def build_listitem(details, media_type, country, language="de-DE", season_num=None, ep_num=None, ep_name="", ep_details=None):
    title = details.get("title") or details.get("name") or ""
    orig_title = details.get("original_title") or details.get("original_name") or ""
    overview = details.get("overview") or ""
    tagline = details.get("tagline") or ""
    premiered = details.get("release_date") or details.get("first_air_date") or ""
    year_str = premiered[:4] if len(premiered) >= 4 else ""

    # Runtime in minutes -> seconds
    runtime_min = details.get("runtime")
    if not runtime_min and details.get("episode_run_time"):
        runtime_min = details["episode_run_time"][0]

    genres = [g["name"] for g in details.get("genres", []) if g.get("name")]
    countries = [c["name"] for c in details.get("production_countries", []) if c.get("name")]

    if media_type == "movie":
        studios = [s["name"] for s in details.get("production_companies", []) if s.get("name")][:3]
    else:
        studios = [n["name"] for n in details.get("networks", []) if n.get("name")][:3]
        if not studios:
            studios = [s["name"] for s in details.get("production_companies", []) if s.get("name")][:3]

    credits_data = details.get("credits", {})
    crew = credits_data.get("crew", [])
    directors = [c["name"] for c in crew if c.get("job") == "Director" and c.get("name")]
    writers = [c["name"] for c in crew if c.get("department") == "Writing" and c.get("name")]
    if media_type == "tv" and not directors:
        directors = [c["name"] for c in details.get("created_by", []) if c.get("name")]

    # Deduplicate preserving order
    directors = list(dict.fromkeys(directors))[:4]
    writers = list(dict.fromkeys(writers))[:4]

    # Add season/episode summary & concrete episode details for TV shows
    if media_type == "tv":
        seasons = details.get("number_of_seasons")
        episodes = details.get("number_of_episodes")
        raw_status = details.get("status") or ""
        status = STATUS_DE.get(raw_status, raw_status)
        meta_bits = []
        if seasons:
            meta_bits.append(f"{seasons} {'Staffel' if seasons == 1 else 'Staffeln'}")
        if episodes:
            meta_bits.append(f"{episodes} Episoden")
        if status:
            meta_bits.append(status)

        blocks = []
        if ep_details:
            ep_title = ep_details.get("name") or ep_name or ""
            ep_head = f"Staffel {season_num} · Folge {ep_num}"
            if ep_title:
                ep_head = f"{ep_head}: {ep_title}"
            ep_air = format_date(ep_details.get("air_date") or "", language)
            if ep_air:
                ep_head = f"{ep_head} ({ep_air})"
            ep_plot = (ep_details.get("overview") or "").strip()
            ep_block = f"[B]{ep_head}[/B]\n{ep_plot}" if ep_plot else f"[B]{ep_head}[/B]"
            guest_stars = ep_details.get("guest_stars") or []
            if guest_stars:
                gs_names = []
                for gs in guest_stars[:8]:
                    gname = (gs.get("name") or "").strip()
                    grole = (gs.get("character") or "").strip()
                    if gname:
                        gs_names.append(f"{gname} ({grole})" if grole else gname)
                if gs_names:
                    ep_block += f"\n[B]Gaststars:[/B] {', '.join(gs_names)}"
            blocks.append(ep_block)
            if ep_details.get("runtime"):
                runtime_min = ep_details["runtime"]
        elif season_num or ep_num or ep_name:
            ep_bits = []
            if season_num:
                ep_bits.append(f"Staffel {season_num}")
            if ep_num:
                ep_bits.append(f"Folge {ep_num}")
            ep_head = " · ".join(ep_bits)
            if ep_name:
                ep_head = f"{ep_head}: {ep_name}" if ep_head else ep_name
            if ep_head:
                blocks.append(f"[B]{ep_head}[/B]")

        series_head = " · ".join(meta_bits)
        if series_head and overview:
            blocks.append(f"[B]Serie ({series_head})[/B]\n{overview}")
        elif series_head:
            blocks.append(f"[B]Serie ({series_head})[/B]")
        elif overview:
            blocks.append(overview)

        overview = "\n\n".join(blocks)

    li = xbmcgui.ListItem(label=title, offscreen=True)
    tag = li.getVideoInfoTag()
    tag.setMediaType("movie" if media_type == "movie" else "tvshow")
    tag.setTitle(title)
    if orig_title:
        tag.setOriginalTitle(orig_title)
    if overview:
        tag.setPlot(overview)
        tag.setPlotOutline(overview)
    if tagline:
        tag.setTagLine(tagline)
    if genres:
        tag.setGenres(genres)
    if year_str.isdigit():
        tag.setYear(int(year_str))
    if premiered:
        tag.setPremiered(premiered)
    if runtime_min:
        tag.setDuration(int(runtime_min) * 60)

    vote_avg = details.get("vote_average")
    vote_cnt = details.get("vote_count")
    if vote_avg:
        tag.setRating(float(vote_avg))
    if vote_cnt:
        tag.setVotes(int(vote_cnt))

    mpaa = extract_mpaa(details, media_type, country)
    if mpaa:
        tag.setMpaa(mpaa)
    if directors:
        tag.setDirectors(directors)
    if writers:
        tag.setWriters(writers)
    if studios:
        tag.setStudios(studios)
    if countries:
        tag.setCountries(countries)

    trailer = extract_trailer(details)
    if trailer:
        tag.setTrailer(trailer)

    unique_ids = {"tmdb": str(details.get("id", ""))}
    imdb_id = details.get("imdb_id")
    if imdb_id:
        unique_ids["imdb"] = imdb_id
    tag.setUniqueIDs(unique_ids, "tmdb")

    if season_num:
        tag.setSeason(season_num)
    if ep_num:
        tag.setEpisode(ep_num)

    actors = []
    seen_actors = set()
    # Put episode guest stars first with "(Gaststar)" tag, then regular cast
    guest_list = list(ep_details.get("guest_stars", [])[:12]) if ep_details else []
    regular_list = list(credits_data.get("cast", [])[:25])
    combined = [(m, True) for m in guest_list] + [(m, False) for m in regular_list]
    for idx, (member, is_guest) in enumerate(combined):
        name = member.get("name")
        if not name or name in seen_actors:
            continue
        seen_actors.add(name)
        role = (member.get("character") or "").strip()
        if is_guest:
            role = f"{role} (Gaststar)" if role else "Gaststar"
        profile = member.get("profile_path")
        thumb = IMG_PROFILE + profile if profile else ""
        actors.append(xbmc.Actor(name, role, idx, thumb))
    if actors:
        tag.setCast(actors)

    art = {}
    if details.get("poster_path"):
        art["poster"] = IMG_POSTER + details["poster_path"]
        art["thumb"] = IMG_POSTER + details["poster_path"]
    if details.get("backdrop_path"):
        art["fanart"] = IMG_FANART + details["backdrop_path"]
    if art:
        li.setArt(art)

    return li


def show_tmdb_info(query, year="", season="", epnum="", episode="", epg_plot=""):
    api_key, language, country = get_settings()
    if not api_key:
        notify("Bitte TMDb API-Key in den Addon-Einstellungen eintragen", xbmcgui.NOTIFICATION_WARNING)
        return

    query = (query or "").strip()
    if not query:
        return

    season_num = parse_pos_int(season)
    ep_num = parse_pos_int(epnum)
    ep_name = (episode or "").strip()

    xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
    try:
        results = search_multi(query, api_key, language)
        if not results:
            cleaned = clean_epg_title(query)
            if cleaned and cleaned.lower() != query.lower():
                log(f"Retrying with cleaned EPG title: '{query}' -> '{cleaned}'")
                results = search_multi(cleaned, api_key, language)
                if results:
                    query = cleaned
    finally:
        xbmc.executebuiltin("Dialog.Close(busydialognocancel)")

    if not results:
        notify(f"Keine TMDb-Treffer für: {query}", xbmcgui.NOTIFICATION_INFO)
        return

    tv_hint = ep_name or (f"S{season_num}" if season_num else "") or (f"E{ep_num}" if ep_num else "")
    chosen = choose_result(results, query, year=year, episode=tv_hint)
    if not chosen:
        return

    media_type = chosen["media_type"]
    tmdb_id = chosen["id"]
    ep_details = None

    xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
    try:
        append = "credits,release_dates,videos" if media_type == "movie" else "credits,content_ratings,videos"
        details = tmdb_get(f"/{media_type}/{tmdb_id}", {"language": language, "append_to_response": append}, api_key)
        # Fallback: if localized overview is empty, prefer EPG plot (for movies) before English TMDb
        if details and not (details.get("overview") or "").strip():
            if media_type == "movie" and epg_plot:
                details["overview"] = epg_plot
            elif not language.lower().startswith("en"):
                en_details = tmdb_get(f"/{media_type}/{tmdb_id}", {"language": "en-US"}, api_key)
                if en_details and en_details.get("overview"):
                    details["overview"] = en_details["overview"]

        # Fetch specific episode details if season & episode number are known
        if details and media_type == "tv" and season_num and ep_num:
            ep_details = tmdb_get(f"/tv/{tmdb_id}/season/{season_num}/episode/{ep_num}", {"language": language}, api_key)
            if ep_details and not (ep_details.get("overview") or "").strip():
                if epg_plot:
                    ep_details["overview"] = epg_plot
                elif not language.lower().startswith("en"):
                    en_ep = tmdb_get(f"/tv/{tmdb_id}/season/{season_num}/episode/{ep_num}", {"language": "en-US"}, api_key)
                    if en_ep and en_ep.get("overview"):
                        ep_details["overview"] = en_ep["overview"]
    finally:
        xbmc.executebuiltin("Dialog.Close(busydialognocancel)")

    if not details:
        return

    li = build_listitem(
        details,
        media_type,
        country,
        language=language,
        season_num=season_num,
        ep_num=ep_num,
        ep_name=ep_name,
        ep_details=ep_details,
    )
    home_win = xbmcgui.Window(10000)
    home_win.setProperty("eminence.tng.tvdata.active", "true")
    try:
        xbmcgui.Dialog().info(li)
    finally:
        home_win.clearProperty("eminence.tng.tvdata.active")
