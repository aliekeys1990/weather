#!/usr/bin/env python3
"""Builds site/index.html: a Chinese-language Auckland weather page for an old iPad.
Primary source: MetService website feeds (unofficial). Fallback: Open-Meteo."""
import json, os, shutil, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

CITY = "奥克兰"
LAT, LON = -36.8485, 174.7633
# Unofficial MetService feeds, tried in order. Edit here if MetService changes them.
METSERVICE_URLS = [
    "https://www.metservice.com/publicData/webdata/towns-cities/locations/auckland/7-days",
    "https://www.metservice.com/publicData/localForecastauckland",
]
METSERVICE_HOURLY_URLS = [
    "https://www.metservice.com/publicData/hourlyObsAndForecast_auckland",
    "https://www.metservice.com/publicData/hourlyObsAndForecastauckland",
    "https://www.metservice.com/publicData/hourlyObsAndForecast_Auckland",
]
RADAR_URL = ""            # optional direct image link to a rain radar
BACKGROUND = "background.jpg"   # optional photo in the repo; used if present
HOURS = 8
OUT = "site"
UA = {"User-Agent": "Mozilla/5.0 (home weather display)"}

WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
ZH = [("thunder", "雷暴"), ("heavy showers", "强阵雨"), ("heavy rain", "大雨"), ("light rain", "小雨"),
      ("freezing rain", "冻雨"), ("heavy snow", "大雪"), ("light snow", "小雪"), ("showers", "阵雨"),
      ("shower", "阵雨"), ("drizzle", "毛毛雨"), ("rain", "雨"), ("snow", "雪"), ("hail", "冰雹"),
      ("fog", "雾"), ("frost", "霜冻"), ("partly cloudy", "局部多云"), ("mostly clear", "大部晴朗"),
      ("mostly fine", "大部晴朗"), ("cloudy", "多云"), ("cloud", "多云"), ("overcast", "阴天"),
      ("windy", "大风"), ("wind", "有风"), ("fine", "晴"), ("clear", "晴"), ("sun", "晴")]
WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog",
       51: "Drizzle", 53: "Drizzle", 55: "Drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
       66: "Freezing rain", 67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
       80: "Showers", 81: "Showers", 82: "Heavy showers", 95: "Thunderstorms", 96: "Thunderstorms", 99: "Thunderstorms"}

def zh(text):
    t = (text or "").lower()
    for k, v in ZH:
        if k in t: return v
    return text or ""

def emoji(text):
    t = (text or "").lower()
    for k, e in [("thunder", "⛈"), ("snow", "🌨"), ("hail", "🌨"), ("drizzle", "🌦"), ("shower", "🌦"),
                 ("rain", "🌧"), ("fog", "🌫"), ("partly", "⛅"), ("cloud", "☁️"), ("overcast", "☁️"),
                 ("wind", "💨"), ("fine", "☀️"), ("clear", "☀️"), ("sun", "☀️")]:
        if k in t: return e
    return "🌡"

def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def find_days(node):
    if isinstance(node, dict):
        d = node.get("days")
        if isinstance(d, list) and d and isinstance(d[0], dict) and "forecastWord" in d[0]:
            return d
        for v in node.values():
            r = find_days(v)
            if r: return r
    elif isinstance(node, list):
        for v in node:
            r = find_days(v)
            if r: return r
    return None

def find_forecast_hours(node):
    """MetService hourly feed: a dict with a 'forecastData' list (dateISO, temperature, rainfall, windSpeed...)."""
    if isinstance(node, dict):
        f = node.get("forecastData")
        if isinstance(f, list) and f and isinstance(f[0], dict):
            return f
        for v in node.values():
            r = find_forecast_hours(v)
            if r: return r
    elif isinstance(node, list):
        for v in node:
            r = find_forecast_hours(v)
            if r: return r
    return None

def num(x):
    try: return float(x)
    except Exception: return None

def rain_text(mm):
    return "无雨" if (mm is None or mm < 0.05) else "💧%.1f" % mm

def open_meteo():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m"
           "&hourly=temperature_2m,precipitation,wind_speed_10m"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
           "&timezone=Pacific%%2FAuckland&forecast_days=7" % (LAT, LON))
    return get_json(url)

def dayname(iso, i):
    if i == 0: return "今天"
    return WEEK[datetime.fromisoformat(iso[:10]).weekday()]

