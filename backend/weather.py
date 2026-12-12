from datetime import date

import httpx

from backend.config import ServiceError


def conditions(latitude, longitude, mode, day):
    params = {"latitude": latitude, "longitude": longitude, "timezone": "auto"}
    if mode == "historical":
        if not day or not date(1940, 1, 1) <= day < date.today():
            raise ServiceError(
                "Historical weather needs a past date from 1940 onward.",
                422,
                "weather_date",
            )
        url = "https://archive-api.open-meteo.com/v1/archive"
        params.update(
            start_date=day.isoformat(),
            end_date=day.isoformat(),
            daily="temperature_2m_mean,precipitation_sum,wind_speed_10m_max",
        )
        field = "daily"
    else:
        if day:
            raise ServiceError(
                "Current weather does not accept a historical date.",
                422,
                "weather_date",
            )
        url = "https://api.open-meteo.com/v1/forecast"
        params.update(current="temperature_2m,precipitation,wind_speed_10m")
        field = "current"
    for attempt in range(2):
        try:
            result = httpx.get(url, params=params, timeout=5)
            if result.status_code == 429:
                raise ServiceError(
                    "Open-Meteo rate limit reached.", 429, "weather_rate"
                )
            result.raise_for_status()
            body = result.json()
            values = body[field]
            if not values.get("time") or not any(
                x is not None
                for k, v in values.items()
                if k not in ("time", "interval")
                for x in (v if isinstance(v, list) else [v])
            ):
                raise ServiceError(
                    "Open-Meteo returned no weather values.", 404, "weather_empty"
                )
            return {"values": values, "units": body[field + "_units"]}, {
                "source": "Open-Meteo",
                "endpoint": url,
                "latitude": latitude,
                "longitude": longitude,
                "timezone": body["timezone"],
                "mode": mode,
                "time": values["time"],
            }
        except (httpx.TimeoutException, httpx.NetworkError):
            if not attempt:
                continue
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        raise ServiceError(
            "Open-Meteo weather unavailable.", 503, "weather_unavailable"
        )
