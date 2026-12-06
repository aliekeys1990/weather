#!/usr/bin/env python3
"""Builds site/index.html: an old-Safari-friendly Auckland weather page.
Primary source: MetService website feed (unofficial). Fallback: Open-Meteo."""
import json, os, shutil, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

CITY = "奥克兰"
LAT, LON = -36.8485, 174.7633
# Unofficial MetService feed URLs, tried in order. Edit here if MetService changes them.
METSERVICE_URLS = [
    "https://www.metservice.com/publicData/webdata/towns-cities/locations/auckland/7-days",
    "https://www.metservice.com/publicData/localForecastauckland",
]
# Optional: a direct image link to a rain radar. Leave "" to skip.
RADAR_URL = ""
OUT = "site"
UA = {"User-Agent": "Mozilla/5.0 (home weather display)"}

def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def find_days(node):
    """Find a 'days' list of forecast dicts anywhere in the JSON."""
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

def emoji(text):
    t = (text or "").lower()
    for k, e in [("thunder", "⛈"), ("snow", "🌨"), ("hail", "🌨"), ("drizzle", "🌦"),
                 ("shower", "🌦"), ("rain", "🌧"), ("fog", "🌫"), ("cloud", "☁️"),
                 ("overcast", "☁️"), ("wind", "💨"), ("fine", "☀️"), ("clear", "☀️"),
                 ("sun", "☀️"), ("partly", "⛅")]:
        if k in t: return e
    return "🌡"

WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog",
       51: "Drizzle", 53: "Drizzle", 55: "Drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
       66: "Freezing rain", 67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
       80: "Showers", 81: "Showers", 82: "Heavy showers", 95: "Thunderstorms", 96: "Thunderstorms", 99: "Thunderstorms"}

def open_meteo():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
           "&timezone=Pacific%%2FAuckland&forecast_days=7" % (LAT, LON))
    return get_json(url)

WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

ZH = [("thunder", "雷暴"), ("heavy showers", "强阵雨"), ("heavy rain", "大雨"), ("light rain", "小雨"),
      ("freezing rain", "冻雨"), ("heavy snow", "大雪"), ("light snow", "小雪"), ("showers", "阵雨"),
      ("shower", "阵雨"), ("drizzle", "毛毛雨"), ("rain", "雨"), ("snow", "雪"), ("hail", "冰雹"),
      ("fog", "雾"), ("frost", "霜冻"), ("partly cloudy", "局部多云"), ("mostly clear", "大部晴朗"),
      ("mostly fine", "大部晴朗"), ("cloudy", "多云"), ("cloud", "多云"), ("overcast", "阴天"),
      ("windy", "大风"), ("wind", "有风"), ("fine", "晴"), ("clear", "晴"), ("sun", "晴")]

def zh(text):
    t = (text or "").lower()
    for k, v in ZH:
        if k in t: return v
    return text

def dayname(iso, i):
    if i == 0: return "今天"
    return WEEK[datetime.fromisoformat(iso[:10]).weekday()]

def main():
    tz = ZoneInfo("Pacific/Auckland")
    now = datetime.now(tz)
    om, cur, days, source = None, {}, [], ""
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
                                 "word": d.get("forecastWord", ""), "hi": d.get("max", ""),
                                 "lo": d.get("min", ""), "text": d.get("forecast", "")})
                source = "预报：MetService"
                break
        except Exception as e:
            print("MetService failed (%s): %s" % (url, e))

    if not days and om:
        d = om["daily"]
        for i in range(len(d["time"])):
            days.append({"name": dayname(d["time"][i], i), "word": WMO.get(d["weather_code"][i], ""),
                         "hi": round(d["temperature_2m_max"][i]), "lo": round(d["temperature_2m_min"][i]),
                         "text": "降雨概率 %s%%" % d["precipitation_probability_max"][i]})
        source = "预报：Open-Meteo（MetService 暂不可用）"
    if not days:
        raise SystemExit("No data from any source")

    os.makedirs(OUT, exist_ok=True)
    radar = ""
    if RADAR_URL:
        try:
            req = urllib.request.Request(RADAR_URL, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r, open(OUT + "/radar.jpg", "wb") as f:
                shutil.copyfileobj(r, f)
            radar = '<img src="radar.jpg?%d" style="max-height:300px;max-width:100%%">' % now.timestamp()
        except Exception as e:
            print("Radar failed:", e)

    rows = ""
    for d in days[:5]:
        rows += ('<td class="day"><div class="dn">%s</div><div class="ic">%s</div>'
                 '<div class="hi">%s&deg;</div><div class="lo">%s&deg;</div><div class="w">%s</div></td>'
                 % (d["name"], emoji(d["word"]), d["hi"], d["lo"], zh(d["word"])))
    d0 = days[0]
    today_text = "今天：%s，最高 %s°，最低 %s°" % (zh(d0["word"]), d0["hi"], d0["lo"])
    if source.startswith("预报：Open"):
        today_text += "，" + d0["text"]
    now_block = ""
    if cur:
        now_block = ('<div class="big">%s&deg;</div><div class="nw">%s %s</div>'
                     '<div class="sm">体感 %s&deg; &middot; 风速 %s 公里/小时 &middot; 湿度 %s%%</div>'
                     % (cur["temp"], emoji(cur["word"]), zh(cur["word"]), cur["feels"], cur["wind"], cur["hum"]))

    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta http-equiv="refresh" content="300">
<title>%(city)s天气</title>
<style>
body{margin:0;padding:20px;background:#0b1620;color:#fff;font-family:-apple-system,"PingFang SC","Heiti SC",Helvetica,Arial,sans-serif;text-align:center}
h1{margin:0;font-size:28px;font-weight:300;color:#8fb3cc}
#clock{font-size:64px;font-weight:200;margin:4px 0}
.big{font-size:120px;font-weight:200;line-height:1.1}
.nw{font-size:34px}.sm{font-size:22px;color:#8fb3cc;margin-top:6px}
table{width:100%%;border-collapse:separate;border-spacing:8px;margin-top:18px;table-layout:fixed}
td.day{background:#16283a;border-radius:12px;padding:14px 4px;vertical-align:top}
.dn{font-size:24px;color:#8fb3cc}.ic{font-size:52px;margin:4px 0}.hi{font-size:40px}.lo{font-size:28px;color:#8fb3cc}.w{font-size:18px;margin-top:6px}
.txt{font-size:22px;margin:14px 30px;color:#cfe0ee}
.src{font-size:15px;color:#5c7a90;margin-top:10px}
</style></head><body>
<h1>%(city)s</h1>
<div id="clock"></div>
%(now)s
<table><tr>%(rows)s</tr></table>
<div class="txt">%(text)s</div>
%(radar)s
<div class="src">%(src)s &middot; 更新于 %(upd)s</div>
<script>
function t(){var d=new Date(),h=d.getHours(),m=d.getMinutes();
document.getElementById("clock").innerHTML=(h<10?"0":"")+h+":"+(m<10?"0":"")+m;}
t();setInterval(t,10000);
</script>
</body></html>""" % {"city": CITY, "now": now_block, "rows": rows, "text": today_text,
                     "radar": radar, "src": source, "upd": WEEK[now.weekday()] + now.strftime(" %H:%M")}
    with open(OUT + "/index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("Built page using:", source)

main()
