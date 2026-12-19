"""Free weather (Open-Meteo, no API key) and daily briefing formatting."""
from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from jarvis_local.config import settings

_WMO_DESCRIPTIONS = {
    0: "clear skies", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
    45: "foggy", 48: "depositing rime fog", 51: "light drizzle", 53: "drizzle",
    55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 80: "light showers",
    81: "showers", 82: "heavy showers", 95: "thunderstorms", 96: "thunderstorms with hail",
}


async def get_local_weather(latitude: float | None = None, longitude: float | None = None) -> dict[str, Any]:
    lat = latitude if latitude is not None else settings.weather_latitude
    lon = longitude if longitude is not None else settings.weather_longitude
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        "&daily=temperature_2m_max,temperature_2m_min"
        "&timezone=auto&forecast_days=1"
    )
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
        cur = data["current"]
        daily = data["daily"]
        code = int(cur.get("weather_code", 0))
        return {
            "location": settings.weather_location_name,
            "temperature_c": round(cur["temperature_2m"], 1),
            "humidity_percent": cur.get("relative_humidity_2m"),
            "wind_kmh": round(cur.get("wind_speed_10m", 0), 1),
            "condition": _WMO_DESCRIPTIONS.get(code, "variable conditions"),
            "high_c": round(daily["temperature_2m_max"][0], 1),
            "low_c": round(daily["temperature_2m_min"][0], 1),
            "units": "celsius",
        }
    except Exception as e:
        return {"error": f"Weather unavailable: {e}", "location": settings.weather_location_name}


def time_greeting(hour: int | None = None) -> str:
    hour = datetime.now().hour if hour is None else hour
    if 5 <= hour < 12:
        return "Good morning"
    if 12 <= hour < 17:
        return "Good afternoon"
    if 17 <= hour < 22:
        return "Good evening"
    return "Good night"


def format_briefing(name: str, weather: dict[str, Any], tasks: list[dict[str, Any]]) -> str:
    now = datetime.now()
    greeting = time_greeting(now.hour)
    parts = [f"{greeting}, {name}."]
    parts.append(f"It is {now.strftime('%I:%M %p').lstrip('0')} on {now.strftime('%A, %B %d')}.")

    if "error" in weather:
        parts.append(weather["error"])
    else:
        parts.append(
            f"In {weather['location']}, {weather['condition']} with {weather['temperature_c']} degrees Celsius, "
            f"high of {weather['high_c']} and low of {weather['low_c']}."
        )

    if tasks:
        parts.append(f"You have {len(tasks)} open priorities.")
        for idx, task in enumerate(tasks, 1):
            label = f"{idx}. {task['title']}"
            if task.get("due_date"):
                label += f" (due {task['due_date']})"
            parts.append(label)
    else:
        parts.append("Your priority list is clear. A rare and beautiful state of affairs.")

    return " ".join(parts)
