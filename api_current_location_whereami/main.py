import time
import functions_framework
from google.cloud import bigquery
from flask import jsonify, make_response

PROJECT_ID = "whereami-500117"
CACHE_DURATION = 300

ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "https://fjmelero.com",
    "https://www.fjmelero.com",
}
client = bigquery.Client(project=PROJECT_ID)

cached_result = None
cache_timestamp = 0


@functions_framework.http
def current_city(request):
    global cached_result, cache_timestamp

    origin = request.headers.get("Origin", "")

    # Handle CORS preflight
    if request.method == "OPTIONS":
        response = make_response("", 204)
    elif request.method != "GET":
        response = jsonify({"error": "Method not allowed"})
        response.status_code = 405
    else:
        try:
            if (
                cached_result is not None
                and time.time() - cache_timestamp < CACHE_DURATION
            ):
                response = jsonify(cached_result)
            else:
                query = """
                WITH last_position AS (
                    SELECT lat, lon, tst
                    FROM `whereami-500117.locations_us.user_locations`
                    WHERE user = 'kiko'
                      AND lat IS NOT NULL
                      AND lon IS NOT NULL
                    ORDER BY tst DESC
                    LIMIT 1
                )
                SELECT
                    TIMESTAMP_SECONDS(p.tst) AS last_updated,
                    d.city AS city
                FROM last_position p
                LEFT JOIN `whereami-500117.dbt_whereami.spain_localities` d
                    ON ST_INTERSECTSBOX(
                        d.geometry,
                        p.lon - 0.05,
                        p.lat - 0.05,
                        p.lon + 0.05,
                        p.lat + 0.05
                    )
                    AND ST_CONTAINS(
                        d.geometry,
                        ST_GEOGPOINT(p.lon, p.lat)
                    )
                LIMIT 1
                """

                rows = list(client.query(query).result())

                if not rows:
                    response = jsonify({"error": "No location available"})
                    response.status_code = 404
                else:
                    row = rows[0]

                    cached_result = {
                        "city": row["city"],
                        "last_updated": (
                            row["last_updated"].isoformat()
                            if row["last_updated"] else None
                        )
                    }

                    cache_timestamp = time.time()
                    response = jsonify(cached_result)

        except Exception:
            response = jsonify({
                "error": "Could not retrieve location"
            })
            response.status_code = 500

    # CORS headers
    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"

    response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Cache-Control"] = "no-store"

    return response
