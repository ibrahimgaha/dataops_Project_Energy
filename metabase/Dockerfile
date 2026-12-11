FROM alpine:3.22 AS duckdb_driver

ARG DUCKDB_DRIVER_VERSION=1.5.6.0
RUN apk add --no-cache curl \
    && mkdir -p /plugins \
    && curl --fail --location --retry 3 \
      "https://github.com/MotherDuck-Open-Source/metabase_duckdb_driver/releases/download/${DUCKDB_DRIVER_VERSION}/duckdb.metabase-driver.jar" \
      --output /plugins/duckdb.metabase-driver.jar

FROM metabase/metabase:v0.64.11

ENV MB_PLUGINS_DIR=/plugins
COPY --from=duckdb_driver /plugins/duckdb.metabase-driver.jar /plugins/duckdb.metabase-driver.jar