def main():
    tz = ZoneInfo("Pacific/Auckland")
    now = datetime.now(tz)
    om, cur, days, hours = None, {}, [], []
    source, hsource = "", ""
    try:
        om = open_meteo()
        c = om["current"]
        cur = {"temp": round(c["temperature_2m"]), "feels": round(c["apparent_temperature"]),
               "word": WMO.get(c["weather_code"], ""), "wind": round(c["wind_speed_10m"]),
               "hum": c["relative_humidity_2m"]}
    except Exception as e:
        print("Open-Meteo failed:", e)

    for url in METSERVICE_URLS:
        try:
            ms = find_days(get_json(url))
            if ms:
                for i, d in enumerate(ms[:7]):
                    days.append({"name": dayname(d.get("dateISO", "")[:10] or now.isoformat(), i),
                                 "word": d.get("forecastWord", ""), "hi": d.get("max", ""), "lo": d.get("min", "")})
                source = "预报：MetService"
                break
        except Exception as e:
            print("MetService daily failed (%s): %s" % (url, e))

    for url in METSERVICE_HOURLY_URLS:
        try:
            hs = find_forecast_hours(get_json(url))
            if hs:
                floor = now.replace(minute=0, second=0, microsecond=0)
                for d in hs:
                    try:
                        t = datetime.fromisoformat(str(d["dateISO"]).replace("Z", "+00:00")).astimezone(tz)
                    except Exception:
                        continue
                    if t >= floor:
                        tmp, wnd = num(d.get("temperature")), num(d.get("windSpeed"))
                        hours.append({"t": t.strftime("%H:%M"),
                                      "temp": round(tmp) if tmp is not None else "-",
                                      "rain": rain_text(num(d.get("rainfall"))),
                                      "wind": round(wnd) if wnd is not None else "-"})
                hours = hours[:HOURS]
                if hours:
                    hsource = "MetService"
                    break
        except Exception as e:
            print("MetService hourly failed (%s): %s" % (url, e))

    if not days and om:
        d = om["daily"]
        for i in range(len(d["time"])):
            days.append({"name": dayname(d["time"][i], i), "word": WMO.get(d["weather_code"][i], ""),
                         "hi": round(d["temperature_2m_max"][i]), "lo": round(d["temperature_2m_min"][i])})
        source = "预报：Open-Meteo（MetService 暂不可用）"
    if not hours and om:
        h = om["hourly"]
        start = now.strftime("%Y-%m-%dT%H:00")
        for i, t in enumerate(h["time"]):
            if t >= start and len(hours) < HOURS:
                hours.append({"t": t[11:16], "temp": round(h["temperature_2m"][i]),
                              "rain": rain_text(h["precipitation"][i]), "wind": round(h["wind_speed_10m"][i])})
        hsource = "Open-Meteo"
    if not days:
        raise SystemExit("No data from any source")

    os.makedirs(OUT, exist_ok=True)
    bgimg = ""
    if os.path.exists(BACKGROUND):
        shutil.copyfile(BACKGROUND, OUT + "/bg.jpg")
        bgimg = ("background-image:linear-gradient(rgba(5,12,20,.2),rgba(5,12,20,.2)),url(bg.jpg);"
                 "background-size:cover;-webkit-background-size:cover;"
                 "background-position:center center;background-repeat:no-repeat;")
        print("Background photo found and used")
    else:
        print("No", BACKGROUND, "in the repository: using plain background")
    radar = ""
    if RADAR_URL:
        try:
            req = urllib.request.Request(RADAR_URL, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r, open(OUT + "/radar.jpg", "wb") as f:
                shutil.copyfileobj(r, f)
            radar = '<img src="radar.jpg?%d" style="max-height:200px;max-width:100%%">' % now.timestamp()
        except Exception as e:
            print("Radar failed:", e)

    rows = ""
    for d in days[:5]:
        rows += ('<td class="day"><div class="dn">%s</div><div class="ic">%s</div>'
                 '<div class="hi">%s&deg;</div><div class="lo">%s&deg;</div><div class="w">%s</div></td>'
                 % (d["name"], emoji(d["word"]), d["hi"], d["lo"], zh(d["word"])))
    hrow = ""
    for h in hours:
        hrow += ('<td class="hr"><div class="ht">%s</div><div class="hv">%s&deg;</div>'
                 '<div class="hp">%s</div><div class="hw">💨%s</div></td>' % (h["t"], h["temp"], h["rain"], h["wind"]))
    htable = ('<div class="lab">逐小时预报（%s） &middot; 💧降雨量(毫米) &middot; 💨风速(公里/小时)</div>'
              '<table><tr>%s</tr></table>' % (hsource, hrow)) if hours else ""

    now_block = ""
    if cur:
        now_block = ('<table class="cur"><tr><td class="bigc">%s&deg;</td><td class="curd">'
                     '<div class="nw">%s %s</div><div class="sm">体感 %s&deg;</div>'
                     '<div class="sm">风速 %s 公里/小时 &middot; 湿度 %s%%</div></td></tr></table>'
                     % (cur["temp"], emoji(cur["word"]), zh(cur["word"]), cur["feels"], cur["wind"], cur["hum"]))
    date = "%d月%d日 %s" % (now.month, now.day, WEEK[now.weekday()])

    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta http-equiv="refresh" content="300">
<title>%(city)s天气</title>
<style>
html{background:#0b1620}
#bg{position:fixed;top:0;left:0;right:0;bottom:0;z-index:-1;background-color:#0b1620;%(bgimg)s}
body{margin:0;padding:10px 14px;color:#fff;font-family:-apple-system,"PingFang SC","Heiti SC",Helvetica,Arial,sans-serif;text-align:center;text-shadow:0 1px 3px rgba(0,0,0,.7);-webkit-text-size-adjust:100%%}
table{width:100%%;border-collapse:separate;border-spacing:8px;table-layout:fixed;margin:0}
table.hd{table-layout:auto;border-spacing:0;margin-bottom:2px}
.hd td{padding:2px 4px}.hl{text-align:left;font-size:22px;color:#e3eef6}.hr2{text-align:right;font-size:34px;font-weight:300}
.cur td{background:rgba(10,22,34,.6);border-radius:14px;padding:12px 8px}
.bigc{width:34%%;font-size:100px;font-weight:200;line-height:1.05}
.curd{text-align:left}.nw{font-size:38px}.sm{font-size:22px;color:#e3eef6;margin-top:3px}
td.day{background:rgba(10,22,34,.6);border-radius:14px;padding:14px 2px}
td.hr{background:rgba(10,22,34,.6);border-radius:12px;padding:8px 1px}
.dn{font-size:34px;color:#e3eef6}.ic{font-size:76px;margin:4px 0}.hi{font-size:62px;font-weight:300}
.lo{font-size:40px;color:#c4d6e4}.w{font-size:27px;margin-top:6px;word-wrap:break-word}
.lab{font-size:19px;color:#e3eef6;margin-top:6px}
.ht{font-size:19px;color:#e3eef6}.hv{font-size:34px;margin:2px 0}.hp{font-size:18px}.hw{font-size:18px;color:#c4d6e4}
.src{font-size:14px;color:#c4d6e4;margin-top:6px}
@media (orientation:landscape){
body{padding:6px 14px}
.bigc{font-size:80px}.nw{font-size:32px}.sm{font-size:20px}
.cur td{padding:6px 8px}
td.day{padding:8px 2px}.dn{font-size:28px}.ic{font-size:54px;margin:2px 0}.hi{font-size:50px}.lo{font-size:32px}.w{font-size:22px;margin-top:3px}
.hv{font-size:28px}
}
</style></head><body>
<div id="bg"></div>
<table class="hd"><tr><td class="hl">%(city)s &middot; %(date)s</td><td class="hr2" id="clock"></td></tr></table>
%(now)s
<table><tr>%(rows)s</tr></table>
%(hours)s
%(radar)s
<div class="src">%(src)s &middot; 更新于 %(upd)s</div>
<script>
function t(){var d=new Date(),h=d.getHours(),m=d.getMinutes();
document.getElementById("clock").innerHTML=(h<10?"0":"")+h+":"+(m<10?"0":"")+m;}
t();setInterval(t,10000);
</script>
</body></html>""" % {"city": CITY, "bgimg": bgimg, "date": date, "now": now_block, "rows": rows,
                     "hours": htable, "radar": radar, "src": source,
                     "upd": WEEK[now.weekday()] + now.strftime(" %H:%M")}
    with open(OUT + "/index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("Built page. Daily:", source, "| Hourly:", hsource)

main()
