CREATE TABLE IF NOT EXISTS earthquakes (
    fingerprint TEXT PRIMARY KEY NOT NULL CHECK(length(fingerprint) = 64),
    observed_utc TEXT NOT NULL,
    place TEXT NOT NULL CHECK(length(trim(place)) > 0),
    magnitude REAL NOT NULL CHECK(typeof(magnitude) IN ('integer', 'real')),
    depth_km REAL NOT NULL CHECK(typeof(depth_km) IN ('integer', 'real'))
)
