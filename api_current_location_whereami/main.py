
import time
import functions_framework
from google.cloud import bigquery
from flask import jsonify

PROJECT_ID = "whereami-500117"
CACHE_DURATION = 300  # 5 minutos

client = bigquery.Client(project=PROJECT_ID)

cached_result = None
cache_timestamp = 0


@functions_framework.http
def current_city(request):
    global cached_result, cache_timestamp

    # Devolver caché si sigue vigente
    if cached_result is not None and time.time() - cache_timestamp < CACHE_DURATION:
        response = jsonify(cached_result)
        response.headers["Cache-Control"] = "no-store"
        return response

    query = """
    WITH last_position AS (
        SELECT lat, lon, tst
        FROM `whereami-500117.dbt_whereami.silver_whereami`
        WHERE user = 'kiko'
          AND lat IS NOT NULL
          AND lon IS NOT NULL
        ORDER BY tst DESC
        LIMIT 1
    )
    SELECT
        TIMESTAMP_SECONDS(p.tst) AS last_updated,
        d.city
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

    try:
        rows = list(client.query(query).result())

        if not rows:
            return jsonify({"error": "No location available"}), 404

        row = rows[0]

        cached_result = {
            "city": row.city,
            "last_updated": row.last_updated.isoformat() if row.last_updated else None
        }
        cache_timestamp = time.time()

        response = jsonify(cached_result)
        response.headers["Cache-Control"] = "no-store"
        return response

    except Exception:
        return jsonify({"error": "Could not retrieve location"}), 500
